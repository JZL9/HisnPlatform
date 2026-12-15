import logging
from datetime import datetime

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone, translation
from django.utils.dateparse import parse_datetime
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_POST

from domains.controls import REASONS, SEVERITY_LABELS, control_for
from organizations.tenancy import audit, worker_required, workspace_required

from .models import Report
from .snapshot import build

logger = logging.getLogger(__name__)

LIMITATION_TEXT = {
    "read_only": gettext_lazy("HISN only reads public configuration and read-only provider settings. It does not test for vulnerabilities."),
    "point_in_time": gettext_lazy("Each result reflects the moment it was checked."),
    "score_not_certification": gettext_lazy("The configuration score is not proof of safety or a certification."),
    "published_key_not_signing": gettext_lazy("A published DKIM key does not prove that mail is being signed."),
    "provider_reported": gettext_lazy("Provider scores are reported by the provider and shown separately."),
}


def create_report(organization, user=None, kind=Report.Kind.MANUAL, language=None):
    language = language or translation.get_language() or "ar"
    now = timezone.now()
    return Report.objects.create(
        organization=organization,
        title=f"{organization.name} · {timezone.localtime(now):%Y-%m-%d}",
        kind=kind,
        language=language[:2],
        snapshot=build(organization, now),
        created_by=user,
    )


@workspace_required()
def index(request):
    page = Paginator(request.organization.reports.select_related("created_by"), 20).get_page(request.GET.get("page"))
    return render(request, "reports/index.html", {"page": page})


@worker_required
@require_POST
def create(request):
    report = create_report(request.organization, request.user)
    audit(request.organization, request.user, "report.created", report.pk)
    messages.success(request, _("Report created from the current evidence."))
    return redirect("reports:detail", pk=report.pk)


def _report(request, pk):
    return get_object_or_404(Report, pk=pk, organization=request.organization)


def _dates(snapshot):
    for key in ("generated_at", "evidence_from", "evidence_to"):
        value = snapshot.get(key)
        snapshot[f"{key}_dt"] = parse_datetime(value) if value else None
    return snapshot


def _context(request, report):
    snapshot = _dates(dict(report.snapshot))
    redacted = request.membership.role == "viewer"
    for group in ("open_findings", "resolved_findings", "accepted_findings"):
        for row in snapshot.get(group, []):
            row["title"] = row.get("title_override") or control_for(row["control"]).title
            row["remediation"] = control_for(row["control"]).remediation
            row["impact"] = control_for(row["control"]).impact
            row["due_date_d"] = datetime.fromisoformat(row["due_date"]).date() if row.get("due_date") else None
            if redacted:
                row["before"] = row["after"] = None
    for change in snapshot.get("changes", []):
        change["title"] = change.get("title_override") or control_for(change["control"]).title
        change["at_dt"] = parse_datetime(change["at"])
    for domain in snapshot.get("domains", []):
        domain["run_at_dt"] = parse_datetime(domain["run_at"]) if domain.get("run_at") else None
        for obs in domain.get("observations", []):
            obs["title"] = control_for(obs["control"]).title
            obs["reason_text"] = REASONS.get(obs.get("reason"), "")
            if redacted:
                obs["observed"] = {}
    return {
        "report": report,
        "s": snapshot,
        "redacted": redacted,
        "severity_labels": SEVERITY_LABELS,
        "limitations": [LIMITATION_TEXT[code] for code in snapshot.get("limitations", []) if code in LIMITATION_TEXT],
    }


@workspace_required()
def detail(request, pk):
    report = _report(request, pk)
    return render(request, "reports/detail.html", _context(request, report))


@workspace_required()
def pdf(request, pk):
    report = _report(request, pk)
    try:
        from weasyprint import HTML
    except (ImportError, OSError):
        logger.warning("PDF engine unavailable")
        messages.error(request, _("PDF export is not available on this server. Use your browser's print to PDF on the report page."))
        return redirect("reports:detail", pk=pk)
    with translation.override(report.language):
        html = render_to_string("reports/pdf.html", _context(request, report), request=request)
    document = HTML(string=html, base_url=request.build_absolute_uri("/")).write_pdf()
    audit(request.organization, request.user, "report.downloaded", report.pk)
    response = HttpResponse(document, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="hisn-report-{report.pk}.pdf"'
    response["Cache-Control"] = "private, no-store"
    return response
