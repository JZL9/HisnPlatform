"""The demo as one believable story, from sign-up to today.

DNC Group is a general construction and maintenance group founded in 1985, headquartered in Unayzah with
branches in Riyadh, Jeddah, Dammam and Madinah, running building, maintenance and heavy-equipment work on
sites across the Kingdom. Eleven weeks ago its IT director signed up after a supplier was hit by invoice
fraud. Since then the team has fixed most of what HISN found, stopped a fake steel invoice, hired a
consultant for the supplier portal, ran a phishing practice at head office and rolled out the browser
extension. A second, smaller workspace (a dental clinic the director is a partner in) shows a business
that has just started.

The company profile follows the public dnc.sa site; every person, domain and security finding here is
invented, and every domain ends in .example so it can never point at a real system. Each step runs through the normal services at its own date, so history, events and
charts read as they would for a real customer. No network calls; nothing is sent or charged.
"""
import secrets
import uuid
from contextlib import contextmanager
from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone

COMPANY = "DNC Group"
CLINIC = "Al-Rawdah Dental Clinic"
MAIN = "dncgroup.example"
PORTAL = "dnc-suppliers.example"
CLINIC_DOMAIN = "rawdahdental.example"

PEOPLE = {
    "demo-owner": ("a.alghamdi", "Abdulrahman", "Al-Ghamdi"),  # IT director, owner
    "demo-analyst": ("l.alzahrani", "Lama", "Al-Zahrani"),  # IT infrastructure
    "demo-viewer": ("t.alshammari", "Turki", "Al-Shammari"),  # Finance manager
}

STAFF = [  # name, department, opened, clicked, reported (hours after delivery; None = did not)
    ("Sara Al-Qahtani", "Finance", 2, None, 3),
    ("Omar Al-Harbi", "Projects", 1, 1, None),
    ("Noura Al-Dosari", "Procurement", 4, None, 4),
    ("Khalid Al-Otaibi", "Site engineering", 6, 6, None),
    ("Reem Al-Shehri", "HR", 3, None, 3),
    ("Faisal Al-Mutairi", "Tenders", None, None, None),
    ("Hind Al-Subaie", "Reception", 1, None, 2),
    ("Majed Al-Rashidi", "Fleet and logistics", 5, 5, 9),
    ("Abeer Al-Juhani", "Marketing", 2, None, None),
    ("Saad Al-Malki", "HSE", None, None, None),
    ("Mona Al-Asmari", "Procurement", 2, None, 2),
    ("Nasser Al-Qahtani", "Maintenance and operation", 7, None, None),
    ("Lama Al-Zahrani", "IT infrastructure", 1, None, 1),
    ("Turki Al-Shammari", "Finance", 3, None, 3),
]

DEVICES = [
    "Abdulrahman - ThinkPad", "Lama - ThinkPad", "Turki - Finance PC", "Sara - Finance PC",
    "Noura - Procurement laptop", "Omar - Projects laptop", "Faisal - Tenders laptop", "Hind - Reception PC",
    "Mona - Procurement PC", "Fleet office PC (Dammam)", "Abeer - MacBook",
]

FRAUD_INVOICE = """From: "Gulf Steel Supply - Accounts" <accounts@gulfstee1.example>
Reply-To: gulfsteel.payments@freemail.example
Subject: URGENT: updated bank details for invoice GS-2264 (rebar, Unayzah site)

Dear DNC Group procurement team,
Our bank account has changed because of an audit. Kindly transfer the outstanding 485,000 SAR today to our new
IBAN SA03 8000 0000 6080 1016 7519. Please keep this confidential until the audit is complete and do not call the office.
"""


def _local(days_ago, hour=10, minute=0):
    now = timezone.localtime()
    return (now - timedelta(days=days_ago)).replace(hour=hour, minute=minute, second=0, microsecond=0)


@contextmanager
def at(when):
    """Run the block as if it were `when`. Rows whose default captured timezone.now are moved afterwards."""
    from findings.models import FindingEvent

    marker = FindingEvent.objects.order_by("-pk").values_list("pk", flat=True).first() or 0
    with patch("django.utils.timezone.now", return_value=when):
        yield when
    FindingEvent.objects.filter(pk__gt=marker).update(created_at=when)


def _users():
    from django.conf import settings
    from django.contrib.auth import get_user_model

    users = {}
    for username, (mailbox, first, last) in PEOPLE.items():
        user, _ = get_user_model().objects.update_or_create(username=username, defaults={
            "email": f"{mailbox}@{MAIN}", "first_name": first, "last_name": last, "is_active": True,
            "email_verified_at": timezone.now()})
        if settings.DEMO_PASSWORD:
            user.set_password(settings.DEMO_PASSWORD)
        else:
            user.set_unusable_password()
        user.save()
        users[username] = user
    return users


def _check(organization, domain, state, owner, when, trigger="scheduled"):
    from domains.models import CheckRun
    from domains.runner import execute_run

    domain.fixture_state = state
    domain.save(update_fields=["fixture_state"])
    with at(when):
        run = CheckRun.objects.create(organization=organization, domain=domain, trigger=trigger,
                                      requested_by=owner, source=CheckRun.Source.FIXTURE)
        execute_run(run.pk)
    return run


def _finding(organization, domain, control):
    from findings.models import Finding

    return Finding.objects.get(organization=organization, domain=domain, control=control)


def build(consultant):
    from awareness.models import Campaign, Target
    from brandwatch.models import Lookalike
    from breaches.jobs import record_exposure
    from breaches.providers import MockBreachProvider
    from domains.models import CheckRun, Domain
    from extension.models import ExtensionDevice, hash_secret
    from extension.services import ensure_key
    from findings import services as findings
    from findings.models import Finding
    from integrations.models import ProviderConnection
    from integrations.services import sync
    from mailguard import services as mail
    from mailguard.models import MailConnection, Mode
    from organizations.models import Membership, Organization, Role
    from reports.views import create_report
    from reviews.analyzer import analyze
    from reviews.models import ReviewCase, ReviewEvent
    from tickets.models import Payout, Rating, Ticket, TicketMessage, TicketPayment

    users = _users()
    owner, lama, turki = users["demo-owner"], users["demo-analyst"], users["demo-viewer"]
    now = timezone.now()

    # A. Week 1: Abdulrahman signs up, invites Lama and Turki, and adds the website and the supplier portal.
    with at(_local(77, 9, 40)) as when:
        dnc = Organization.objects.create(name=COMPANY, is_demo=True, plan_code="business", created_by=owner)
        Membership.objects.create(organization=dnc, user=owner, role=Role.OWNER)
    with at(_local(77, 11, 5)):
        Membership.objects.create(organization=dnc, user=lama, role=Role.ANALYST)
        Membership.objects.create(organization=dnc, user=turki, role=Role.VIEWER)
    main, portal = [Domain.objects.create(organization=dnc, owner=owner, name=name) for name in (MAIN, PORTAL)]
    for domain in (main, portal):
        domain.mark_verified()
        domain.save()
    Domain.objects.filter(pk__in=[main.pk, portal.pk]).update(created_at=when, verified_at=when + timedelta(minutes=25))
    _check(dnc, main, "dnc_start", owner, _local(77, 10, 10), trigger="manual")
    _check(dnc, portal, "portal_start", owner, _local(77, 10, 12), trigger="manual")

    # B. Microsoft 365 and Cloudflare are connected (read-only) the next day.
    connections = {}
    for provider, label in (("cloudflare", MAIN), ("microsoft365", "DNC Group (Microsoft 365)")):
        with at(_local(76, 13, 20)):
            connection = ProviderConnection.objects.create(
                organization=dnc, provider=provider, mode=ProviderConnection.Mode.FIXTURE,
                status=ProviderConnection.Status.CONNECTED, domain=main, external_name=label,
                fixture_state="initial", created_by=owner)
            sync(connection)
        connections[provider] = connection

    # C. Abdulrahman hands the urgent work to Lama.
    with at(_local(75, 8, 30)):
        findings.assign(_finding(dnc, main, "web.tls_expiry"), lama, _local(72).date(), owner)
        findings.assign(_finding(dnc, main, "email.dmarc"), lama, _local(56).date(), owner)
        findings.assign(_finding(dnc, main, "web.redirect"), lama, _local(68).date(), owner)
        findings.assign(_finding(dnc, main, "web.tech_banner"), lama, _local(40).date(), owner)
    with at(_local(74, 16, 45)):
        findings.mark_fixed(_finding(dnc, main, "web.tls_expiry"), lama,
                            "Turned on automatic renewal in the hosting panel and renewed today.")
    with at(_local(73, 12, 0)):
        findings.comment(_finding(dnc, main, "email.dmarc"), lama,
                         "Published p=none first to collect reports for two weeks before quarantining.")
        findings.mark_fixed(_finding(dnc, main, "web.redirect"), lama, "Added a 301 redirect in .htaccess.")

    # D. Week 3: a fake steel invoice arrives. Turki checks it against the number on file: fraud.
    analysis = analyze(text=FRAUD_INVOICE, vendor_domain="gulfsteel.example", expected_account_suffix="2291")
    with at(_local(66, 11, 20)):
        case = ReviewCase.objects.create(
            organization=dnc, kind=ReviewCase.Kind.INVOICE, verdict=analysis.verdict, score=analysis.score,
            signals=analysis.signals, unknowns=analysis.unknowns, payment_related=analysis.payment_related,
            vendor_domain="gulfsteel.example", input_size_bytes=analysis.size_bytes, created_by=turki,
            assignee=turki, status=ReviewCase.Status.CLOSED, verification_method=ReviewCase.Method.KNOWN_PHONE,
            outcome=ReviewCase.Outcome.CONFIRMED_FRAUD, closed_at=_local(66, 12, 5))
        case.reference = f"MR-{case.pk:05d}"
        case.save(update_fields=["reference"])
        ReviewEvent.objects.create(case=case, actor=turki, kind="created", note=analysis.verdict)
    with at(_local(66, 12, 5)):
        ReviewEvent.objects.create(case=case, actor=turki, kind="closed", note=(
            "Called Gulf Steel Supply on the number in our vendor file. They never changed their bank. "
            "No payment made; their IT team was told."))

    # E. Week 4: the scheduled check confirms SPF, the redirect and the renewed certificate.
    with at(_local(62, 9, 0)):
        findings.comment(_finding(dnc, main, "email.spf"), lama, "Changed ?all to ~all.")
        findings.mark_fixed(_finding(dnc, main, "email.spf"), lama)
    _check(dnc, main, "dnc_mid", owner, _local(56, 6, 0))

    # F. Lama turns on Always Use HTTPS in Cloudflare; MFA for everyone is planned with a deadline.
    with at(_local(52, 14, 10)):
        connections["cloudflare"].fixture_state = "corrected"
        connections["cloudflare"].save(update_fields=["fixture_state"])
        sync(connections["cloudflare"])
    mfa = Finding.objects.filter(organization=dnc, connection=connections["microsoft365"],
                                 title_override__icontains="multifactor").first()
    if mfa:
        with at(_local(50, 10, 0)):
            findings.assign(mfa, lama, (now + timedelta(days=4)).date(), owner)
            findings.comment(mfa, lama, "Rolling out the Authenticator app department by department. Finance, "
                                        "procurement and management are done; site offices next week.")

    # G. Week 6: brand watch spots a copy of the company name with a mail server, and an old breach.
    with at(_local(41, 7, 15)):
        Lookalike.objects.create(organization=dnc, source=main, name="dncgr0up.example", has_address=True,
                                 has_mx=True, mx_seen_at=_local(41, 7, 15), last_checked=_local(41, 7, 15))
        Lookalike.objects.create(organization=dnc, source=portal, name="dnc-suppliers-login.example",
                                 has_address=True, has_mx=False, last_checked=_local(41, 7, 15))
        for domain in (main, portal):
            for record in MockBreachProvider().search_domain(domain.name):
                record_exposure(dnc, domain.name, record)

    # H. Week 7: Abdulrahman hires Yousef, a verified consultant, to harden the supplier portal.
    portal_cookies = _finding(dnc, portal, "web.cookies")
    with at(_local(36, 10, 0)):
        ticket = Ticket.objects.create(
            organization=dnc, consultant=consultant.consultantprofile, opened_by=owner, finding=portal_cookies,
            title="Harden the supplier portal before the new tender round", status=Ticket.Status.CLOSED,
            quote_halalas=650000, waiting_for_consultant=False)
    conversation = [
        (36, 10, 0, owner, False, "Our supplier portal runs on PHP behind nginx. Vendors upload bids and bank "
                                  "letters there. HISN flags the session cookie, the version banners and some "
                                  "insecure images. Can you fix these before the new tender round opens?"),
        (36, 15, 30, consultant, True, "Yes. I can fix the cookie flags, hide the banners, upgrade PHP to 8.3 and add "
                                       "the missing headers. Three days, 6,500 SAR."),
        (35, 9, 10, owner, False, "Approved and paid. Lama will give you access to the hosting panel."),
        (33, 18, 40, consultant, True, "Done: PHP 8.3, banners hidden, cookies set to Secure, HttpOnly and SameSite, "
                                       "images moved to HTTPS, headers added. A recheck in HISN should confirm it."),
        (32, 11, 0, owner, False, "The recheck is green for all of it. Thank you, Yousef."),
    ]
    for days, hour, minute, author, by_consultant, body in conversation:
        with at(_local(days, hour, minute)):
            TicketMessage.objects.create(ticket=ticket, author=author, by_consultant=by_consultant, body=body)
    TicketPayment.objects.create(ticket=ticket, checkout_id=uuid.uuid4(), checkout_url="https://checkout.example/demo",
                                 provider_payment_id=uuid.uuid4(), paid_at=_local(35, 9, 5))
    with at(_local(32, 11, 5)):
        Payout.objects.create(ticket=ticket, gross_halalas=650000, commission_halalas=130000, net_halalas=520000,
                              status=Payout.Status.PAID, paid_at=_local(31, 10, 0), bank_reference="DEMO-TRF-0192")
        rating = Rating.objects.create(
            ticket=ticket, author=owner, stars=5, expertise=5, communication=5, timeliness=5,
            comment="Clear quote, finished a day early and explained every change in plain words.")
        rating.make_public()
    Ticket.objects.filter(pk=ticket.pk).update(updated_at=_local(32, 11, 5), waiting_since=_local(32, 11, 5))
    _check(dnc, portal, "portal_now", lama, _local(32, 10, 45), trigger="manual")

    # I. Week 8: a phishing practice for a head-office pilot group. Nothing is sent in the demo.
    sent = _local(24, 9, 30)
    with at(_local(26, 15, 0)):
        campaign = Campaign.objects.create(
            organization=dnc, name="Delivery on hold: confirm your address", template_code=Campaign.Template.PARCEL,
            language=Campaign.Language.ARABIC, difficulty=Campaign.Difficulty.MEDIUM, scheduled_at=sent,
            status=Campaign.Status.DONE, created_by=owner, acknowledged=True, acknowledged_at=_local(26, 15, 0))
    for name, department, opened, clicked, reported in STAFF:
        first, last = name.lower().split(" ", 1)
        email = f"{first[0]}.{last.replace('al-', 'al')}@{MAIN}"
        after = lambda hours: sent + timedelta(hours=hours) if hours is not None else None  # noqa: E731
        Target.objects.create(campaign=campaign, email=email, name=name, department=department, delivered_at=sent,
                              opened_at=after(opened), clicked_at=after(clicked), reported_at=after(reported))

    # J. Week 9: DMARC moves to quarantine; the old PHP banner and TLS 1.0 are gone.
    with at(_local(18, 10, 30)):
        findings.mark_fixed(_finding(dnc, main, "email.dmarc"), lama, "Two weeks of clean reports. Now p=quarantine.")
        findings.mark_fixed(_finding(dnc, main, "web.tech_banner"), lama,
                            "Hosting moved to PHP 8.3; banners hidden in the Apache config.")
    _check(dnc, main, "dnc_now", owner, _local(14, 6, 0))

    # K. Week 10: the browser extension on the head-office computers.
    with at(_local(12, 9, 0)):
        ensure_key(dnc, owner)
    for index, label in enumerate(DEVICES):
        with at(_local(12 - index // 4, 9 + index % 4, 10 + index)):
            ExtensionDevice.objects.create(
                organization=dnc, device_id=secrets.token_hex(16), label=label,
                token_hash=hash_secret(secrets.token_urlsafe(32)), expires_at=now + timedelta(days=30),
                last_seen_at=now - timedelta(minutes=7 + index * 41), checks_today=12 + index * 3,
                checks_day=timezone.localdate())

    # L. Last week: what is still open, decided with care.
    with at(_local(6, 11, 0)):
        findings.assign(_finding(dnc, main, "web.hsts"), lama, (now + timedelta(days=5)).date(), owner)
        findings.assign(_finding(dnc, main, "dns.caa"), lama, (now + timedelta(days=12)).date(), owner)
        findings.accept_risk(_finding(dnc, main, "web.security_txt"), owner,
                             "We will publish security.txt with the new website in February.", now + timedelta(days=60))

    # M. Today: the scheduled check, a fresh report and the mailbox scan.
    _check(dnc, main, "dnc_now", owner, now - timedelta(hours=3))
    _check(dnc, portal, "portal_now", owner, now - timedelta(hours=3))
    _weekly_history(dnc, owner)
    create_report(dnc, owner, language="ar")
    with at(now - timedelta(hours=2)):
        connection = mail.start_connection(dnc, owner, MailConnection.Provider.FIXTURE)
        mail.finish_consent(connection, owner, {})
        mail.change_mode(connection, owner, Mode.QUARANTINE, True)
        mail.poll(connection)

    # The clinic: a partner business that signed up two days ago and has one urgent problem.
    with at(_local(2, 20, 15)):
        clinic = Organization.objects.create(name=CLINIC, is_demo=True, plan_code="essential", created_by=owner)
        Membership.objects.create(organization=clinic, user=owner, role=Role.OWNER)
    clinic_domain = Domain.objects.create(organization=clinic, owner=owner, name=CLINIC_DOMAIN)
    clinic_domain.mark_verified()
    clinic_domain.save()
    _check(clinic, clinic_domain, "clinic", owner, _local(2, 20, 40), trigger="manual")
    _open_tickets(consultant, owner, dnc, clinic, now)
    return dnc, clinic


def _open_tickets(consultant, owner, dnc, clinic, now):
    """Live consultation work, so the consultant overview, ticket tabs and conversations are not empty.

    Each ticket sits at a different step: a new request, a quote waiting for payment, paid work where
    the client wrote last, and finished work waiting for the client to confirm.
    """
    from tickets.models import Ticket, TicketMessage, TicketPayment

    profile = consultant.consultantprofile
    hours = lambda n: now - timedelta(hours=n)  # noqa: E731
    stories = [
        (clinic, "Our booking site shows a certificate warning", Ticket.Status.REQUESTED, None, True, [
            (5, owner, False, "Patients see a certificate warning when they open rawdahdental.example to book. "
                              "HISN says the certificate expires soon and TLS 1.0 is still on. Can you help this week?"),
        ]),
        (dnc, "Review the phishing practice results with our team", Ticket.Status.QUOTED, 90000, False, [
            (30, owner, False, "Three of our staff clicked the practice email. Could you run a short session with them?"),
            (26, consultant, True, "Happy to. A one-hour session online with examples from your own results: 900 SAR."),
        ]),
        (dnc, "Turn on DMARC enforcement for dncgroup.example", Ticket.Status.IN_PROGRESS, 120000, True, [
            (52, owner, False, "We are at p=none and HISN keeps flagging it. We want to move to reject without "
                               "breaking our invoices from the accounting system."),
            (50, consultant, True, "Paid, thank you. First I will read two weeks of DMARC reports to find every sender."),
            (20, consultant, True, "Found it: the accounting system sends from its own server without DKIM. "
                                   "Please ask them to enable DKIM signing for your domain and send me the record."),
            (3, owner, False, "Lama got the DKIM record from them. It is selector acc1. What is the next step?"),
        ]),
        (clinic, "Hide the server version on the clinic website", Ticket.Status.RESOLVED, 45000, False, [
            (40, owner, False, "The scan says our web server shows its version. Can you hide it?"),
            (38, consultant, True, "Yes, 450 SAR, it takes an hour."),
            (12, consultant, True, "Done: server tokens are off and the X-Powered-By header is removed. "
                                   "Run a recheck in HISN and confirm here if it shows green."),
        ]),
    ]
    for organization, title, status, quote, waiting_for_consultant, conversation in stories:
        first = hours(conversation[0][0])
        last = hours(conversation[-1][0])
        with at(first):
            ticket = Ticket.objects.create(
                organization=organization, consultant=profile, opened_by=owner, title=title, status=status,
                quote_halalas=quote, waiting_for_consultant=waiting_for_consultant, updated_at=last, waiting_since=last)
        for age, author, by_consultant, body in conversation:
            with at(hours(age)):
                TicketMessage.objects.create(ticket=ticket, author=author, by_consultant=by_consultant, body=body)
        if status in (Ticket.Status.IN_PROGRESS, Ticket.Status.RESOLVED):
            TicketPayment.objects.create(ticket=ticket, checkout_id=uuid.uuid4(),
                                         checkout_url="https://checkout.example/demo",
                                         provider_payment_id=uuid.uuid4(), paid_at=hours(conversation[1][0]))


def _weekly_history(organization, owner):
    """One scheduled check a week between the real steps, so the 12-week chart reads like real use."""
    from domains.models import CheckRun

    for domain in organization.domains.all():
        runs = list(domain.runs.filter(score__isnull=False).order_by("created_at"))
        if len(runs) < 2:
            continue
        first, last = runs[0], runs[-1]
        moment = first.created_at + timedelta(weeks=1)
        while moment < last.created_at - timedelta(days=3):
            if not any(abs((run.created_at - moment).days) < 4 for run in runs):
                before = max((r for r in runs if r.created_at <= moment), key=lambda r: r.created_at)
                after = min((r for r in runs if r.created_at > moment), key=lambda r: r.created_at)
                share = (moment - before.created_at) / (after.created_at - before.created_at)
                run = CheckRun.objects.create(
                    organization=organization, domain=domain, trigger="scheduled", requested_by=owner,
                    source=CheckRun.Source.FIXTURE, status=CheckRun.Status.COMPLETE,
                    score=round(before.score + (after.score - before.score) * share),
                    coverage=last.coverage, score_version=last.score_version)
                CheckRun.objects.filter(pk=run.pk).update(created_at=moment, finished_at=moment)
            moment += timedelta(weeks=1)
