from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe

from core.flags import flag_required
from organizations.models import Role
from organizations.tenancy import audit, worker_required, workspace_required

from .jobs import FLAG
from .models import Breach


@flag_required(FLAG)
@workspace_required()
@require_safe
def index(request):
    can_manage = request.membership.role in (Role.OWNER, Role.ANALYST)
    breaches = Breach.objects.filter(organization=request.organization).annotate(
        exposure_count=Count("exposures"),
    )
    if can_manage:
        breaches = breaches.prefetch_related("exposures")
    return render(request, "breaches/index.html", {"breaches": breaches, "can_manage": can_manage})


@flag_required(FLAG)
@worker_required
@require_POST
@transaction.atomic
def mark_handled(request, pk):
    breach = get_object_or_404(Breach.objects.select_for_update(), organization=request.organization, pk=pk)
    if breach.handled_at is None:
        breach.handled_at = timezone.now()
        breach.save(update_fields=["handled_at"])
        audit(request.organization, request.user, "breach_handled", target=breach.pk)
    return redirect("breaches:index")
