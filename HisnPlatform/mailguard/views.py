from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods, require_POST

from core.flags import flag_required
from organizations.tenancy import audit, owner_required, worker_required, workspace_required

from . import reporting, services
from .forms import GoogleConsentForm, ModeForm, ReleaseForm, SenderRuleForm, ThresholdForm
from .labels import MODE_HELP, PERMISSIONS, REASONS
from .models import ACCESS_FOR_MODE, DEFAULT_THRESHOLDS, Detection, MailConnection, Mode, PhishReport, SenderRule
from .providers import ProviderError
from .providers import google as google_provider

SESSION_STATE = "mailguard_consent_state"


def _connection_or_404(request):
    connection = services.active_connection(request.organization)
    if connection is None:
        raise Http404
    return connection


@flag_required("mailguard")
@workspace_required()
def index(request):
    connection = services.active_connection(request.organization)
    detections = Detection.objects.filter(organization=request.organization)
    verdict = request.GET.get("verdict", "")
    if verdict in Detection.Verdict.values:
        detections = detections.filter(verdict=verdict)
    else:
        verdict = ""
        detections = detections.exclude(verdict=Detection.Verdict.CLEAN)
    counts = dict(Detection.objects.filter(organization=request.organization).values_list("verdict").annotate(
        n=Count("pk")))
    page = Paginator(detections, 25).get_page(request.GET.get("page"))
    return render(request, "mailguard/index.html", {
        "connection": connection, "page": page, "verdict": verdict, "counts": counts,
        "verdicts": Detection.Verdict.choices, "providers": [
            (MailConnection.Provider.MICROSOFT365, MailConnection.Provider.MICROSOFT365.label),
            (MailConnection.Provider.GOOGLE, MailConnection.Provider.GOOGLE.label)],
    })


@flag_required("mailguard")
@owner_required
@require_POST
def connect(request):
    provider = request.POST.get("provider", "")
    if provider not in (MailConnection.Provider.MICROSOFT365, MailConnection.Provider.GOOGLE):
        raise Http404
    try:
        services.start_connection(request.organization, request.user, provider)
    except services.MailguardError:
        messages.info(request, _("Email protection is already connected."))
        return redirect("mailguard:index")
    return redirect("mailguard:consent")


@flag_required("mailguard")
@owner_required
@require_http_methods(["GET", "POST"])
def consent(request):
    connection = _connection_or_404(request)
    target = connection.pending_mode or connection.mode
    access = ACCESS_FOR_MODE[target]
    if connection.provider == MailConnection.Provider.FIXTURE and request.method == "POST":
        services.finish_consent(connection, request.user, {})
        messages.success(request, _("Sample mailbox connected."))
        return redirect("mailguard:index")
    google_form = GoogleConsentForm(request.POST or None) if connection.provider == MailConnection.Provider.GOOGLE else None
    if google_form is not None and request.method == "POST" and google_form.is_valid():
        try:
            services.finish_consent(connection, request.user, {"admin_email": google_form.cleaned_data["admin_email"]})
        except ProviderError as error:
            messages.error(request, _("Google did not accept the access (%(code)s). Check the delegation and try again.")
                           % {"code": error.code})
        else:
            messages.success(request, _("Google Workspace connected."))
            return redirect("mailguard:index")
    grant_url = ""
    details = None
    if connection.provider == MailConnection.Provider.MICROSOFT365:
        state = services.new_state()
        request.session[SESSION_STATE] = state
        try:
            grant_url = services.consent_url(connection, state)
        except ProviderError:
            grant_url = ""
    elif connection.provider == MailConnection.Provider.GOOGLE:
        try:
            details = google_provider.delegation_details(access)
        except (ProviderError, AttributeError, OSError, ValueError):
            details = None
    return render(request, "mailguard/consent.html", {
        "connection": connection, "target": target, "target_label": Mode(target).label, "access": access,
        "permissions": PERMISSIONS[(connection.provider, access)], "help": MODE_HELP[target],
        "grant_url": grant_url, "details": details, "google_form": google_form,
    })


@flag_required("mailguard")
@owner_required
def callback(request):
    connection = _connection_or_404(request)
    expected = request.session.pop(SESSION_STATE, None)
    if not expected or request.GET.get("state") != expected:
        messages.error(request, _("The consent reply did not match this session. Start again."))
        return redirect("mailguard:consent")
    try:
        services.finish_consent(connection, request.user, request.GET.dict())
    except ProviderError:
        messages.error(request, _("Access was not granted. Nothing was connected."))
        return redirect("mailguard:index")
    messages.success(request, _("Access granted. HISN now works in %(mode)s mode.") % {"mode": connection.get_mode_display()})
    return redirect("mailguard:index")


@flag_required("mailguard")
@owner_required
@require_http_methods(["GET", "POST"])
def settings_view(request):
    connection = _connection_or_404(request)
    action = request.POST.get("form", "")
    mode_form = ModeForm(request.POST if action == "mode" else None, initial={"mode": connection.mode})
    thresholds = {**DEFAULT_THRESHOLDS, **(connection.thresholds or {})}
    threshold_form = ThresholdForm(request.POST if action == "thresholds" else None,
                                   initial={**thresholds, "covered": "\n".join(connection.covered_mailboxes)})
    rule_form = SenderRuleForm(request.POST if action == "rule" else None)
    if request.method == "POST":
        if action == "mode" and mode_form.is_valid():
            outcome = services.change_mode(connection, request.user, mode_form.cleaned_data["mode"], True)
            if outcome == "consent_needed":
                return redirect("mailguard:consent")
            messages.success(request, _("Mode changed to %(mode)s.") % {"mode": connection.get_mode_display()})
            return redirect("mailguard:settings")
        if action == "thresholds" and threshold_form.is_valid() and any(
                not services.owns_address(request.organization, mailbox)
                for mailbox in threshold_form.cleaned_data["covered"]):
            threshold_form.add_error("covered", _("Every mailbox must be on one of your verified domains."))
        if action == "thresholds" and threshold_form.is_valid():
            data = threshold_form.cleaned_data
            connection.thresholds = {k: data[k] for k in ("flag", "quarantine", "block")}
            connection.covered_mailboxes = data["covered"]
            connection.save(update_fields=["thresholds", "covered_mailboxes"])
            audit(request.organization, request.user, "mailguard.settings_changed", connection.get_provider_display(),
                  thresholds=connection.thresholds, mailboxes=len(connection.covered_mailboxes))
            messages.success(request, _("Settings saved."))
            return redirect("mailguard:settings")
        if action == "rule" and rule_form.is_valid():
            SenderRule.objects.get_or_create(organization=request.organization, kind=rule_form.cleaned_data["kind"],
                                             value=rule_form.cleaned_data["value"],
                                             defaults={"added_by": request.user})
            audit(request.organization, request.user, "mailguard.rule_added", rule_form.cleaned_data["value"],
                  kind=rule_form.cleaned_data["kind"])
            return redirect("mailguard:settings")
        if action == "deep_ai":
            connection.deep_ai = request.POST.get("deep_ai") == "on"
            connection.save(update_fields=["deep_ai"])
            audit(request.organization, request.user, "mailguard.deep_ai_changed", "", enabled=connection.deep_ai)
            return redirect("mailguard:settings")
    return render(request, "mailguard/settings.html", {
        "connection": connection, "mode_form": mode_form, "threshold_form": threshold_form, "rule_form": rule_form,
        "rules": SenderRule.objects.filter(organization=request.organization).order_by("kind", "value"),
        "mode_help": [(mode, label, MODE_HELP[mode], PERMISSIONS[(connection.provider, ACCESS_FOR_MODE[mode])])
                      for mode, label in Mode.choices],
    }, status=400 if (mode_form.errors or threshold_form.errors or rule_form.errors) else 200)


@flag_required("mailguard")
@owner_required
@require_POST
def delete_rule(request, pk):
    rule = get_object_or_404(SenderRule, pk=pk, organization=request.organization)
    audit(request.organization, request.user, "mailguard.rule_removed", rule.value, kind=rule.kind)
    rule.delete()
    return redirect("mailguard:settings")


@flag_required("mailguard")
@owner_required
@require_POST
def disconnect(request):
    services.revoke(_connection_or_404(request), request.user)
    messages.success(request, _("Email protection disconnected. Also remove HISN's access in your Microsoft or Google admin center."))
    return redirect("mailguard:index")


@flag_required("mailguard")
@worker_required
@require_POST
def check_now(request):
    connection = _connection_or_404(request)
    if connection.status != MailConnection.Status.CONNECTED:
        raise Http404
    found = services.poll(connection)
    messages.success(request, _("Checked. %(count)s new messages scored.") % {"count": len(found)})
    return redirect("mailguard:index")


@flag_required("mailguard")
@workspace_required()
def detection(request, pk):
    item = get_object_or_404(Detection, pk=pk, organization=request.organization)
    reasons = [{**reason, "text": REASONS.get(reason["code"], reason["code"])} for reason in item.reasons]
    can_release = request.membership.role in ("owner", "analyst") and item.action in (
        Detection.Action.QUARANTINED, Detection.Action.BLOCKED, Detection.Action.FLAGGED)
    return render(request, "mailguard/detection.html", {
        "item": item, "reasons": reasons, "can_release": can_release, "release_form": ReleaseForm(),
    })


@flag_required("mailguard")
@worker_required
@require_POST
def release_view(request, pk):
    item = get_object_or_404(Detection, pk=pk, organization=request.organization)
    form = ReleaseForm(request.POST)
    learn = form.is_valid() and form.cleaned_data["learn"]
    try:
        services.release(item, request.user, learn_sender=learn)
    except services.MailguardError as error:
        messages.error(request, _("The message could not be released (%(code)s).") % {"code": error.code})
    else:
        messages.success(request, _("Message released."))
    return redirect("mailguard:detection", pk=item.pk)


@flag_required("mailguard")
@workspace_required()
def reports(request):
    page = Paginator(PhishReport.objects.filter(organization=request.organization), 25).get_page(request.GET.get("page"))
    return render(request, "mailguard/reports.html", {
        "page": page, "report_address": reporting.address_for(request.organization).address,
        "connection": services.active_connection(request.organization),
    })


@flag_required("mailguard")
@workspace_required()
def report_detail(request, pk):
    report = get_object_or_404(PhishReport.objects.select_related("review_case"), pk=pk,
                               organization=request.organization)
    reasons = [{**reason, "text": REASONS.get(reason["code"], reason["code"])} for reason in report.reasons]
    return render(request, "mailguard/report.html", {
        "report": report, "reasons": reasons,
        "can_decide": request.membership.role in ("owner", "analyst") and report.status == PhishReport.Status.RECEIVED,
    })


@flag_required("mailguard")
@worker_required
@require_POST
def report_decide(request, pk):
    report = get_object_or_404(PhishReport, pk=pk, organization=request.organization)
    if request.POST.get("decision") == "confirm":
        report = reporting.confirm(report, request.user)
        messages.success(request, _("Confirmed as phishing. %(count)s copies were quarantined.")
                         % {"count": report.copies_quarantined})
    elif request.POST.get("decision") == "dismiss":
        reporting.dismiss(report, request.user)
        messages.success(request, _("Marked as not phishing."))
    return redirect("mailguard:report", pk=report.pk)
