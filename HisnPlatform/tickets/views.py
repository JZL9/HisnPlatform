from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, OuterRef, Q, Subquery
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _, gettext_lazy
from django.views.decorators.http import require_http_methods, require_safe

from billing import moyasar
from billing.decorators import feature_required
from billing.entitlements import has_feature
from consultants.models import ConsultantProfile
from core.flags import flag_enabled, flag_required
from organizations.models import Role
from organizations.tenancy import audit, worker_required
from staff import permissions
from staff.decorators import staff_required
from staff.models import QueueItem, StaffGroup
from staff.services import grant_customer_view

from . import payments, ratings, resolutions
from .forms import DisputeForm, MessageForm, OutcomeForm, QuoteForm, RatingForm, ReplyForm, TicketForm
from .models import Rating, Refund, Ticket, TicketMessage
from .services import DISPUTE_KIND, MESSAGE_STATES, SUPPORT_KIND, TRANSITIONS, add_message, change_status, open_dispute, transition


@flag_required("marketplace")
@worker_required
@feature_required("marketplace_tickets")
@require_http_methods(["GET", "POST"])
def open_ticket(request, consultant_pk):
    verified = ConsultantProfile.public()
    consultant = get_object_or_404(verified, pk=consultant_pk)
    form = TicketForm(request.POST if request.method == "POST" else None, organization=request.organization)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            consultant = get_object_or_404(verified.select_for_update(of=("self",)), pk=consultant_pk)
            ticket = form.save(commit=False)
            ticket.organization = request.organization
            ticket.consultant = consultant
            ticket.opened_by = request.user
            ticket.save()
            TicketMessage.objects.create(ticket=ticket, author=request.user, body=form.cleaned_data["body"], by_consultant=False)
            audit(ticket.organization, request.user, "marketplace.ticket.opened", ticket.pk, finding_id=ticket.finding_id)
        return redirect("tickets:detail", pk=ticket.pk)
    return render(request, "tickets/open.html", {"form": form, "consultant": consultant}, status=400 if form.errors else 200)


def _ticket_scope(request):
    if request.user.is_consultant:
        return Ticket.objects.filter(consultant__user=request.user)
    if request.user.is_company and request.membership and has_feature(request.organization, "marketplace_tickets"):
        return Ticket.objects.filter(organization=request.organization)
    raise PermissionDenied


S = Ticket.Status
# Tabs on the ticket list and the counts on the consultant overview: each status belongs to one group.
STATUS_GROUPS = (
    ("new", gettext_lazy("New requests"), (S.REQUESTED,)),
    ("quoted", gettext_lazy("Waiting for payment"), (S.QUOTED,)),
    ("active", gettext_lazy("In progress"), (S.IN_PROGRESS,)),
    ("review", gettext_lazy("Awaiting confirmation"), (S.RESOLVED,)),
    ("closed", gettext_lazy("Closed"), (S.CLOSED, S.DECLINED, S.CANCELLED, S.REFUNDED)),
    ("support", gettext_lazy("With customer service"), (S.DISPUTED, S.ESCALATED)),
)


def group_counts(tickets):
    """``{group: count}`` for the tabs, in one query."""
    totals = tickets.aggregate(**{key: Count("pk", filter=Q(status__in=statuses)) for key, _l, statuses in STATUS_GROUPS})
    return totals


def waiting_on_me(by_consultant):
    """Tickets whose next step belongs to this side."""
    if by_consultant:
        return Q(status=S.REQUESTED) | Q(status=S.IN_PROGRESS, waiting_for_consultant=True)
    return Q(status__in=(S.QUOTED, S.RESOLVED)) | Q(status=S.IN_PROGRESS, waiting_for_consultant=False)


@flag_required("marketplace")
@login_required
@require_safe
def index(request):
    scope = _ticket_scope(request)
    counts = group_counts(scope)
    tab = request.GET.get("tab", "")
    groups = {key: statuses for key, _label, statuses in STATUS_GROUPS}
    tickets = scope.select_related("consultant", "organization")
    if tab in groups:
        tickets = tickets.filter(status__in=groups[tab])
    else:
        tab = ""
    page = Paginator(tickets, 25).get_page(request.GET.get("page"))
    tabs = [(key, label, counts[key]) for key, label, _statuses in STATUS_GROUPS]
    return render(request, "tickets/index.html", {
        "page": page, "tabs": tabs, "tab": tab, "total": sum(counts.values()),
        "waiting": set(scope.filter(waiting_on_me(request.user.is_consultant)).values_list("pk", flat=True)),
    })


def _available_forms(ticket, by_consultant):
    forms = {}
    if by_consultant and ticket.status == Ticket.Status.REQUESTED:
        forms["accept"] = (QuoteForm, _("Send fixed quote"))
    if ticket.status in MESSAGE_STATES:
        forms["message"] = (MessageForm, _("Send message"))
        if ticket.is_paid:
            forms["dispute"] = (DisputeForm, _("Open dispute"))
    if ticket.status == Ticket.Status.CLOSED and ticket.is_paid:
        rating = getattr(ticket, "rating", None)
        if not by_consultant and rating is None:
            forms["rate"] = (RatingForm, _("Submit rating"))
        if by_consultant and rating and rating.visibility == Rating.Visibility.PUBLIC and not hasattr(rating, "reply"):
            forms["reply"] = (ReplyForm, _("Submit reply"))
    return forms


def _save_form(ticket, actor, by_consultant, action, form):
    if action == "accept":
        ticket.quote_halalas = form.cleaned_data["quote_halalas"]
        ticket.save(update_fields=["quote_halalas"])
        change_status(ticket, actor, Ticket.Status.QUOTED, "quoted", amount_halalas=ticket.quote_halalas, currency="SAR")
    elif action == "message":
        add_message(ticket, actor, by_consultant, form.cleaned_data["body"])
    elif action == "dispute":
        open_dispute(ticket, actor, form.cleaned_data["dispute_reason"])
    elif action == "rate":
        rating = form.save(commit=False)
        rating.ticket = ticket
        rating.author = actor
        rating.save()
        ratings.submit_for_moderation(rating)
    elif action == "reply":
        reply = form.save(commit=False)
        reply.rating = ticket.rating
        reply.save()
        ratings.submit_for_moderation(reply)


@flag_required("marketplace")
@login_required
@require_http_methods(["GET", "POST"])
def detail(request, pk):
    tickets = _ticket_scope(request)
    by_consultant = request.user.is_consultant
    detail_route = "consultants:consultant_tickets:detail" if by_consultant else "tickets:detail"
    can_write = by_consultant or request.membership.role in {Role.OWNER, Role.ANALYST}
    form = None
    action = None
    if request.method == "POST":
        if not can_write:
            raise PermissionDenied
        with transaction.atomic():
            ticket = get_object_or_404(tickets.select_for_update(of=("self",)), pk=pk)
            action = request.POST.get("action")
            if action in TRANSITIONS.get((ticket.status, by_consultant), {}):
                transition(ticket, request.user, by_consultant, action)
                return redirect(detail_route, pk=pk)
            if not by_consultant and action == "simulate_payment":
                payments.simulate_payment(ticket, request.user)
                return redirect(detail_route, pk=pk)
            if not by_consultant and ticket.status == Ticket.Status.QUOTED and action in {"pay", "cancel", "refresh_payment"}:
                try:
                    if action == "cancel":
                        payments.cancel_unpaid(ticket, request.user)
                    elif action == "pay":
                        checkout_url = payments.start_checkout(
                            ticket, request.user, reverse("tickets:payment_return", args=[pk]),
                            reverse(detail_route, args=[pk]),
                        )
                        if checkout_url:
                            return redirect(checkout_url)
                    elif not payments.reconcile(ticket, request.user):
                        messages.info(request, _("Moyasar has not confirmed payment yet."))
                except moyasar.MoyasarError:
                    messages.error(request, _("Moyasar could not confirm this action. Check the payment status and try again."))
                return redirect(detail_route, pk=pk)
            if not by_consultant and ticket.status == Ticket.Status.REQUESTED and action == "cancel":
                payments.cancel_unpaid(ticket, request.user)
                return redirect(detail_route, pk=pk)
            form_spec = _available_forms(ticket, by_consultant).get(action)
            if form_spec:
                form = form_spec[0](request.POST)
                if form.is_valid():
                    _save_form(ticket, request.user, by_consultant, action, form)
                    return redirect(detail_route, pk=pk)
            else:
                return HttpResponse(_("This action is unavailable for the ticket."), status=409)
    else:
        ticket = get_object_or_404(tickets, pk=pk)
    actions = TRANSITIONS.get((ticket.status, by_consultant), {}) if can_write else {}
    forms = _available_forms(ticket, by_consultant) if can_write else {}
    rating = getattr(ticket, "rating", None)
    if rating and by_consultant and rating.visibility != Rating.Visibility.PUBLIC:
        rating = None
    reply = getattr(rating, "reply", None)
    if reply and not by_consultant and reply.visibility != Rating.Visibility.PUBLIC:
        reply = None
    company_writer = can_write and not by_consultant
    return render(request, "tickets/detail.html", {
        "ticket": ticket, "thread": ticket.messages.all(), "can_report": flag_enabled("moderation"),
        "actions": [(action, label) for action, (_status, label) in actions.items()],
        "action_forms": [(name, form if name == action else form_class(), label)
                         for name, (form_class, label) in forms.items()],
        "can_pay": company_writer and ticket.status == Ticket.Status.QUOTED and not ticket.organization.is_demo,
        "demo_payment": company_writer and ticket.status == Ticket.Status.QUOTED and ticket.organization.is_demo,
        "can_cancel": company_writer and ticket.status in (Ticket.Status.REQUESTED, Ticket.Status.QUOTED),
        "rating": rating, "reply": reply,
    }, status=400 if form is not None and form.errors else 200)


@flag_required("marketplace")
@worker_required
@feature_required("marketplace_tickets")
@require_safe
def payment_return(request, pk):
    if request.organization.is_demo:
        raise PermissionDenied
    with transaction.atomic():
        ticket = get_object_or_404(Ticket.objects.select_for_update(), pk=pk, organization=request.organization)
        try:
            if payments.reconcile(ticket, request.user):
                messages.success(request, _("Payment confirmed by Moyasar."))
            else:
                messages.info(request, _("Moyasar has not confirmed payment yet."))
        except moyasar.MoyasarError:
            messages.error(request, _("Moyasar could not confirm this payment. Try checking again from the ticket."))
    return redirect("tickets:detail", pk=pk)


@flag_required("marketplace")
@staff_required()
@require_http_methods(["GET", "POST"])
def resolution(request, pk):
    queue = StaffGroup.CUSTOMER_SERVICE
    if not permissions.can_view_queue(request.user, queue):
        raise PermissionDenied
    with transaction.atomic():
        ticket = get_object_or_404(Ticket.objects.select_for_update(), support_item_id=pk)
        item = get_object_or_404(QueueItem.objects.select_for_update(), pk=pk, queue=queue,
                                 kind__in=(SUPPORT_KIND, DISPUTE_KIND), organization=ticket.organization)
        if item.subject != ticket:
            raise PermissionDenied
        if not resolutions.may_resolve(request.user, item):
            raise PermissionDenied
        if ticket.status != Ticket.Status.ESCALATED or not ticket.is_paid or item.status not in QueueItem.ACTIVE:
            return HttpResponse(_("This ticket is unavailable for resolution."), status=409)
        refund = getattr(ticket, "refund", None)
        can_approve = bool(refund and refund.status == Refund.Status.PENDING and permissions.is_platform_admin(request.user))
        form = OutcomeForm(request.POST if request.method == "POST" else None, quote_halalas=ticket.quote_halalas)
        if request.method == "POST":
            if request.POST.get("action") == "approve":
                if not can_approve:
                    raise PermissionDenied
                try:
                    resolutions.approve(ticket, item, refund, request.user, request=request)
                except moyasar.MoyasarError:
                    transaction.set_rollback(True)
                    return HttpResponse(_("Moyasar did not accept the refund. Nothing was changed; try again."),
                                        status=502)
                return redirect("staff:queue_item", queue=queue, pk=pk)
            if refund or request.POST.get("action") != "resolve":
                return HttpResponse(_("This action is unavailable for the ticket."), status=409)
            if form.is_valid():
                data = form.cleaned_data
                try:
                    resolutions.resolve(ticket, item, request.user, data["outcome"], data["reason"],
                                        data["amount_halalas"], request=request)
                except moyasar.MoyasarError:
                    transaction.set_rollback(True)
                    return HttpResponse(_("Moyasar did not accept the refund. Nothing was changed; try again."),
                                        status=502)
                return redirect("staff:queue_item", queue=queue, pk=pk)
        else:
            grant_customer_view(request.user, item, request=request)
    return render(request, "tickets/resolution.html", {
        "ticket": ticket, "item": item, "form": form if refund is None else None,
        "refund": refund, "can_approve": can_approve,
    }, status=400 if request.method == "POST" else 200)


def _conversation_route(by_consultant):
    return "consultants:consultant_tickets:conversation" if by_consultant else "tickets:conversation"


@flag_required("marketplace")
@login_required
@require_http_methods(["GET", "POST"])
def conversations(request, pk=None):
    """One inbox of ticket conversations: the list on one side, the chosen ticket's chat on the other.

    Every action here follows the same rules as the ticket page (messages only once the ticket is paid,
    a fixed quote to accept a request); payment itself stays on the ticket page.
    """
    scope = _ticket_scope(request)
    by_consultant = request.user.is_consultant
    can_write = by_consultant or request.membership.role in {Role.OWNER, Role.ANALYST}
    route = _conversation_route(by_consultant)
    form = None
    if request.method == "POST":
        if not can_write or pk is None:
            raise PermissionDenied
        action = request.POST.get("action")
        with transaction.atomic():
            ticket = get_object_or_404(scope.select_for_update(of=("self",)), pk=pk)
            if action in TRANSITIONS.get((ticket.status, by_consultant), {}):
                transition(ticket, request.user, by_consultant, action)
                return redirect(route, pk=pk)
            form_spec = _available_forms(ticket, by_consultant).get(action) if action in {"accept", "message"} else None
            if not form_spec:
                return HttpResponse(_("This action is unavailable for the ticket."), status=409)
            form = form_spec[0](request.POST)
            if form.is_valid():
                _save_form(ticket, request.user, by_consultant, action, form)
                return redirect(route, pk=pk)
            failed_action = action

    last = TicketMessage.objects.filter(ticket=OuterRef("pk")).order_by("-created_at", "-pk")
    items = (scope.select_related("consultant", "organization")
             .annotate(last_body=Subquery(last.values("body")[:1]), last_at=Subquery(last.values("created_at")[:1]))
             .order_by("-updated_at", "-pk"))
    waiting = set(scope.filter(waiting_on_me(by_consultant)).values_list("pk", flat=True))
    if pk is None:
        first = items.first()
        if first is None:
            return render(request, "tickets/conversations.html", {"items": [], "ticket": None})
        return redirect(route, pk=first.pk)
    ticket = get_object_or_404(items, pk=pk)
    forms = _available_forms(ticket, by_consultant) if can_write else {}
    context = {
        "items": items[:100], "ticket": ticket, "waiting": waiting, "by_consultant": by_consultant,
        "thread": ticket.messages.select_related("author").order_by("created_at", "pk"),
        "can_write": can_write, "route": route, "can_report": flag_enabled("moderation"),
        "actions": [(name, label) for name, (_status, label) in
                    (TRANSITIONS.get((ticket.status, by_consultant), {}) if can_write else {}).items()],
        "quote_form": (form if form is not None and failed_action == "accept" else QuoteForm())
        if "accept" in forms else None,
        "message_form": (form if form is not None and failed_action == "message" else MessageForm())
        if "message" in forms else None,
        "live": ticket.status in MESSAGE_STATES,
        "detail_url": reverse("consultants:consultant_tickets:detail" if by_consultant else "tickets:detail", args=[pk]),
    }
    if request.headers.get("HX-Request") and request.GET.get("part") == "thread":
        return render(request, "tickets/_thread.html", context)
    return render(request, "tickets/conversations.html", context, status=400 if form is not None else 200)
