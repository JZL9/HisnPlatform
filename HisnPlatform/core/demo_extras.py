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
    seed_campaign(organization, owner, domains[0].name)
    seed_history(organization, owner)
    if mail.active_connection(organization) is None:
        connection = mail.start_connection(organization, owner, MailConnection.Provider.FIXTURE)
        mail.finish_consent(connection, owner, {})
        mail.change_mode(connection, owner, Mode.QUARANTINE, True)
        mail.poll(connection)


def seed_campaign(organization, owner, domain):
    """A finished practice phishing campaign with sample results. Nothing is ever sent."""
    from datetime import timedelta

    from awareness.models import Campaign, Target

    if Campaign.objects.filter(organization=organization).exists():
        return
    now = timezone.now()
    campaign = Campaign.objects.create(
        organization=organization, name="Invoice reminder test (sample)", template_code=Campaign.Template.choices[0][0],
        language=Campaign.Language.choices[0][0], difficulty=Campaign.Difficulty.choices[0][0],
        scheduled_at=now - timedelta(days=2), status=Campaign.Status.DONE, created_by=owner,
        acknowledged=True, acknowledged_at=now - timedelta(days=3))
    people = (("sara", "Sara Al-Qahtani", "Finance", 3, 1, None), ("omar", "Omar Al-Harbi", "Sales", 3, 2, None),
              ("noura", "Noura Al-Dosari", "Finance", 3, None, 2), ("khalid", "Khalid Al-Otaibi", "IT", 3, None, 3),
              ("reem", "Reem Al-Shehri", "HR", 2, None, None), ("faisal", "Faisal Al-Mutairi", "Sales", None, None, None))
    for local, name, department, opened, clicked, reported in people:
        hours = lambda value: now - timedelta(hours=value * 7) if value else None  # noqa: E731
        Target.objects.create(campaign=campaign, email=f"{local}@{domain}", name=name, department=department,
                              delivered_at=now - timedelta(days=2), opened_at=hours(opened),
                              clicked_at=hours(clicked), reported_at=hours(reported))


DEMO_CONSULTANT = "demo-consultant"


def seed_consultant(password=None):
    """A verified sample consultant so the marketplace can be tried from both sides."""
    from django.contrib.auth import get_user_model

    from accounts.models import AccountType
    from consultants.models import ConsultantProfile

    user, _created = get_user_model().objects.update_or_create(
        username=DEMO_CONSULTANT,
        defaults={"email": "yousef@anazi-security.example", "first_name": "Yousef", "last_name": "Al-Anazi",
                  "is_active": True, "email_verified_at": timezone.now(), "account_type": AccountType.CONSULTANT},
    )
    if password:
        user.set_password(password)
    else:
        user.set_unusable_password()
    user.save()
    ConsultantProfile.objects.update_or_create(user=user, defaults=dict(
        display_name="Yousef Al-Anazi", bio="Independent security consultant in Riyadh. Ten years hardening websites, "
        "email and Microsoft 365 for small businesses and clinics. Plain-language reports, fixed prices.",
        bio_ar="مستشار أمن مستقل في الرياض. عشر سنوات في تأمين المواقع والبريد وMicrosoft 365 للمنشآت الصغيرة "
        "والعيادات. تقارير بلغة واضحة وأسعار ثابتة.",
        specialties="Web security, Email security, Microsoft 365", languages="Arabic, English", years_experience=10,
        availability="Sunday to Thursday, 9am to 6pm", status=ConsultantProfile.Status.VERIFIED,
    ))
    return user


def seed_history(organization, owner):
    """Earlier sample checks, so the dashboard's 12-week score chart has a story to show."""
    from datetime import timedelta

    from django.utils import timezone

    from domains.models import CheckRun

    now = timezone.now()
    for domain in organization.domains.filter(status="verified"):
        latest = domain.runs.filter(score__isnull=False).order_by("-created_at").first()
        if latest is None:
            continue
        for weeks_ago, drop in ((10, 27), (8, 21), (6, 14), (4, 9), (2, 4)):
            run = CheckRun.objects.create(
                organization=organization, domain=domain, trigger="seed", requested_by=owner,
                source=CheckRun.Source.FIXTURE, status=CheckRun.Status.COMPLETE,
                score=max(5, latest.score - drop), coverage=latest.coverage, score_version=latest.score_version,
            )
            when = now - timedelta(weeks=weeks_ago)
            CheckRun.objects.filter(pk=run.pk).update(created_at=when, finished_at=when)
