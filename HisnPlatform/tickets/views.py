from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods, require_safe

from billing.decorators import feature_required
from billing.entitlements import has_feature
from consultants.models import ConsultantProfile
from core.flags import flag_required
from organizations.models import Role
from organizations.tenancy import audit, worker_required

from .forms import MessageForm, TicketForm
from .models import Ticket, TicketMessage
from .services import MESSAGE_STATES, TRANSITIONS, add_message, transition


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


@flag_required("marketplace")
@login_required
@require_safe
def index(request):
    tickets = _ticket_scope(request).select_related("consultant", "organization")
    page = Paginator(tickets, 25).get_page(request.GET.get("page"))
    return render(request, "tickets/index.html", {"page": page})


@flag_required("marketplace")
@login_required
@require_http_methods(["GET", "POST"])
def detail(request, pk):
    tickets = _ticket_scope(request)
    by_consultant = request.user.is_consultant
    detail_route = "consultants:consultant_tickets:detail" if by_consultant else "tickets:detail"
    can_write = by_consultant or request.membership.role in {Role.OWNER, Role.ANALYST}
    form = MessageForm()
    if request.method == "POST":
        if not can_write:
            raise PermissionDenied
        with transaction.atomic():
            ticket = get_object_or_404(tickets.select_for_update(of=("self",)), pk=pk)
            action = request.POST.get("action")
            if action in TRANSITIONS.get((ticket.status, by_consultant), {}):
                transition(ticket, request.user, by_consultant, action)
                return redirect(detail_route, pk=pk)
            if action == "message" and ticket.status in MESSAGE_STATES:
                form = MessageForm(request.POST)
                if form.is_valid():
                    add_message(ticket, request.user, by_consultant, form.cleaned_data["body"])
                    return redirect(detail_route, pk=pk)
            else:
                return HttpResponse(_("This action is unavailable for the ticket."), status=409)
    else:
        ticket = get_object_or_404(tickets, pk=pk)
    actions = TRANSITIONS.get((ticket.status, by_consultant), {}) if can_write else {}
    return render(request, "tickets/detail.html", {
        "ticket": ticket, "thread": ticket.messages.all(),
        "actions": [(action, label) for action, (_status, label) in actions.items()],
        "message_form": form if can_write and ticket.status in MESSAGE_STATES else None,
    }, status=400 if form.errors else 200)
