"""Sample data for the newer features in demo workspaces. No network calls."""
from django.utils import timezone


def seed_extras(organization, owner):
    from brandwatch.models import Lookalike
    from breaches.jobs import record_exposure
    from breaches.providers import MockBreachProvider
    from mailguard import services as mail
    from mailguard.models import MailConnection, Mode

    domains = list(organization.domains.filter(status="verified"))
    if not domains:
        return
    source = domains[-1]
    label, _, tld = source.name.partition(".")
    for bad, good in (("i", "l"), ("o", "0"), ("e", "3"), ("a", "4")):
        if bad in label:
            typo = label.replace(bad, good, 1)
            break
    else:
        typo = label + label[-1]
    for name, has_mx in ((f"{typo}.{tld}", True), (f"{label}-login.{tld}", False)):
        Lookalike.objects.get_or_create(organization=organization, name=name, defaults=dict(
            source=source, has_address=True, has_mx=has_mx, last_checked=timezone.now(),
            mx_seen_at=timezone.now() if has_mx else None))
    provider = MockBreachProvider()
    for domain in domains:
        for record in provider.search_domain(domain.name):
            record_exposure(organization, domain.name, record)
    if mail.active_connection(organization) is None:
        connection = mail.start_connection(organization, owner, MailConnection.Provider.FIXTURE)
        mail.finish_consent(connection, owner, {})
        mail.change_mode(connection, owner, Mode.QUARANTINE, True)
        mail.poll(connection)
