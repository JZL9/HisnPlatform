"""Daily lookalike check (F2b, EM7). Alerts once when a lookalike appears and once when it gets MX."""
from django.db import IntegrityError
from django.utils import timezone

from notifications.services import notify
from organizations.tenancy import audit
from mailguard.detect import is_lookalike

from . import lookup
from .models import Lookalike
from .permutations import candidates, split


def _registrable(name):
    label, tld = split(name)
    return f"{label}.{tld}"


def check_organization(organization):
    found = 0
    for domain in organization.domains.filter(status="verified"):
        label, _tld = split(domain.name)
        names = set(candidates(domain.name))
        ct_hits = {_registrable(n) for n in lookup.ct_names(label)}
        ct_hits = {n for n in ct_hits if n != _registrable(domain.name) and is_lookalike(n, {domain.name})}
        for name in sorted(names | ct_hits):
            state = lookup.registered(name)
            existing = Lookalike.objects.filter(organization=organization, name=name).first()
            if state is None:
                continue
            has_address, has_mx = state
            if not (has_address or has_mx):
                if existing and existing.status == Lookalike.Status.ACTIVE:
                    existing.status, existing.last_checked = Lookalike.Status.GONE, timezone.now()
                    existing.save(update_fields=["status", "last_checked"])
                continue
            found += 1
            _record(organization, domain, name, has_address, has_mx, name in ct_hits, existing)
    return found


def _record(organization, domain, name, has_address, has_mx, in_ct, existing):
    now = timezone.now()
    if existing is None:
        try:
            existing = Lookalike.objects.create(organization=organization, source=domain, name=name,
                                                has_address=has_address, has_mx=has_mx, seen_in_ct=in_ct,
                                                mx_seen_at=now if has_mx else None, last_checked=now)
        except IntegrityError:
            return
        audit(organization, None, "brandwatch.lookalike_found", name, mx=has_mx)
        if not has_mx:
            notify(organization, "lookalike", {"asset": existing.display_name}, "/app/brand/",
                   f"lookalike:{organization.pk}:{name}", severity="warning")
    else:
        became_mx = has_mx and not existing.has_mx
        existing.has_address, existing.has_mx = has_address, has_mx
        existing.seen_in_ct = existing.seen_in_ct or in_ct
        existing.last_checked = now
        if existing.status == Lookalike.Status.GONE:
            existing.status = Lookalike.Status.ACTIVE
        if became_mx:
            existing.mx_seen_at = now
        existing.save()
        if not became_mx:
            return
    if has_mx and existing.status != Lookalike.Status.DISMISSED:
        notify(organization, "lookalike_mx", {"asset": existing.display_name}, "/app/brand/",
               f"lookalike-mx:{organization.pk}:{name}", severity="high")


def known_lookalikes(organization):
    """Names that feed email sender scoring (F2 sender checks)."""
    return set(Lookalike.objects.filter(organization=organization).exclude(
        status__in=(Lookalike.Status.DISMISSED, Lookalike.Status.GONE)).values_list("name", flat=True))
