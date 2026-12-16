import csv
from datetime import datetime, time

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Case, IntegerField, Q, Value, When
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_POST

from core.jobs import enqueue
from domains.controls import REASONS, SEVERITIES, SEVERITY_LABELS
from domains.report import finding_explanation
from domains.services import CheckRefused, request_check
from organizations.tenancy import audit, owner_required, worker_required, workspace_required

from . import guides, services
from .forms import AssignForm, FindingFilterForm, NoteForm, RiskExceptionForm
from .models import Finding

SEVERITY_ORDER = Case(*[When(severity=value, then=Value(index)) for index, value in enumerate(SEVERITIES)],
                      default=Value(len(SEVERITIES)), output_field=IntegerField())


def filtered_findings(request):
    form = FindingFilterForm(request.GET or None)
    findings = (
        Finding.objects.filter(organization=request.organization)
        .select_related("assignee", "domain", "connection")
        .annotate(severity_order=SEVERITY_ORDER)
    )
    data = form.cleaned_data if form.is_valid() else {}
    status = data.get("status") or "open"
    if status == "open":
        findings = findings.filter(status__in=Finding.OPEN_STATES)
    elif status != "all":
        findings = findings.filter(status=status)
    if data.get("severity"):
        findings = findings.filter(severity=data["severity"])
    if data.get("source"):
        findings = findings.filter(source=data["source"])
    if data.get("assignee") == "me":
        findings = findings.filter(assignee=request.user)
    elif data.get("assignee") == "none":
        findings = findings.filter(assignee__isnull=True)
    if data.get("q"):
        query = data["q"]
        findings = findings.filter(Q(asset__icontains=query) | Q(title_override__icontains=query) | Q(control__icontains=query))
    return form, findings.order_by("severity_order", "due_date", "-last_seen_at")


@workspace_required()
def index(request):
    form, findings = filtered_findings(request)
    page = Paginator(findings, 20).get_page(request.GET.get("page"))
    query = request.GET.copy()
    query.pop("page", None)
    return render(request, "findings/index.html", {
        "form": form, "page": page, "querystring": query.urlencode(), "severity_labels": SEVERITY_LABELS,
    })


@workspace_required()
def export(request):
    _form, findings = filtered_findings(request)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="hisn-findings.csv"'
    response.write("﻿")
    writer = csv.writer(response)
    writer.writerow(["id", "asset", "title", "severity", "status", "source", "assignee", "due_date", "last_checked_at"])
    for finding in findings[:5000]:
        writer.writerow([
            finding.pk, finding.asset, _safe_cell(str(finding.title)), finding.severity, finding.status,
            finding.source, finding.assignee.get_username() if finding.assignee else "",
            finding.due_date or "", finding.last_checked_at.isoformat() if finding.last_checked_at else "",
        ])
    audit(request.organization, request.user, "findings.exported", "csv")
    return response


def _safe_cell(value):
    return "'" + value if value[:1] in ("=", "+", "-", "@") else value


def _finding(request, pk):
    return get_object_or_404(
        Finding.objects.select_related("assignee", "domain", "connection", "first_observation", "latest_observation"),
        pk=pk, organization=request.organization,
    )


@workspace_required()
def detail(request, pk):
    finding = _finding(request, pk)
    membership = request.membership
    can_work = membership.can_work
    context = {
        "finding": finding,
        "events": finding.events.select_related("actor")[:50],
        "severity_labels": SEVERITY_LABELS,
        "reasons": REASONS,
        "can_work": can_work,
        "is_owner": membership.is_owner,
        "hide_evidence": not can_work,
        "assign_form": AssignForm(organization=request.organization,
                                  initial={"assignee": finding.assignee, "due_date": finding.due_date}) if can_work else None,
        "note_form": NoteForm() if can_work else None,
        "exception_form": RiskExceptionForm() if membership.is_owner else None,
        "active_exception": finding.active_exception,
        "explanation": finding_explanation(finding, get_language() or "ar"),
        "guide": guides.build(finding, request.GET.get("dns", "")) if can_work else None,
    }
    return render(request, "findings/detail.html", context)


@worker_required
@require_POST
def assign(request, pk):
    finding = _finding(request, pk)
    form = AssignForm(request.POST, organization=request.organization)
    if form.is_valid():
        services.assign(finding, form.cleaned_data["assignee"], form.cleaned_data["due_date"], request.user)
        audit(request.organization, request.user, "finding.assigned", finding.pk,
              assignee=form.cleaned_data["assignee"].get_username())
        messages.success(request, _("Assigned to %(name)s.") % {"name": form.cleaned_data["assignee"].get_username()})
    else:
        for errors in form.errors.values():
            messages.error(request, errors[0])
    return redirect("findings:detail", pk=finding.pk)


@worker_required
@require_POST
def mark_fixed(request, pk):
    finding = _finding(request, pk)
    if finding.source == Finding.Source.IMPORTED:
        messages.error(request, _("Imported findings are closed manually with a note."))
        return redirect("findings:detail", pk=finding.pk)
    if finding.status not in (Finding.Status.OPEN, Finding.Status.ASSIGNED):
        messages.info(request, _("This finding is not waiting for a fix."))
        return redirect("findings:detail", pk=finding.pk)
    services.mark_fixed(finding, request.user, request.POST.get("note", "")[:500])
    messages.success(request, _("Marked as fixed. It closes only after a recheck confirms the change."))
    return redirect("findings:detail", pk=finding.pk)


@worker_required
@require_POST
def recheck(request, pk):
    finding = _finding(request, pk)
    if finding.domain_id and finding.source == Finding.Source.CHECK:
        try:
            with transaction.atomic():
                services._event(finding, "recheck_requested", actor=request.user)
                _run, created = request_check(finding.domain, request.user)
        except CheckRefused as refusal:
            messages.error(request, _("The recheck could not start: %(reason)s") % {
                "reason": _("the domain is not verified") if refusal.code == "not_verified" else _("please wait two minutes")})
            return redirect("findings:detail", pk=finding.pk)
        messages.success(request, _("Recheck queued.") if created else _("A check is already running."))
        return redirect("domains:detail", pk=finding.domain_id)
    if finding.connection_id:
        connection = finding.connection
        if not connection.is_active:
            messages.error(request, _("Reconnect the service before rechecking."))
            return redirect("integrations:detail", pk=connection.pk)
        services._event(finding, "recheck_requested", actor=request.user)
        enqueue("sync_connection", request.organization, {"connection": connection.pk},
                dedupe_key=f"sync:{connection.pk}")
        messages.success(request, _("A fresh sync was queued."))
        return redirect("integrations:detail", pk=connection.pk)
    messages.info(request, _("This finding cannot be rechecked automatically."))
    return redirect("findings:detail", pk=finding.pk)


@worker_required
@require_POST
def add_comment(request, pk):
    finding = _finding(request, pk)
    form = NoteForm(request.POST)
    if form.is_valid():
        services.comment(finding, request.user, form.cleaned_data["note"])
        messages.success(request, _("Note added."))
    else:
        messages.error(request, _("Write a note of up to 500 characters."))
    return redirect("findings:detail", pk=finding.pk)


@owner_required
@require_POST
def accept_risk(request, pk):
    finding = _finding(request, pk)
    form = RiskExceptionForm(request.POST)
    if not finding.is_open:
        messages.error(request, _("Only open findings can be accepted as a risk."))
    elif form.is_valid():
        expires = timezone.make_aware(datetime.combine(form.cleaned_data["expires_on"], time(23, 59)))
        services.accept_risk(finding, request.user, form.cleaned_data["reason"], expires)
        audit(request.organization, request.user, "finding.risk_accepted", finding.pk)
        messages.success(request, _("Risk accepted until %(date)s. It reopens automatically after that.")
                         % {"date": form.cleaned_data["expires_on"]})
    else:
        for errors in form.errors.values():
            messages.error(request, errors[0])
    return redirect("findings:detail", pk=finding.pk)


@worker_required
@require_POST
def close_imported(request, pk):
    finding = _finding(request, pk)
    if finding.source != Finding.Source.IMPORTED:
        raise PermissionDenied
    form = NoteForm(request.POST)
    if not form.is_valid():
        messages.error(request, _("Explain how the fix was confirmed."))
        return redirect("findings:detail", pk=finding.pk)
    services.close_imported(finding, request.user, form.cleaned_data["note"])
    messages.success(request, _("Imported finding closed with your note."))
    return redirect("findings:detail", pk=finding.pk)


AI_REASONS = {
    "not_configured": gettext_lazy("AI explanations are not configured on this server."),
    "demo": gettext_lazy("Demo workspaces never call the AI service. This is the built-in guidance."),
    "not_opted_in": gettext_lazy("An owner has not turned on AI explanations for this workspace."),
    "role": gettext_lazy("Viewers cannot request AI explanations."),
    "budget": gettext_lazy("The AI budget for this pilot is used up."),
    "user_limit": gettext_lazy("You reached today's limit for AI explanations."),
    "timeout": gettext_lazy("The AI service did not answer in time."),
    "unreachable": gettext_lazy("The AI service could not be reached."),
    "provider_error": gettext_lazy("The AI service returned an error."),
    "bad_response": gettext_lazy("The AI answer could not be read."),
}


@worker_required
@require_POST
def explain(request, pk):
    from django.utils import translation

    from core.ai import AIUnavailable, explain as ai_explain, fallback

    finding = _finding(request, pk)
    notice = ""
    try:
        result = ai_explain(finding, request.user, translation.get_language() or "ar")
    except AIUnavailable as unavailable:
        result = fallback(finding)
        notice = AI_REASONS.get(unavailable.code, AI_REASONS["provider_error"])
    if not request.headers.get("HX-Request"):
        messages.info(request, result["summary"])
        return redirect("findings:detail", pk=finding.pk)
    return render(request, "findings/_explain.html", {"result": result, "notice": notice, "finding": finding})
