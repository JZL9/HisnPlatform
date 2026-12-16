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


DEMO_CONSULTANT = "demo-consultant"


def seed_consultant(password=None):
    """A verified sample consultant so the marketplace can be tried from both sides."""
    from django.contrib.auth import get_user_model

    from accounts.models import AccountType
    from consultants.models import ConsultantProfile

    user, _created = get_user_model().objects.update_or_create(
        username=DEMO_CONSULTANT,
        defaults={"email": "consultant@demo.example", "first_name": "Demo", "last_name": "Consultant",
                  "is_active": True, "email_verified_at": timezone.now(), "account_type": AccountType.CONSULTANT},
    )
    if password:
        user.set_password(password)
    else:
        user.set_unusable_password()
    user.save()
    ConsultantProfile.objects.update_or_create(user=user, defaults=dict(
        display_name="Sample consultant (demo)", bio="Sample profile for the demo. Web and email security reviews "
        "for small businesses.", bio_ar="ملف تجريبي للعرض. مراجعات أمن المواقع والبريد للشركات الصغيرة.",
        specialties="Web security, Email security", languages="Arabic, English", years_experience=8,
        availability="Sunday to Thursday", status=ConsultantProfile.Status.VERIFIED,
    ))
    return user
