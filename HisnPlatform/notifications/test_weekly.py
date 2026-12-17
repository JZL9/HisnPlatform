from datetime import timedelta

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation

from core.jobs import run_job
from core.models import Job
from core.scheduler import schedule_due
from core.testing import add_member, make_domain, make_workspace
from domains.models import CheckRun
from findings.models import Finding
from notifications import weekly
from notifications.services import preference_for
from organizations.models import Membership


def scored_run(domain, score, days_ago):
    run = CheckRun.objects.create(domain=domain, organization=domain.organization, status=CheckRun.Status.COMPLETE, score=score)
    CheckRun.objects.filter(pk=run.pk).update(created_at=timezone.now() - timedelta(days=days_ago))
    return run


@override_settings(LANGUAGE_CODE="en")
class WeeklySummaryTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Nakheel")
        self.domain = make_domain(self.organization, "daralnakheel.example")
        scored_run(self.domain, 76, days_ago=9)
        scored_run(self.domain, 83, days_ago=1)
        now = timezone.now()
        Finding.objects.create(organization=self.organization, domain=self.domain, title_override="DMARC is not enforced",
                               severity="high", control="dmarc", fingerprint="dmarc", asset="daralnakheel.example")
        Finding.objects.create(organization=self.organization, domain=self.domain, title_override="SPF fixed",
                               severity="medium", control="spf", fingerprint="spf", asset="daralnakheel.example",
                               status=Finding.Status.RESOLVED,
                               resolved_at=now - timedelta(days=2), first_seen_at=now - timedelta(days=30))

    def test_build_compares_with_last_week(self):
        summary = weekly.build(self.organization)
        self.assertEqual((summary["score"], summary["before"], summary["change"]), (83, 76, 7))
        self.assertEqual(summary["fixed"], 1)
        self.assertEqual(summary["open"], 1)
        self.assertEqual(summary["urgent"], 1)
        self.assertEqual(summary["next"][0]["title"], "DMARC is not enforced")

    def test_nothing_scored_means_no_email(self):
        organization, _owner = make_workspace("Empty")
        self.assertIsNone(weekly.build(organization))
        self.assertEqual(weekly.send(organization), 0)

    def test_owner_and_analyst_get_it_but_not_viewers(self):
        add_member(self.organization, "lama", "analyst")
        add_member(self.organization, "turki", "viewer")
        self.assertEqual(weekly.send(self.organization), 2)
        recipients = sorted(message.to[0] for message in mail.outbox)
        self.assertEqual(recipients, ["lama@example.com", f"{self.owner.username}@example.com"])
        message = mail.outbox[0]
        self.assertIn("score 83, up 7", message.subject)
        self.assertIn("DMARC is not enforced", message.body)
        self.assertIn("/app/notifications/settings/", message.body)

    def test_a_retry_does_not_send_the_same_week_twice(self):
        weekly.send(self.organization)
        weekly.send(self.organization)
        self.assertEqual(len(mail.outbox), 1)

    def test_people_can_turn_it_off(self):
        preference = preference_for(Membership.objects.get(user=self.owner))
        preference.weekly_summary = False
        preference.save()
        self.assertEqual(weekly.send(self.organization), 0)

    def test_demo_workspaces_never_send(self):
        self.organization.is_demo = True
        self.organization.save()
        self.assertEqual(weekly.send(self.organization), 0)
        self.assertEqual(len(mail.outbox), 0)

    def test_scheduled_on_sundays_only(self):
        sunday = timezone.now()
        while sunday.weekday() != 6:
            sunday += timedelta(days=1)
        self.assertEqual(schedule_due(sunday - timedelta(days=1)).get("weekly_summaries"), None)
        self.assertEqual(schedule_due(sunday)["weekly_summaries"], 1)
        job = Job.objects.get(kind="weekly_summary", organization=self.organization)
        run_job(job.pk)
        self.assertEqual(len(mail.outbox), 1)

    def test_preview_page_shows_the_email(self):
        self.client.force_login(self.owner)
        with translation.override("en"):
            response = self.client.get(reverse("notifications:weekly_preview"))
        self.assertContains(response, "data-weekly-preview")
        self.assertContains(response, "DMARC is not enforced")
        self.assertEqual(len(mail.outbox), 0)

    def test_a_failed_email_is_retried_without_repeating_the_others(self):
        from unittest import mock

        add_member(self.organization, "lama", "analyst")
        real = weekly.send_templated_email
        calls = {"n": 0}

        def flaky(to, *args, **kwargs):
            calls["n"] += 1
            if to.startswith("lama") and calls["n"] <= 2:
                raise ConnectionError("smtp down")
            return real(to, *args, **kwargs)

        with mock.patch.object(weekly, "send_templated_email", side_effect=flaky):
            with self.assertRaises(weekly.WeeklySummaryIncomplete):
                weekly.send(self.organization)
            self.assertEqual(len(mail.outbox), 1)
            weekly.send(self.organization)  # the job's retry
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["lama@example.com", f"{self.owner.username}@example.com"])

