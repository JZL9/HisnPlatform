from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from billing import entitlements
from notifications.services import notify
from organizations.models import Organization
from organizations.tenancy import audit, worker_required, workspace_required

from .analyzer import AnalysisRejected, analyze
from .forms import DecisionForm, ReviewAssignForm, ReviewForm, VerificationForm
from .models import ReviewCase, ReviewEvent
from .signals import EVENT_KINDS, UNKNOWNS, VERDICTS, describe

REJECTIONS = {
    "too_large": gettext_lazy("The message is larger than 256 KB."),
    "too_nested": gettext_lazy("The email has too many nested parts to analyse safely."),
    "too_many_parts": gettext_lazy("The email has too many parts to analyse safely."),
    "timeout": gettext_lazy("The message took too long to analyse. Paste only the relevant part."),
    "empty": gettext_lazy("The message is empty."),
    "malformed": gettext_lazy("The file could not be read as an email."),
}


@workspace_required()
def index(request):
    cases = request.organization.review_cases.select_related("assignee")
    status = request.GET.get("status", "")
    if status == "open":
        cases = cases.exclude(status__in=[ReviewCase.Status.CLOSED, ReviewCase.Status.ESCALATED])
    elif status in ReviewCase.Status.values:
        cases = cases.filter(status=status)
    page = Paginator(cases, 20).get_page(request.GET.get("page"))
    return render(request, "reviews/index.html", {
        "page": page, "status": status, "verdicts": VERDICTS, "statuses": ReviewCase.Status.choices,
        "remaining": entitlements.reviews_remaining(request.organization),
        "limit": entitlements.plan_for(request.organization).monthly_message_reviews,
    })


@worker_required
@sensitive_post_parameters("message_text", "expected_account_suffix")
def create(request):
    organization = request.organization
    form = ReviewForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        upload = data.get("eml_file")
        raw = upload.read(256 * 1024 + 1) if upload else None
        try:
            analysis = analyze(
                text=None if raw is not None else data["message_text"],
                eml_bytes=raw,
                vendor_domain=data["vendor_domain"],
                expected_account_suffix=data["expected_account_suffix"],
            )
        except AnalysisRejected as rejection:
            form.add_error(None, REJECTIONS.get(rejection.code, REJECTIONS["malformed"]))
        except Exception:
            form.add_error(None, REJECTIONS["malformed"])
        else:
            with transaction.atomic():
                Organization.objects.select_for_update().get(pk=organization.pk)
                if entitlements.reviews_remaining(organization) <= 0:
                    messages.error(request, _("This month's message reviews for your plan are used up."))
                    return redirect("reviews:index")
                case = ReviewCase.objects.create(
                    organization=organization, kind=data["kind"], verdict=analysis.verdict, score=analysis.score,
                    signals=analysis.signals, unknowns=analysis.unknowns, payment_related=analysis.payment_related,
                    vendor_domain=data["vendor_domain"], input_size_bytes=analysis.size_bytes,
                    created_by=request.user,
                )
                case.reference = f"MR-{case.pk:05d}"
                case.save(update_fields=["reference"])
                ReviewEvent.objects.create(case=case, actor=request.user, kind="created", note=analysis.verdict)
            del raw
            audit(organization, request.user, "review.created", case.reference, verdict=case.verdict)
            messages.success(request, _("Review %(ref)s created. The original text was not stored.") % {"ref": case.reference})
            return redirect("reviews:detail", pk=case.pk)
    return render(request, "reviews/create.html", {
        "form": form, "remaining": entitlements.reviews_remaining(organization),
    })


def _case(request, pk):
    return get_object_or_404(ReviewCase, pk=pk, organization=request.organization)


@workspace_required()
def detail(request, pk):
    case = _case(request, pk)
    can_work = request.membership.can_work
    return render(request, "reviews/detail.html", {
        "case": case,
        "signals": describe(case.signals),
        "unknowns": [UNKNOWNS.get(code, code) for code in case.unknowns],
        "verdict_label": VERDICTS.get(case.verdict, case.verdict),
        "events": case.events.select_related("actor"),
        "event_kinds": EVENT_KINDS,
        "can_work": can_work,
        "assign_form": ReviewAssignForm(organization=request.organization) if can_work else None,
        "verify_form": VerificationForm() if can_work else None,
        "decision_form": DecisionForm() if can_work else None,
    })


@worker_required
@require_POST
def assign(request, pk):
    case = _case(request, pk)
    form = ReviewAssignForm(request.POST, organization=request.organization)
    if not form.is_valid() or not case.is_open:
        messages.error(request, _("Choose an analyst for an open review."))
        return redirect("reviews:detail", pk=pk)
    case.assignee = form.cleaned_data["assignee"]
    case.status = ReviewCase.Status.ASSIGNED
    case.save(update_fields=["assignee", "status"])
    ReviewEvent.objects.create(case=case, actor=request.user, kind="assigned", note=case.assignee.get_username())
    if case.assignee != request.user:
        notify(request.organization, "review_assigned", {"reference": case.reference}, f"/app/reviews/{case.pk}/",
               f"review-assigned:{case.pk}:{case.assignee_id}", recipients=[case.assignee])
    messages.success(request, _("Assigned."))
    return redirect("reviews:detail", pk=pk)


@worker_required
@require_POST
def record_verification(request, pk):
    case = _case(request, pk)
    form = VerificationForm(request.POST)
    if not form.is_valid() or not case.is_open:
        messages.error(request, _("Choose how it was checked and the result."))
        return redirect("reviews:detail", pk=pk)
    case.verification_method = form.cleaned_data["method"]
    case.outcome = form.cleaned_data["outcome"]
    case.status = ReviewCase.Status.VERIFYING
    case.save(update_fields=["verification_method", "outcome", "status"])
    ReviewEvent.objects.create(case=case, actor=request.user, kind="verified",
                               note=f"{case.get_verification_method_display()}: {case.get_outcome_display()}. {form.cleaned_data['note']}".strip())
    messages.success(request, _("Independent verification recorded."))
    return redirect("reviews:detail", pk=pk)


@worker_required
@require_POST
def decide(request, pk):
    case = _case(request, pk)
    form = DecisionForm(request.POST)
    if not form.is_valid() or not case.is_open:
        messages.error(request, _("Give a reason for closing or escalating."))
        return redirect("reviews:detail", pk=pk)
    decision = form.cleaned_data["decision"]
    if decision == "close" and case.payment_related and not case.outcome:
        messages.error(request, _("Record an independent verification before closing a payment change request."))
        return redirect("reviews:detail", pk=pk)
    case.status = ReviewCase.Status.CLOSED if decision == "close" else ReviewCase.Status.ESCALATED
    case.closed_at = timezone.now()
    case.save(update_fields=["status", "closed_at"])
    ReviewEvent.objects.create(case=case, actor=request.user, kind=decision, note=form.cleaned_data["reason"])
    audit(request.organization, request.user, f"review.{decision}", case.reference)
    if decision == "escalate":
        notify(request.organization, "review_escalated", {"reference": case.reference}, f"/app/reviews/{case.pk}/",
               f"review-escalated:{case.pk}", severity="high", roles=("owner",))
    messages.success(request, _("Review closed.") if decision == "close" else _("Review escalated to the owners."))
    return redirect("reviews:detail", pk=pk)
