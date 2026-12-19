from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from core.flags import flag_required
from organizations.models import Role
from organizations.tenancy import audit, owner_required, worker_required, workspace_required

from . import services
from .forms import CampaignForm
from .models import Campaign, Target

EVENT_COUNTS = {
    "total": Count("pk"),
    "delivered": Count("delivered_at"),
    "opened": Count("opened_at"),
    "clicked": Count("clicked_at"),
    "reported": Count("reported_at"),
}


def workspace_campaign(request, pk):
    return get_object_or_404(Campaign, pk=pk, organization=request.organization)


@flag_required("awareness")
@workspace_required()
@require_safe
def index(request):
    campaigns = Campaign.objects.filter(organization=request.organization)
    return render(request, "awareness/index.html", {
        "page": Paginator(campaigns, 25).get_page(request.GET.get("page")),
        "is_owner": request.membership.role == Role.OWNER,
    })


@flag_required("awareness")
@owner_required
@require_http_methods(["GET", "POST"])
def create(request):
    data = request.POST if request.method == "POST" else None
    form = CampaignForm(data, request.FILES or None, organization=request.organization)
    if form.is_valid():
        send_now = "send_now" in request.POST
        with transaction.atomic():
            campaign = form.save(commit=False)
            campaign.organization = request.organization
            campaign.created_by = request.user
            campaign.acknowledged_at = timezone.now()
            if send_now:
                campaign.scheduled_at = None
            campaign.save()
            for target in form.targets:
                target.campaign = campaign
            Target.objects.bulk_create(form.targets)
            audit(request.organization, request.user, "awareness.created", campaign.pk, targets=len(form.targets))
        if send_now:
            try:
                with transaction.atomic():
                    services.schedule(campaign, request.user)
            except services.CampaignError as error:
                messages.error(request, str(error))
            else:
                messages.success(request, _("The practice email is on its way."))
        return redirect("awareness:results", pk=campaign.pk)
    return render(request, "awareness/create.html", {"form": form})


@flag_required("awareness")
@owner_required
@require_POST
def send(request, pk):
    campaign = workspace_campaign(request, pk)
    try:
        services.schedule(campaign, request.user)
    except services.CampaignError as error:
        messages.error(request, str(error))
    return redirect("awareness:results", pk=campaign.pk)


@flag_required("awareness")
@owner_required
@require_POST
def cancel(request, pk):
    campaign = workspace_campaign(request, pk)
    try:
        services.cancel(campaign, request.user)
    except services.CampaignError as error:
        messages.error(request, str(error))
    return redirect("awareness:results", pk=campaign.pk)


@flag_required("awareness")
@workspace_required()
@require_safe
def results(request, pk):
    campaign = workspace_campaign(request, pk)
    targets = campaign.targets.all()
    show_details = request.membership.role in (Role.OWNER, Role.ANALYST)
    context = {
        "campaign": campaign, "totals": targets.aggregate(**EVENT_COUNTS), "show_details": show_details,
        "is_owner": request.membership.role == Role.OWNER,
        "can_cancel": campaign.status in (Campaign.Status.DRAFT, Campaign.Status.SCHEDULED, Campaign.Status.SENDING),
    }
    if show_details:
        context.update(
            departments=targets.values("department").annotate(**EVENT_COUNTS).order_by("department"),
            targets=targets.order_by(F("clicked_at").desc(nulls_last=True), "email"),
            fell=targets.filter(clicked_at__isnull=False, reported_at__isnull=True).order_by("-clicked_at"),
            training=Target.objects.filter(campaign__organization=request.organization, clicked_at__isnull=False)
            .values("email").annotate(campaigns_clicked=Count("campaign", distinct=True))
            .filter(campaigns_clicked__gte=2).order_by("email"),
        )
    return render(request, "awareness/results.html", context)


@flag_required("awareness")
@worker_required
@require_POST
@transaction.atomic
def mark_reported(request, pk, target_pk):
    campaign = workspace_campaign(request, pk)
    target = get_object_or_404(campaign.targets, pk=target_pk, delivered_at__isnull=False)
    if campaign.targets.filter(pk=target.pk, reported_at__isnull=True).update(reported_at=timezone.now()):
        audit(request.organization, request.user, "awareness.reported", campaign.pk, target_id=target.pk)
    return redirect("awareness:results", pk=campaign.pk)
