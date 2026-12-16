import logging

from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Min, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _lazy
from django.views.decorators.http import require_POST

import segno

from accounts import ratelimit
from core.flags import flag_required
from notifications.email import send_templated_email

from . import permissions, services
from .decorators import staff_required
from .forms import (
    AcceptInvitationForm,
    AssignForm,
    InviteStaffForm,
    MembershipForm,
    NoteForm,
    ReasonForm,
    SettingForm,
    TokenForm,
)
from .middleware import mark_2fa_verified
from .models import QUEUE_GROUPS, QueueItem, StaffAuditEvent, StaffGroup, StaffInvitation, StaffProfile
from .queues import KINDS, visible_items
from .settings_registry import SPECS, InvalidSetting, get_setting

logger = logging.getLogger(__name__)
VERIFY_LIMIT = 5
VERIFY_WINDOW_SECONDS = 15 * 60

ERRORS = {
    "invalid_invitation": _lazy("This invitation link is invalid or has expired."),
    "email_in_use": _lazy("This email already belongs to a customer or consultant account."),
    "already_invited": _lazy("This email already has an open invitation."),
    "bad_code": _lazy("That code did not work. Check the time on your phone and try again."),
    "already_enrolled": _lazy("Two-factor authentication is already set up."),
    "reason_required": _lazy("Write a reason."),
    "self_lockout": _lazy("You cannot do this to your own account."),
    "taken": _lazy("Someone else already took this item."),
    "closed": _lazy("This item is already closed."),
    "empty": _lazy("Write something first."),
}


def _error(request, error):
    messages.error(request, str(ERRORS.get(error.code, _("This action was refused."))))


def _queue_label(code):
    return dict(StaffGroup.choices).get(code, code)


# ---------------------------------------------------------------- invitation and 2FA

@flag_required("staff_console")
def accept_invitation(request, token):
    invitation = services.open_invitation(token)
    if invitation is None:
        return render(request, "staff/accept.html", {"invalid": True}, status=404)
    if request.user.is_authenticated:
        return render(request, "staff/accept.html", {"signed_in": True}, status=409)
    form = AcceptInvitationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            user = services.accept_invitation(token, form.cleaned_data["password"],
                                              form.cleaned_data["display_name"], request=request)
        except ValidationError as error:
            form.add_error("password", error)
        except services.StaffError as error:
            _error(request, error)
            return redirect("core:home")
        else:
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            return redirect("staff:totp_setup")
    return render(request, "staff/accept.html", {"form": form, "invitation": invitation})


@staff_required(require_2fa=False)
def totp_setup(request):
    if services.confirmed_device(request.user):
        return redirect("staff:totp_verify")
    device, uri = services.start_enrolment(request.user)
    form = TokenForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            codes = services.confirm_enrolment(request.user, form.cleaned_data["token"], request=request)
        except services.StaffError as error:
            _error(request, error)
        else:
            mark_2fa_verified(request)
            return render(request, "staff/recovery_codes.html", {"codes": codes})
    qr = segno.make(uri, error="m").svg_inline(scale=4, dark="#22262a", light="#ffffff")
    secret = uri.split("secret=")[1].split("&")[0]
    return render(request, "staff/totp_setup.html", {"form": form, "qr": qr, "secret": secret})


def _safe_next(request):
    target = request.GET.get("next") or request.POST.get("next") or ""
    if target.startswith("/staff/") and url_has_allowed_host_and_scheme(target, {request.get_host()}):
        return target
    return reverse("staff:dashboard")


@staff_required(require_2fa=False)
def totp_verify(request):
    device = services.confirmed_device(request.user)
    if device is None:
        return redirect("staff:totp_setup")
    if request.staff_2fa_ok:
        return redirect(_safe_next(request))
    form = TokenForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        key = f"staff-2fa-attempts:{request.user.pk}"
        # Counted before checking, atomically, so parallel guesses cannot pass the limit.
        if ratelimit.hit_key(key, VERIFY_LIMIT, VERIFY_WINDOW_SECONDS):
            messages.error(request, _("Too many attempts. Wait 15 minutes and try again."))
            return render(request, "staff/totp_verify.html", {"form": form}, status=429)
        token = form.cleaned_data["token"]
        ok = device.verify_token(token) or services.use_recovery_code(request.user, token)
        if ok:
            ratelimit.clear_key(key)
            mark_2fa_verified(request)
            services.audit_staff(request.user, "staff.signed_in", request=request)
            return redirect(_safe_next(request))
        messages.error(request, ERRORS["bad_code"])
    return render(request, "staff/totp_verify.html", {"form": form, "next": _safe_next(request)})


# ---------------------------------------------------------------- dashboard and queues

@staff_required()
def dashboard(request):
    now = timezone.now()
    queues = []
    for code in permissions.queue_groups(request.user):
        active = visible_items(QueueItem.objects.filter(queue=code, status__in=QueueItem.ACTIVE))
        stats = active.aggregate(total=Count("pk"), breached=Count("pk", filter=Q(due_at__lt=now)),
                                 oldest=Min("created_at"))
        queues.append({"code": code, "label": _queue_label(code), **stats})
    return render(request, "staff/dashboard.html", {
        "queues": queues, "is_admin": permissions.is_platform_admin(request.user),
    })


def _queue_or_403(request, queue):
    if queue not in [g.value for g in QUEUE_GROUPS]:
        raise Http404
    if not permissions.can_view_queue(request.user, queue):
        raise PermissionDenied
    return queue


@staff_required()
def queue_list(request, queue):
    _queue_or_403(request, queue)
    items = visible_items(QueueItem.objects.filter(queue=queue)).select_related("assignee")
    status = request.GET.get("status", "active")
    if status == "active":
        items = items.filter(status__in=QueueItem.ACTIVE)
    elif status in QueueItem.Status.values:
        items = items.filter(status=status)
    if request.GET.get("mine"):
        items = items.filter(assignee=request.user)
    page = Paginator(items.order_by("created_at", "pk"), 25).get_page(request.GET.get("page"))
    context = {"queue": queue, "queue_label": _queue_label(queue), "page": page, "status": status,
               "is_lead": permissions.is_lead(request.user, queue)}
    template = "staff/_queue_rows.html" if request.headers.get("HX-Request") else "staff/queue_list.html"
    return render(request, template, context)


def _item(request, queue, pk):
    _queue_or_403(request, queue)
    items = visible_items(QueueItem.objects.select_related("assignee", "organization"))
    return get_object_or_404(items, queue=queue, pk=pk)


@staff_required()
def queue_item(request, queue, pk):
    item = _item(request, queue, pk)
    history = StaffAuditEvent.objects.filter(target_type="staff.queueitem", target_id=str(item.pk)) \
        .select_related("actor")
    members = []
    if permissions.is_lead(request.user, queue):
        members = [p.user for p in StaffProfile.objects.filter(
            memberships__group__name=queue, deactivated_at__isnull=True).select_related("user")]
    kind = KINDS.get(item.kind)
    template = kind.detail_template if kind else "staff/queue_item.html"
    if template != "staff/queue_item.html" and item.organization_id:
        services.grant_customer_view(request.user, item, request=request)
    return render(request, template, {
        "item": item, "queue_label": _queue_label(queue), "notes": item.notes.select_related("author"),
        "history": history, "members": members, "note_form": NoteForm(),
        "can_claim": item.status == QueueItem.Status.OPEN and item.assignee_id is None,
        "is_lead": permissions.is_lead(request.user, queue),
    })


@staff_required()
@require_POST
def claim(request, queue, pk):
    item = _item(request, queue, pk)
    try:
        services.claim(request.user, item, request=request)
    except services.QueueConflict as error:
        _error(request, error)
    return redirect("staff:queue_item", queue=queue, pk=pk)


@staff_required()
@require_POST
def assign(request, queue, pk):
    item = _item(request, queue, pk)
    form = AssignForm(request.POST)
    if not form.is_valid():
        raise PermissionDenied
    assignee = get_user_model().objects.filter(pk=form.cleaned_data["assignee"]).first()
    try:
        services.assign(request.user, item, assignee, form.cleaned_data["reason"], request=request)
    except services.QueueConflict as error:
        _error(request, error)
    return redirect("staff:queue_item", queue=queue, pk=pk)


@staff_required()
@require_POST
def add_note(request, queue, pk):
    item = _item(request, queue, pk)
    form = NoteForm(request.POST)
    if form.is_valid():
        try:
            services.add_note(request.user, item, form.cleaned_data["body"], request=request)
        except services.StaffError as error:
            _error(request, error)
    return redirect("staff:queue_item", queue=queue, pk=pk)


# ---------------------------------------------------------------- platform admin

@staff_required(platform_admin=True)
def admin_staff(request):
    form = InviteStaffForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            _invitation, raw = services.invite_staff(request.user, data["email"], data["group"], data["level"],
                                                     data["reason"], request=request)
        except services.StaffError as error:
            _error(request, error)
        else:
            link = request.build_absolute_uri(reverse("staff:accept", args=[raw]))
            try:
                send_templated_email(data["email"], "staff_invitation", {"link": link, "hours": 72})
            except Exception:
                logger.warning("staff invitation email failed")
                messages.warning(request, _("The invitation was created, but the email could not be sent. "
                                            "Revoke it and invite again later."))
            else:
                messages.success(request, _("Invitation sent."))
            return redirect("staff:admin_staff")
    profiles = StaffProfile.objects.select_related("user").prefetch_related("memberships__group")
    invitations = StaffInvitation.objects.filter(accepted_at__isnull=True, revoked_at__isnull=True) \
        .select_related("group")
    return render(request, "staff/admin_staff.html", {
        "form": form, "profiles": profiles, "invitations": invitations, "membership_form": MembershipForm(),
    })


@staff_required(platform_admin=True)
@require_POST
def admin_membership(request, pk):
    profile = get_object_or_404(StaffProfile, pk=pk)
    form = MembershipForm(request.POST)
    if form.is_valid():
        data = form.cleaned_data
        try:
            if request.POST.get("remove"):
                services.remove_membership(request.user, profile, data["group"], data["reason"], request=request)
            else:
                services.set_membership(request.user, profile, data["group"], data["level"], data["reason"],
                                        request=request)
        except services.StaffError as error:
            _error(request, error)
    return redirect("staff:admin_staff")


@staff_required(platform_admin=True)
def admin_deactivate(request, pk):
    profile = get_object_or_404(StaffProfile.objects.select_related("user"), pk=pk)
    form = ReasonForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.deactivate_staff(request.user, profile, form.cleaned_data["reason"], request=request)
        except services.StaffError as error:
            _error(request, error)
        else:
            messages.success(request, _("Staff account deactivated."))
        return redirect("staff:admin_staff")
    return render(request, "staff/deactivate.html", {"profile": profile, "form": form})


@staff_required(platform_admin=True)
@require_POST
def admin_revoke_invitation(request, pk):
    invitation = get_object_or_404(StaffInvitation, pk=pk)
    try:
        services.revoke_invitation(request.user, invitation, request=request)
    except services.StaffError as error:
        _error(request, error)
    return redirect("staff:admin_staff")


@staff_required(platform_admin=True)
def admin_settings(request):
    errors = {}
    if request.method == "POST":
        key = request.POST.get("key", "")
        form = SettingForm(request.POST)
        if key in SPECS and form.is_valid():
            try:
                services.set_setting(request.user, key, form.cleaned_data["value"], form.cleaned_data["reason"],
                                     request=request)
            except (InvalidSetting, services.StaffError):
                errors[key] = _("Enter a value inside the allowed range.")
            else:
                messages.success(request, _("Setting saved."))
                return redirect("staff:admin_settings")
        else:
            errors[key] = _("Enter a value and a reason.")
    rows = [{"spec": spec, "value": get_setting(key), "error": errors.get(key)} for key, spec in SPECS.items()]
    return render(request, "staff/admin_settings.html", {"rows": rows})


@staff_required(platform_admin=True)
def admin_audit(request):
    events = StaffAuditEvent.objects.select_related("actor", "organization")
    action = request.GET.get("action", "").strip()
    if action:
        events = events.filter(action__startswith=action)
    page = Paginator(events, 50).get_page(request.GET.get("page"))
    return render(request, "staff/audit.html", {"page": page, "action": action,
                                                "querystring": f"action={action}" if action else ""})

