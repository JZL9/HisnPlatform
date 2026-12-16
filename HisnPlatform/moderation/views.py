from django.apps import apps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods, require_POST

from core.flags import flag_required
from staff import permissions
from staff import services as staff_services
from staff.decorators import staff_required
from staff.models import QueueItem

from . import queues, services
from .adapters import ADAPTERS
from .forms import AppealDecisionForm, AppealForm, DecisionForm, ReportForm
from .models import Appeal, ModerationCase

QUEUE = services.QUEUE
CASE_KINDS = (queues.HELD, queues.HIDDEN, queues.REPORTED)


@flag_required("moderation")
@login_required
def my_cases(request):
    cases = ModerationCase.objects.filter(author=request.user).exclude(
        status=ModerationCase.Status.PUBLISHED).select_related("appeal")[:50]
    return render(request, "moderation/mine.html", {"cases": cases})


@flag_required("moderation")
@login_required
@require_http_methods(["GET", "POST"])
def appeal(request, pk):
    case = get_object_or_404(ModerationCase, pk=pk, author=request.user)
    form = AppealForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.appeal(case, request.user, form.cleaned_data["text"])
        except services.ModerationError:
            messages.error(request, _("This decision can no longer be appealed."))
        else:
            messages.success(request, _("Appeal sent. A different moderator will review it."))
        return redirect("moderation:mine")
    return render(request, "moderation/appeal.html", {"case": case, "form": form})


@flag_required("moderation")
@login_required
@require_POST
def report(request, label, object_id):
    adapter = ADAPTERS.get(label)
    if adapter is None:
        raise Http404
    try:
        model = apps.get_model(label)
    except (LookupError, ValueError):
        raise Http404 from None
    obj = get_object_or_404(model, pk=object_id)
    if not adapter.can_report(obj, request.user):
        raise PermissionDenied
    form = ReportForm(request.POST)
    if form.is_valid():
        services.report(obj, request.user, form.cleaned_data["reason"])
        messages.success(request, _("Thanks. A moderator will review this."))
    else:
        messages.error(request, _("Describe the problem to report it."))
    back = request.POST.get("next", "")
    if not url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        back = "/"
    return redirect(back)


@flag_required("moderation")
@staff_required()
@require_http_methods(["GET", "POST"])
def review(request, pk):
    if not permissions.can_view_queue(request.user, QUEUE):
        raise PermissionDenied
    item = get_object_or_404(QueueItem, pk=pk, queue=QUEUE, kind__startswith="moderation_")
    is_appeal = item.kind == queues.APPEAL
    if is_appeal:
        appeal_obj = get_object_or_404(Appeal.objects.select_related("case"), pk=item.object_id)
        case = appeal_obj.case
        form = AppealDecisionForm(request.POST or None)
    else:
        appeal_obj = None
        case = get_object_or_404(ModerationCase, pk=item.object_id)
        form = DecisionForm(request.POST or None)
    if request.method == "GET":
        staff_services.audit_staff(request.user, "moderation.viewed", case, request=request)
    can_decide = item.status in QueueItem.ACTIVE and (
        permissions.is_lead(request.user, QUEUE) or item.assignee_id == request.user.pk)
    if request.method == "POST":
        if not can_decide:
            raise PermissionDenied
        if form.is_valid():
            try:
                if is_appeal:
                    services.decide_appeal(request.user, item, form.cleaned_data["outcome"] == "overturn",
                                           form.cleaned_data["reason"], request=request)
                else:
                    services.decide(request.user, item, form.cleaned_data["decision"],
                                    form.cleaned_data["reason"], request=request)
            except services.ModerationError:
                return HttpResponse(_("This item was already decided."), status=409)
            messages.success(request, _("Decision saved."))
            return redirect("staff:queue_item", queue=QUEUE, pk=item.pk)
    verdict = case.verdicts.order_by("-created_at").first()
    return render(request, "moderation/review.html", {
        "item": item, "case": case, "appeal": appeal_obj, "verdict": verdict, "form": form,
        "can_decide": can_decide, "stats": services.agreement_stats(),
    }, status=400 if form.errors else 200)
