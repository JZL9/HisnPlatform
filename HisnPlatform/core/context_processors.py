from django.conf import settings
from django.urls import reverse


def site(request):
    return {
        "HISN_ENV": settings.HISN_ENV,
        "PUBLIC_ASSETS_URL": settings.PUBLIC_ASSETS_URL,
        "DEMO_MODE_ENABLED": settings.DEMO_MODE_ENABLED,
        "DEMO_URL": settings.HOSTED_DEMO_URL or reverse("core:demo"),
        "SHOW_DEMO_LINK": settings.DEMO_MODE_ENABLED or bool(settings.HOSTED_DEMO_URL),
    }


def workspace(request):
    membership = getattr(request, "membership", None)
    if membership is None:
        return {"workspace": None}
    from billing.entitlements import plan_for
    from notifications.models import Notification
    from organizations.tenancy import memberships_for

    return {
        "workspace": membership.organization,
        "workspace_role": membership.role,
        "workspace_plan": plan_for(membership.organization),
        "workspace_memberships": memberships_for(request.user),
        "unread_alerts": Notification.objects.filter(
            recipient=request.user, organization=membership.organization, read_at__isnull=True
        ).count(),
    }
