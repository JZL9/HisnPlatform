from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from .models import AuditEvent, Membership, Role

SESSION_KEY = "active_organization_id"

SECRET_KEYS = {"token", "secret", "password", "key", "code", "credentials", "refresh_token", "access_token"}


def memberships_for(user):
    if not user.is_authenticated:
        return Membership.objects.none()
    return Membership.objects.filter(user=user).select_related("organization")


def resolve_membership(request):
    memberships = memberships_for(request.user)
    active_id = request.session.get(SESSION_KEY)
    membership = None
    if active_id:
        membership = memberships.filter(organization_id=active_id).first()
    if membership is None:
        membership = memberships.order_by("created_at").first()
        if membership is not None:
            request.session[SESSION_KEY] = membership.organization_id
    return membership


def company_account_required(view):
    """Signed in with a company account. Staff and consultants never join or create workspaces."""

    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_company:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapped


def workspace_required(roles=None):
    allowed = set(roles) if roles else {Role.OWNER, Role.ANALYST, Role.VIEWER}

    def decorator(view):
        @login_required
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            # Org roles and staff groups never grant each other's rights: only
            # company accounts use workspaces (phase-0 A-0-5, F0-SA4).
            if not request.user.is_company:
                raise PermissionDenied
            membership = getattr(request, "membership", None)
            if membership is None:
                return redirect("organizations:create")
            if membership.role not in allowed:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapped

    return decorator


owner_required = workspace_required([Role.OWNER])
worker_required = workspace_required([Role.OWNER, Role.ANALYST])


def scrub(detail):
    clean = {}
    for key, value in (detail or {}).items():
        if any(word in key.lower() for word in SECRET_KEYS):
            continue
        if isinstance(value, (str, int, float, bool)) or value is None:
            clean[key] = value if not isinstance(value, str) else value[:200]
    return clean


def audit(organization, actor, action, target="", **detail):
    return AuditEvent.objects.create(
        organization=organization,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        target=str(target)[:120],
        detail=scrub(detail),
    )
