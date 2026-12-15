"""Who may do what in the staff console.

Org roles (Owner/Analyst/Viewer) and staff groups are separate systems and never
grant each other's rights. ``StaffMembership`` is the source of truth for staff
group and level; Django ``Group`` membership is kept in sync for permissions.
"""
from .models import QUEUE_GROUPS, Level, StaffGroup, StaffMembership


def staff_profile(user):
    if not getattr(user, "is_authenticated", False) or not user.is_platform_staff:
        return None
    return getattr(user, "staff_profile", None)


def is_active_staff(user):
    profile = staff_profile(user)
    return profile is not None and profile.is_active


def memberships(user):
    profile = staff_profile(user)
    if profile is None:
        return StaffMembership.objects.none()
    return profile.memberships.select_related("group")


def group_codes(user):
    return {m.group.name for m in memberships(user)}


def is_platform_admin(user):
    return is_active_staff(user) and StaffGroup.PLATFORM_ADMIN.value in group_codes(user)


def queue_groups(user):
    """Queues the user may see: all for a Platform Admin, else their own groups."""
    if not is_active_staff(user):
        return []
    if is_platform_admin(user):
        return [g.value for g in QUEUE_GROUPS]
    codes = group_codes(user)
    return [g.value for g in QUEUE_GROUPS if g.value in codes]


def can_view_queue(user, queue):
    return queue in queue_groups(user)


def is_lead(user, queue):
    if is_platform_admin(user):
        return True
    return is_active_staff(user) and memberships(user).filter(group__name=queue, level=Level.LEAD).exists()


def is_member(user, queue):
    return is_active_staff(user) and memberships(user).filter(group__name=queue).exists()


def can_claim(user, item):
    return can_view_queue(user, item.queue)


def can_assign(actor, item, assignee):
    """Leads assign within their own group, only to members of that group."""
    if not is_lead(actor, item.queue):
        return False
    return assignee is not None and is_member(assignee, item.queue)
