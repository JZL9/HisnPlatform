from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from core.flags import flag_required
from organizations.tenancy import audit, worker_required, workspace_required

from .models import Lookalike

DECISIONS = {"dismiss": Lookalike.Status.DISMISSED, "takedown": Lookalike.Status.TAKEDOWN,
             "watch": Lookalike.Status.ACTIVE}


@flag_required("brandwatch")
@workspace_required()
def index(request):
    items = Lookalike.objects.filter(organization=request.organization).select_related("source")
    return render(request, "brandwatch/index.html", {
        "items": items, "can_decide": request.membership.role in ("owner", "analyst"),
        "has_domains": request.organization.domains.filter(status="verified").exists(),
    })


@flag_required("brandwatch")
@worker_required
@require_POST
def decide(request, pk):
    item = get_object_or_404(Lookalike, pk=pk, organization=request.organization)
    status = DECISIONS.get(request.POST.get("decision", ""))
    if status:
        item.status, item.decided_by = status, request.user
        item.save(update_fields=["status", "decided_by"])
        audit(request.organization, request.user, f"brandwatch.{request.POST['decision']}", item.name)
        messages.success(request, _("Saved."))
    return redirect("brandwatch:index")
