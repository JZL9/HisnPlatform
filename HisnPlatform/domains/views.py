from django.contrib import messages
from django.http import HttpResponse
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_POST, require_safe

from accounts import onboarding
from billing import entitlements
from findings import scoring
from findings.models import Finding
from organizations.tenancy import audit, owner_required, worker_required, workspace_required

from .controls import CONTROLS, REASONS, SEVERITY_LABELS
from .forms import DomainForm, ImportFindingsForm
from .models import CheckRun, Domain
from .report import get_or_build
from .services import CheckRefused, import_findings, request_check, stop_monitoring
from .verification import VERIFICATION_FILE_PATH, VerificationError, has_proof

REFUSAL_MESSAGES = {
    "not_verified": gettext_lazy("Prove ownership of this domain before running checks."),
    "cooldown": gettext_lazy("A check ran a moment ago. Please wait two minutes before rechecking."),
    "quick_limit": gettext_lazy("You used today's quick scans for your plan. Prove you own the domain to "
                                "scan any time, or upgrade for more quick scans."),
}


def _domain(request, pk):
    return get_object_or_404(Domain, pk=pk, organization=request.organization)


def _latest_run(domain):
    return domain.runs.filter(status__in=[CheckRun.Status.COMPLETE, CheckRun.Status.PARTIAL]).first()


PAGE_SIZE = 10


@workspace_required()
def index(request):
    all_domains = request.organization.domains.all()
    query = request.GET.get("q", "").strip()[:100]
    status = request.GET.get("status", "")
    domains = all_domains
    if query:
        domains = domains.filter(Q(name__icontains=query) | Q(label__icontains=query))
    if status in Domain.Status.values:
        domains = domains.filter(status=status)
    else:
        status = ""
    page_obj = Paginator(domains.order_by("name", "pk"), PAGE_SIZE).get_page(request.GET.get("page"))
    on_page = Domain.objects.filter(pk__in=[domain.pk for domain in page_obj]).order_by("name", "pk").prefetch_related(
        Prefetch("runs", queryset=CheckRun.objects.order_by("-created_at"))
    )
    rows = []
    for domain in on_page:
        finished = [run for run in domain.runs.all() if run.is_finished_ok]
        rows.append({"domain": domain, "run": finished[0] if finished else None})
    filters = request.GET.copy()
    filters.pop("page", None)
    context = {
        "rows": rows,
        "page_obj": page_obj,
        "query": query,
        "status": status,
        "status_choices": Domain.Status.choices,
        "is_filtered": bool(query or status),
        "has_any_domain": all_domains.exists(),
        "filter_query": filters.urlencode(),
        "limit": entitlements.domain_limit(request.organization),
        "active_count": entitlements.active_domain_count(request.organization),
        "can_add": entitlements.can_add_domain(request.organization),
    }
    return render(request, "domains/index.html", context)


@owner_required
def create(request):
    organization = request.organization
    if not entitlements.can_add_domain(organization):
        messages.error(request, _("Your plan allows %(count)s monitored domains. Pause one or upgrade first.")
                       % {"count": entitlements.domain_limit(organization)})
        return redirect("domains:index")
    domain = Domain(organization=organization, owner=request.user)
    if request.method == "POST":
        form = DomainForm(request.POST, instance=domain)
        if form.is_valid():
            domain = form.save()
            if request.session.get(onboarding.PENDING_DOMAIN) == domain.name:
                request.session.pop(onboarding.PENDING_DOMAIN)
            audit(organization, request.user, "domain.added", domain.name)
            messages.success(
                request,
                _("%(name)s was added. Prove ownership to start scanning.") % {"name": domain.display_name},
            )
            return redirect("domains:detail", pk=domain.pk)
    else:
        form = DomainForm(instance=domain, initial={"name": onboarding.pending_domain(request) or ""})
    return render(request, "domains/form.html", {"form": form, "title": _("Add a domain")})


@workspace_required()
def detail(request, pk):
    domain = _domain(request, pk)
    latest = _latest_run(domain)
    active = domain.runs.filter(status__in=CheckRun.ACTIVE).first()
    observations = list(latest.observations.all()) if latest else []
    summary = scoring.compute(observations) if latest else None
    open_findings = domain.findings.filter(status__in=Finding.OPEN_STATES).select_related("assignee")
    context = {
        "domain": domain,
        "latest": latest,
        "active": active,
        "observations": observations,
        "show_technical": _can_see_technical(request, latest),
        "summary": summary,
        "controls": CONTROLS,
        "reasons": REASONS,
        "severity_labels": SEVERITY_LABELS,
        "open_findings": open_findings,
        "runs": domain.runs.all()[:10],
        "uptime": _uptime(domain),
    }
    return render(request, "domains/detail.html", context)


def _can_see_technical(request, run):
    return request.membership.can_work or (run is not None and run.requested_by_id == request.user.pk)


def _uptime(domain):
    https = domain.observations.filter(control="web.https").order_by("-checked_at")[:30]
    values = [obs.result for obs in https if obs.result in ("pass", "fail")]
    if not values:
        return None
    return {"percent": round(values.count("pass") * 100 / len(values)), "samples": len(values)}


@owner_required
def update(request, pk):
    domain = _domain(request, pk)
    original_name = domain.name
    if request.method == "POST":
        form = DomainForm(request.POST, instance=domain)
        if form.is_valid():
            domain = form.save(commit=False)
            if domain.name != original_name:
                domain.reset_verification()
                stop_monitoring(domain)
                messages.warning(
                    request,
                    _("The domain name changed, so you need to prove ownership again."),
                )
            domain.save()
            audit(request.organization, request.user, "domain.updated", domain.name)
            messages.success(request, _("%(name)s was updated.") % {"name": domain.display_name})
            return redirect("domains:detail", pk=domain.pk)
    else:
        form = DomainForm(instance=domain)
    return render(request, "domains/form.html", {"form": form, "title": _("Edit domain")})


@owner_required
def delete(request, pk):
    domain = _domain(request, pk)
    if request.method == "POST":
        name = domain.name
        stop_monitoring(domain)
        domain.delete()
        audit(request.organization, request.user, "domain.deleted", name)
        messages.success(request, _("%(name)s was deleted.") % {"name": name})
        return redirect("domains:index")
    return render(request, "domains/confirm_delete.html", {"domain": domain})


@worker_required
@require_POST
def verify(request, pk):
    domain = _domain(request, pk)
    method = request.POST.get("method", Domain.Method.DNS)
    if method not in Domain.Method.values:
        method = Domain.Method.DNS
    add_dns_proof = domain.is_verified and domain.verification_method == Domain.Method.FILE and method == Domain.Method.DNS

    if domain.is_verified and not add_dns_proof:
        messages.info(request, _("This domain is already verified."))
        return redirect("domains:detail", pk=domain.pk)

    if domain.challenge_expired:
        messages.error(request, _("This challenge has expired. Generate a new one and update your TXT record."))
        return redirect("domains:detail", pk=domain.pk)

    if request.organization.is_demo:
        messages.info(request, _("Demo domains are pre-verified sample data."))
        return redirect("domains:detail", pk=domain.pk)

    try:
        found = has_proof(domain, method)
    except VerificationError:
        if method == Domain.Method.FILE:
            messages.error(request, _("We could not reach %(name)s over HTTPS right now. Please try again in a few "
                                      "minutes.") % {"name": domain.name})
        else:
            messages.error(
                request,
                _("We could not reach the DNS servers right now. Please try again in a few minutes."),
            )
        return redirect("domains:detail", pk=domain.pk)

    if found:
        current = Domain.objects.filter(
            pk=domain.pk, organization=domain.organization, name=domain.name, status=domain.status,
            verification_method=domain.verification_method, verification_token=domain.verification_token,
        )
        domain.mark_verified(method)
        with transaction.atomic():
            if not current.update(status=domain.status, verification_method=method, verified_at=domain.verified_at,
                                  verification_checked_at=domain.verification_checked_at, updated_at=domain.verified_at):
                return redirect("domains:detail", pk=domain.pk)
            audit(request.organization, request.user, "domain.verified", domain.name, method=method)
        if add_dns_proof:
            messages.success(request, _("DNS ownership verified."))
            return redirect("domains:detail", pk=domain.pk)
        try:
            run, created = request_check(domain, request.user, trigger="verification")
        except CheckRefused:
            created = False
        if created:
            audit(request.organization, request.user, "check.requested", domain.name, run=run.pk)
            messages.success(request, _("Ownership verified. The first full scan of %(name)s has started.")
                             % {"name": domain.display_name})
        else:
            messages.success(request, _("Ownership verified. You can now scan %(name)s.") % {"name": domain.display_name})
    elif method == Domain.Method.FILE:
        messages.warning(request, _("We could not read the token at %(path)s on %(name)s yet. Check the file "
                                    "name and that it opens over HTTPS, then try again.")
                         % {"path": VERIFICATION_FILE_PATH, "name": domain.name})
    else:
        messages.warning(
            request,
            _("We did not find the TXT record yet. DNS changes can take up to an hour, then try again."),
        )
    return redirect("domains:detail", pk=domain.pk)


@worker_required
@require_safe
def verification_file(request, pk):
    """The file the customer uploads to /.well-known/hisn-verify.txt."""
    domain = _domain(request, pk)
    response = HttpResponse(domain.verification_token + "\n", content_type="text/plain; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="hisn-verify.txt"'
    return response


@owner_required
@require_POST
def regenerate_challenge(request, pk):
    domain = _domain(request, pk)
    if domain.is_verified:
        messages.info(request, _("This domain is already verified."))
    else:
        domain.reset_verification()
        domain.save()
        audit(request.organization, request.user, "domain.challenge_regenerated", domain.name)
        messages.success(request, _("A new challenge was created. Replace the old TXT value with the new one."))
    return redirect("domains:detail", pk=domain.pk)


@worker_required
@require_POST
def run_check(request, pk):
    domain = _domain(request, pk)
    try:
        run, created = request_check(domain, request.user)
    except CheckRefused as refusal:
        messages.error(request, REFUSAL_MESSAGES[refusal.code])
        return redirect("domains:detail", pk=domain.pk)
    if created:
        audit(request.organization, request.user, "check.requested", domain.name, run=run.pk)
        messages.success(request, _("Check queued. Results appear here when it finishes."))
    else:
        messages.info(request, _("A check is already running for this domain."))
    return redirect("domains:detail", pk=domain.pk)


@workspace_required()
def run_status(request, pk, run_pk):
    domain = _domain(request, pk)
    run = get_object_or_404(CheckRun, pk=run_pk, domain=domain, organization=request.organization)
    response = render(request, "domains/_run_status.html", {"run": run, "domain": domain})
    if not run.is_active and request.headers.get("HX-Request"):
        response["HX-Refresh"] = "true"
    return response


@workspace_required()
def runs(request, pk):
    domain = _domain(request, pk)
    page = Paginator(domain.runs.all(), 20).get_page(request.GET.get("page"))
    return render(request, "domains/runs.html", {"domain": domain, "page": page})


@workspace_required()
def run_detail(request, pk, run_pk):
    domain = _domain(request, pk)
    run = get_object_or_404(CheckRun, pk=run_pk, domain=domain, organization=request.organization)
    observations = run.observations.all()
    return render(request, "domains/run_detail.html", {
        "domain": domain, "run": run, "observations": observations, "controls": CONTROLS,
        "reasons": REASONS, "summary": scoring.compute(observations),
        "hide_evidence": not _can_see_technical(request, run),
    })


@workspace_required()
def run_report(request, pk, run_pk):
    domain = _domain(request, pk)
    run = get_object_or_404(CheckRun, pk=run_pk, domain=domain, organization=request.organization)
    if run.is_active or not run.observations.exists():
        return render(request, "domains/_report.html", {"report": None, "run": run, "domain": domain})
    report = get_or_build(run, request.organization, request.user, get_language() or "ar")
    titles = {o.pk: o.control for o in run.observations.all()}
    risks = [{**risk, "evidence": [(oid, titles[oid]) for oid in risk["observation_ids"] if oid in titles]}
             for risk in report.data.get("risks", [])]
    wins = [{**win, "evidence": [(oid, titles[oid]) for oid in win["observation_ids"] if oid in titles]}
            for win in report.data.get("quick_wins", [])]
    return render(request, "domains/_report.html", {
        "report": report, "run": run, "domain": domain, "risks": risks, "quick_wins": wins,
        "evidence_in_history": request.GET.get("evidence") == "page" and not _can_see_technical(request, run),
    })


@owner_required
@require_POST
def toggle_monitoring(request, pk):
    domain = _domain(request, pk)
    if domain.monitoring_enabled:
        domain.monitoring_enabled = False
        stop_monitoring(domain)
        messages.success(request, _("Monitoring paused for %(name)s. Its history is kept.") % {"name": domain.display_name})
    elif entitlements.can_add_domain(request.organization):
        domain.monitoring_enabled = True
        messages.success(request, _("Monitoring resumed for %(name)s.") % {"name": domain.display_name})
    else:
        messages.error(request, _("Your plan's monitored domain limit is reached. Pause another domain first."))
        return redirect("domains:detail", pk=domain.pk)
    domain.save(update_fields=["monitoring_enabled"])
    audit(request.organization, request.user, "domain.monitoring_toggled", domain.name, enabled=domain.monitoring_enabled)
    return redirect("domains:detail", pk=domain.pk)


@worker_required
@require_POST
def set_fixture(request, pk):
    domain = _domain(request, pk)
    if not request.organization.is_demo:
        messages.error(request, _("Sample data can only be changed in the demo workspace."))
        return redirect("domains:detail", pk=domain.pk)
    state = request.POST.get("state")
    if state not in {"initial", "corrected"}:
        messages.error(request, _("Unknown sample state."))
        return redirect("domains:detail", pk=domain.pk)
    domain.fixture_state = state
    domain.save(update_fields=["fixture_state"])
    audit(request.organization, request.user, "demo.fixture_changed", domain.name, state=state)
    messages.success(request, _("Demo sample data switched. Run a recheck to see the new evidence."))
    return redirect("domains:detail", pk=domain.pk)


@worker_required
def import_view(request, pk):
    domain = _domain(request, pk)
    form = ImportFindingsForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            created = import_findings(request.organization, domain, form.cleaned_data["data"], request.user)
        except ValueError:
            form.add_error("data", _("The data must be a JSON list of findings, each with a title."))
        else:
            audit(request.organization, request.user, "findings.imported", domain.name, count=len(created))
            messages.success(request, _("%(count)s imported findings were added and labeled as imported.") % {"count": len(created)})
            return redirect("findings:index")
    return render(request, "domains/import.html", {"domain": domain, "form": form})
