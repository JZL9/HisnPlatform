from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.demo_extras import seed_consultant, seed_extras
from domains.models import CheckRun, Domain
from domains.runner import execute_run
from integrations.models import ProviderConnection
from integrations.services import sync
from organizations.models import Membership, Organization, Role
from reports.views import create_report
from reviews.analyzer import analyze
from reviews.models import ReviewCase, ReviewEvent

DEMO_ORGS = ["Najd Trading (demo)", "Al-Waha Clinic (demo)"]
USERS = [
    ("demo-owner", "owner@demo.example", "Demo Owner"),
    ("demo-analyst", "analyst@demo.example", "Demo Analyst"),
    ("demo-viewer", "viewer@demo.example", "Demo Viewer"),
]
SAMPLE_INVOICE = """From: "Accounts - Gulf Supplies" <billing@gulf-supp1ies.example>
Reply-To: payments.gulfsupplies@gmail.com
Subject: URGENT: updated bank details for invoice INV-2026-118

Dear customer,
Please note our bank account has changed. Kindly transfer the outstanding amount today to our new IBAN SA44 2000 0001 2345 6789 1234.
Please keep this confidential until our audit is complete and do not call the office.
"""


class Command(BaseCommand):
    help = "Create or reset the demo workspaces with labeled sample data. Refused in production."

    def handle(self, *args, **options):
        if settings.HISN_ENV == "production" or not settings.DEMO_MODE_ENABLED:
            raise CommandError("Demo data is only allowed when HISN_DEMO_MODE is on outside production.")
        with transaction.atomic():
            Organization.objects.filter(is_demo=True, name__in=DEMO_ORGS).delete()
            users = {}
            for username, email, full_name in USERS:
                first, last = full_name.split(" ", 1)
                user, _ = get_user_model().objects.update_or_create(
                    username=username,
                    defaults={"email": email, "first_name": first, "last_name": last, "is_active": True,
                              "email_verified_at": timezone.now()},
                )
                if settings.DEMO_PASSWORD:
                    user.set_password(settings.DEMO_PASSWORD)
                else:
                    user.set_unusable_password()
                user.save()
                users[username] = user

            najd = Organization.objects.create(name=DEMO_ORGS[0], is_demo=True, plan_code="business",
                                               created_by=users["demo-owner"])
            Membership.objects.create(organization=najd, user=users["demo-owner"], role=Role.OWNER)
            Membership.objects.create(organization=najd, user=users["demo-analyst"], role=Role.ANALYST)
            Membership.objects.create(organization=najd, user=users["demo-viewer"], role=Role.VIEWER)
            clinic = Organization.objects.create(name=DEMO_ORGS[1], is_demo=True, plan_code="essential",
                                                 created_by=users["demo-owner"])
            Membership.objects.create(organization=clinic, user=users["demo-owner"], role=Role.OWNER)

            for organization, names in ((najd, ["najd-trading.example", "najd-store.example"]),
                                        (clinic, ["alwaha-clinic.example"])):
                for name in names:
                    domain = Domain.objects.create(organization=organization, owner=users["demo-owner"],
                                                   name=name, fixture_state="initial")
                    domain.mark_verified()
                    domain.save()
                    run = CheckRun.objects.create(organization=organization, domain=domain, trigger="seed",
                                                  requested_by=users["demo-owner"], source=CheckRun.Source.FIXTURE)
                    execute_run(run.pk)

            primary = najd.domains.get(name="najd-trading.example")
            for provider, label in (("cloudflare", "najd-trading.example"), ("microsoft365", "Najd Trading tenant")):
                connection = ProviderConnection.objects.create(
                    organization=najd, provider=provider, mode=ProviderConnection.Mode.FIXTURE,
                    status=ProviderConnection.Status.CONNECTED, domain=primary, external_name=label,
                    fixture_state="initial", created_by=users["demo-owner"],
                )
                sync(connection)

            analysis = analyze(text=SAMPLE_INVOICE, vendor_domain="gulfsupplies.example", expected_account_suffix="5521")
            case = ReviewCase.objects.create(
                organization=najd, kind=ReviewCase.Kind.INVOICE, verdict=analysis.verdict, score=analysis.score,
                signals=analysis.signals, unknowns=analysis.unknowns, payment_related=analysis.payment_related,
                vendor_domain="gulfsupplies.example", input_size_bytes=analysis.size_bytes,
                created_by=users["demo-analyst"], assignee=users["demo-analyst"], status=ReviewCase.Status.ASSIGNED,
            )
            case.reference = f"MR-{case.pk:05d}"
            case.save(update_fields=["reference"])
            ReviewEvent.objects.create(case=case, actor=users["demo-analyst"], kind="created", note=analysis.verdict)

            create_report(najd, users["demo-owner"], language="ar")
            seed_extras(najd, users["demo-owner"])
            seed_consultant(settings.DEMO_PASSWORD)

        self.stdout.write(self.style.SUCCESS(
            "Demo ready: workspaces %s; users demo-owner, demo-analyst, demo-viewer, demo-consultant. Enter from /demo/." % ", ".join(DEMO_ORGS)
        ))
