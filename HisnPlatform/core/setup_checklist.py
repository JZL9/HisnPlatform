"""The getting-started list an owner sees on the overview until the workspace is set up.

Each step reads the real state of the workspace, so the list ticks itself off as the owner works and
nothing needs to be marked by hand. It disappears once every step is done or the owner hides it.
"""
import logging

from django.urls import reverse
from django.utils.translation import gettext as _

from accounts import onboarding, two_factor
from domains.models import CheckRun
from organizations.models import Role

SETUP_KINDS = {"email", "domain", "verify"}  # next actions the list already covers

logger = logging.getLogger(__name__)


def steps(request, organization):
    user = request.user
    domains = list(organization.domains.all())
    verified = [domain for domain in domains if domain.is_verified]
    unverified = [domain for domain in domains if not domain.is_verified]
    scored = CheckRun.objects.filter(organization=organization, score__isnull=False).exists()
    pending = onboarding.pending_domain(request)
    team = (organization.memberships.count() > 1
            or organization.invitations.filter(revoked_at__isnull=True).exists())
    items = [
        {"key": "workspace", "done": True, "url": "", "text": _("Create your workspace")},
        {"key": "email", "done": bool(user.email_verified_at), "url": reverse("accounts:profile"),
         "text": _("Confirm your email address"),
         "hint": _("Open the link we emailed you. It keeps alerts and password resets reaching you.")},
        {"key": "domain", "done": bool(domains), "url": reverse("domains:create"),
         "text": (_("Add %(domain)s") % {"domain": pending}) if pending and not domains else _("Add your company domain"),
         "hint": _("The domain your email and website use, such as yourcompany.sa.")},
        {"key": "verify", "done": bool(verified),
         "url": reverse("domains:detail", args=[unverified[0].pk]) if unverified else reverse("domains:index"),
         "text": _("Prove you own the domain"),
         "hint": _("Add one DNS record at your domain provider. HISN only reads public records.")},
        {"key": "check", "done": scored,
         "url": reverse("domains:detail", args=[verified[0].pk]) if verified else reverse("domains:index"),
         "text": _("See your first security check"),
         "hint": _("It starts by itself once the domain is verified and takes about a minute.")},
        {"key": "team", "done": team, "url": reverse("organizations:index"),
         "text": _("Invite a colleague"),
         "hint": _("Whoever looks after your email or website can fix issues with you.")},
    ]
    if two_factor.available():
        items.append({"key": "two_step", "done": two_factor.is_on(user), "url": reverse("accounts:two_factor_setup"),
                      "text": _("Turn on two-step sign-in"),
                      "hint": _("A code from your phone, so a stolen password is not enough.")})
    current = next((item for item in items if not item["done"]), None)
    if current is not None:
        current["current"] = True
    return items


def checklist(request, organization):
    """The list to show, or None. Owners only; never in demos, once hidden, or once everything is done."""
    if organization.is_demo or organization.setup_hidden_at or request.membership.role != Role.OWNER:
        return None
    try:
        items = steps(request, organization)
    except Exception:
        # A helper list must never take the dashboard down with it.
        logger.exception("getting-started list failed for organization %s", organization.pk)
        return None
    done = sum(item["done"] for item in items)
    if done == len(items):
        return None
    return {"steps": items, "done": done, "total": len(items)}
