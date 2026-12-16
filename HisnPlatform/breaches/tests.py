from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.jobs import enqueue, run_job
from core.models import Job
from core.testing import add_member, make_domain, make_workspace, use_workspace
from notifications.models import Notification
from organizations.models import AuditEvent, Role

from .jobs import JOB_KIND, schedule_breach_checks
from .models import Breach, BreachExposure
from .providers import BreachRecord, MockBreachProvider, get_provider


class BreachProviderTests(SimpleTestCase):
    def test_mock_has_deterministic_samples_for_example_domains(self):
        provider = MockBreachProvider()
        records = provider.search_domain("acme.example")
        self.assertTrue(records)
        self.assertEqual(records, provider.search_domain("ACME.EXAMPLE"))
        self.assertTrue(all(record.email.endswith("@acme.example") for record in records))
        self.assertEqual(provider.search_domain("example.com"), [])

    @override_settings(BREACH_PROVIDER="unknown")
    def test_unknown_provider_raises_on_use(self):
        with self.assertRaises(ImproperlyConfigured):
            get_provider()


@override_settings(
    BREACH_PROVIDER="mock", HISN_FLAGS_ON=["brandwatch"], HISN_FLAGS_OFF=[],
    JOBS_RUN_INLINE=False, LANGUAGE_CODE="en",
)
class BreachTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.workspace, cls.owner = make_workspace()
        cls.domain = make_domain(cls.workspace)

    def setUp(self):
        use_workspace(self.client, self.owner, self.workspace)
        self.url = reverse("breaches:index")

    def run_check(self):
        job = run_job(enqueue(JOB_KIND, self.workspace).pk)
        self.assertEqual(job.status, Job.Status.DONE)

    def test_em9_alerts_once_per_new_breach_and_discards_secrets(self):
        make_domain(self.workspace, "shop.example")
        breach_date = date(2025, 2, 1)
        added_date = date(2025, 2, 5)
        password = "raw-secret-sentinel"
        password_hash = "hash-value-sentinel"

        def search_domain(domain):
            first = BreachRecord(
                "Directory leak", breach_date, added_date, f"ops@{domain}",
                ["Email addresses", "pAsSwOrDs", "Salted HASHes"],
            )
            # Exercise the storage boundary with extra fields from an upstream response.
            records = [SimpleNamespace(**vars(first), password=password, password_hash=password_hash)]
            if domain == self.domain.name:
                records.append(BreachRecord(
                    "Support leak", breach_date, added_date, f"support@{domain}", ["Names"],
                ))
            return records

        with patch.object(MockBreachProvider, "search_domain", side_effect=search_domain):
            self.run_check()
            self.run_check()

        self.assertEqual(Breach.objects.count(), 2)
        self.assertEqual(BreachExposure.objects.count(), 3)
        breach = Breach.objects.get(name="Directory leak", organization=self.workspace)
        self.assertEqual(breach.breach_date, breach_date)
        self.assertEqual(list(breach.exposures.values_list("data_classes", flat=True)), [["Email addresses"]] * 2)
        self.assertEqual(Notification.objects.count(), 2)
        for breach in Breach.objects.all():
            alert = Notification.objects.get(dedupe_key=f"breach:{self.workspace.pk}:{breach.name}")
            self.assertEqual(alert.recipient, self.owner)
            self.assertEqual(alert.kind, "breach")
            self.assertEqual(alert.severity, "high")
            self.assertEqual(alert.params, {"reference": breach.name})
            self.assertEqual(alert.url, self.url)

        stored = repr([list(model.objects.values()) for model in (Breach, BreachExposure, Notification)])
        response = self.client.get(self.url)
        self.assertContains(response, "ops@acme.example")
        for secret in (password, password_hash, "pAsSwOrDs", "Salted HASHes"):
            self.assertNotIn(secret, stored)
            self.assertNotContains(response, secret)

    def test_ignores_unverified_and_other_workspace_domains(self):
        pending = make_domain(self.workspace, "pending.example", verified=False)
        other, _ = make_workspace("Other")
        foreign = make_domain(other, "other.example")
        breach_date = date(2025, 1, 10)
        records = [
            BreachRecord("Out of scope", breach_date, breach_date, f"staff@{domain}", [])
            for domain in (pending.name, foreign.name, f"sub.{self.domain.name}")
        ]
        records.append(BreachRecord("In scope", breach_date, breach_date, "ops@ACME.EXAMPLE", []))
        with patch.object(MockBreachProvider, "search_domain", return_value=records) as search:
            self.run_check()
        search.assert_called_once_with(self.domain.name)
        self.assertEqual(Breach.objects.get().name, "In scope")
        self.assertEqual(BreachExposure.objects.get().email, "ops@acme.example")

    def test_other_workspace_cannot_see_or_handle_breach(self):
        self.run_check()
        breach = Breach.objects.get()
        other, other_owner = make_workspace("Other")
        use_workspace(self.client, other_owner, other)
        self.assertNotContains(self.client.get(self.url), breach.name)
        self.assertEqual(self.client.post(reverse("breaches:mark_handled", args=[breach.pk])).status_code, 404)
        breach.refresh_from_db()
        self.assertIsNone(breach.handled_at)
        self.assertFalse(AuditEvent.objects.filter(action="breach_handled").exists())

    def test_role_visibility_and_audited_handling(self):
        self.run_check()
        breach = Breach.objects.get()
        handle_url = reverse("breaches:mark_handled", args=[breach.pk])
        for role in (Role.VIEWER, Role.ANALYST, Role.OWNER):
            with self.subTest(role=role):
                user = self.owner if role == Role.OWNER else add_member(self.workspace, f"breach-{role}", role)
                use_workspace(self.client, user, self.workspace)
                response = self.client.get(self.url)
                self.assertContains(response, "2 exposed addresses")
                if role == Role.VIEWER:
                    self.assertNotContains(response, "admin@acme.example")
                    self.assertNotContains(response, "Mark as handled")
                    self.assertEqual(self.client.post(handle_url).status_code, 403)
                else:
                    self.assertContains(response, "admin@acme.example")
                    self.assertContains(response, "Mark as handled")
                    self.assertEqual(self.client.get(handle_url).status_code, 405)
                    self.assertRedirects(self.client.post(handle_url), self.url)
                    self.assertRedirects(self.client.post(handle_url), self.url)
                    self.assertContains(self.client.get(self.url), "Handled")
                    breach.refresh_from_db()
                    self.assertIsNotNone(breach.handled_at)
                    event = AuditEvent.objects.get(action="breach_handled", actor=user)
                    self.assertEqual(event.organization, self.workspace)
                    self.assertEqual(event.target, str(breach.pk))
                    Breach.objects.filter(pk=breach.pk).update(handled_at=None)

    @override_settings(HISN_FLAGS_OFF=["brandwatch"])
    def test_flag_off_disables_pages_jobs_and_scheduling(self):
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.post(reverse("breaches:mark_handled", args=[1])).status_code, 404)
        self.assertEqual(schedule_breach_checks(), 0)
        with patch.object(MockBreachProvider, "search_domain") as search:
            self.run_check()
        search.assert_not_called()
        self.assertFalse(Breach.objects.exists())

    def test_schedules_one_job_per_eligible_workspace_per_day(self):
        make_domain(self.workspace, "shop.example")
        other, _ = make_workspace("Other")
        make_domain(other, "pending.example", verified=False)
        now = timezone.now()
        self.assertEqual(schedule_breach_checks(now), 1)
        job = Job.objects.get(kind=JOB_KIND)
        self.assertEqual(job.organization, self.workspace)
        run_job(job.pk)
        self.assertEqual(schedule_breach_checks(now), 0)
        self.assertEqual(schedule_breach_checks(now + timedelta(days=1)), 1)
        self.assertEqual(Job.objects.filter(kind=JOB_KIND).count(), 2)
