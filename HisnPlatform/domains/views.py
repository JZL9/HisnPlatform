from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .forms import DomainForm
from .models import CheckResult, Domain, Scan
from .scanner import ScanNotAllowed, run_scan, seconds_until_next_scan
from .verification import VerificationError, has_verification_record


PAGE_SIZE = 10

OUTCOME_ORDER = {
    CheckResult.Outcome.FAIL: 0,
    CheckResult.Outcome.WARN: 1,
    CheckResult.Outcome.ERROR: 2,
    CheckResult.Outcome.PASS: 3,
}

@login_required
def index(request):
    query = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")

    domains = request.user.domains.all()
    if query:
        domains = domains.filter(Q(name__icontains=query) | Q(label__icontains=query))
    if status in Domain.Status.values:
        domains = domains.filter(status=status)
    else:
        status = ""

    paginator = Paginator(domains, PAGE_SIZE)
    page_obj = paginator.get_page(request.GET.get("page"))

    filters = request.GET.copy()
    filters.pop("page", None)

    context = {
        "page_obj": page_obj,
        "query": query,
        "status": status,
        "status_choices": Domain.Status.choices,
        "is_filtered": bool(query or status),
        "has_any_domain": request.user.domains.exists(),
        "filter_query": filters.urlencode(),
    }
    return render(request, "domains/index.html", context)


@login_required
def create(request):
    domain = Domain(owner=request.user)
    if request.method == "POST":
        form = DomainForm(request.POST, instance=domain)
        if form.is_valid():
            domain = form.save()
            messages.success(
                request,
                _("%(name)s was added. Prove ownership to start scanning.") % {"name": domain.name},
            )
            return redirect("domains:detail", pk=domain.pk)
    else:
        form = DomainForm(instance=domain)
    return render(request, "domains/form.html", {"form": form, "title": _("Add a domain")})



@login_required
def detail(request, pk):
    domain = get_object_or_404(Domain, pk=pk, owner=request.user)

    latest_scan = domain.scans.filter(status=Scan.Status.COMPLETED).prefetch_related("results").first()
    results = []
    if latest_scan:
        results = sorted(latest_scan.results.all(), key=lambda result: OUTCOME_ORDER[result.outcome])

    history = Paginator(domain.scans.all(), 5).get_page(request.GET.get("page"))
    wait_seconds = seconds_until_next_scan(domain)

    context = {
        "domain": domain,
        "latest_scan": latest_scan,
        "results": results,
        "history": history,
        "wait_minutes": (wait_seconds + 59) // 60,
    }
    return render(request, "domains/detail.html", context)


@login_required
def update(request, pk):
    domain = get_object_or_404(Domain, pk=pk, owner=request.user)
    original_name = domain.name
    if request.method == "POST":
        form = DomainForm(request.POST, instance=domain)
        if form.is_valid():
            domain = form.save(commit=False)
            if domain.name != original_name:
                domain.reset_verification()
                messages.warning(
                    request,
                    _("The domain name changed, so you need to prove ownership again."),
                )
            domain.save()
            messages.success(request, _("%(name)s was updated.") % {"name": domain.name})
            return redirect("domains:detail", pk=domain.pk)
    else:
        form = DomainForm(instance=domain)
    return render(request, "domains/form.html", {"form": form, "title": _("Edit domain")})


@login_required
def delete(request, pk):
    domain = get_object_or_404(Domain, pk=pk, owner=request.user)
    if request.method == "POST":
        name = domain.name
        domain.delete()
        messages.success(request, _("%(name)s was deleted.") % {"name": name})
        return redirect("domains:index")
    return render(request, "domains/confirm_delete.html", {"domain": domain})



@login_required
@require_POST
def verify(request, pk):
    domain = get_object_or_404(Domain, pk=pk, owner=request.user)

    if domain.is_verified:
        messages.info(request, _("This domain is already verified."))
        return redirect("domains:detail", pk=domain.pk)

    try:
        found = has_verification_record(domain)
    except VerificationError:
        messages.error(
            request,
            _("We could not reach the DNS servers right now. Please try again in a few minutes."),
        )
        return redirect("domains:detail", pk=domain.pk)

    if found:
        domain.mark_verified()
        domain.save()
        messages.success(request, _("Ownership verified. You can now scan %(name)s.") % {"name": domain.name})
    else:
        messages.warning(
            request,
            _("We did not find the TXT record yet. DNS changes can take up to an hour, then try again."),
        )
    return redirect("domains:detail", pk=domain.pk)



@login_required
@require_POST
def scan(request, pk):
    domain = get_object_or_404(Domain, pk=pk, owner=request.user)
    try:
        new_scan = run_scan(domain)
    except ScanNotAllowed as error:
        messages.warning(request, str(error))
        return redirect("domains:detail", pk=domain.pk)

    if new_scan.status == Scan.Status.COMPLETED:
        messages.success(request, _("Scan finished. Score: %(score)s/100.") % {"score": new_scan.score})
    else:
        messages.error(request, new_scan.error_message)
    return redirect("domains:detail", pk=domain.pk)