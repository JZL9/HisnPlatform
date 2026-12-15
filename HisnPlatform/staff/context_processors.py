from . import permissions
from .models import StaffGroup


def console(request):
    user = getattr(request, "user", None)
    if not getattr(request, "staff_2fa_ok", False) or not permissions.is_active_staff(user):
        return {}
    labels = dict(StaffGroup.choices)
    return {
        "staff_queues": [(code, labels[code]) for code in permissions.queue_groups(user)],
        "staff_is_admin": permissions.is_platform_admin(user),
    }
