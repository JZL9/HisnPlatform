from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.testing import add_member, make_domain, make_workspace, use_workspace
from domains.models import CheckRun, Observation
from findings import services
from findings.models import Finding, FindingEvent
from notifications.models import Notification


class TransitionTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Acme")
        self.analyst = add_member(self.organization, "analyst", "analyst")
        self.domain = make_domain(self.organization)
        self.fingerprint = f"domain:{self.domain.pk}:email.dmarc"

    def _observe(self, result, severity="high", reason=""):
        observation = Observation.objects.create(organization=self.organization, domain=self.domain,
                                                 control="email.dmarc", result=result, severity=severity, reason=reason)
        return services.apply_observation(self.organization, self.fingerprint, observation, self.domain.name,
                                          Finding.Source.CHECK, domain=self.domain)

    def test_fail_creates_one_finding_and_repeats_do_not_duplicate(self):
        self._observe("fail")
        self._observe("fail")
        self.assertEqual(Finding.objects.count(), 1)
        self.assertEqual(Finding.objects.get().events.filter(kind="created").count(), 1)

    def test_pass_and_unknown_without_finding_create_nothing(self):
        self.assertIsNone(self._observe("pass"))
        self.assertIsNone(self._observe("unknown"))
        self.assertFalse(Finding.objects.exists())

    def test_marked_fixed_closes_only_after_passing_recheck(self):
        finding = self._observe("fail")
        services.mark_fixed(finding, self.analyst)
        finding.refresh_from_db()
        self.assertEqual(finding.status, Finding.Status.AWAITING)
        self._observe("unknown", reason="dns_temporary")
        finding.refresh_from_db()
        self.assertEqual(finding.status, Finding.Status.AWAITING)
        self.assertTrue(finding.events.filter(kind="inconclusive").exists())
        self._observe("pass")
        finding.refresh_from_db()
        self.assertEqual(finding.status, Finding.Status.RESOLVED)
        self.assertIsNotNone(finding.resolved_at)

    def test_failed_recheck_returns_to_previous_work_state(self):
        finding = self._observe("fail")
        services.assign(finding, self.analyst, None, self.owner)
        services.mark_fixed(finding, self.analyst)
        self._observe("fail")
        finding.refresh_from_db()
        self.assertEqual(finding.status, Finding.Status.ASSIGNED)
        self.assertTrue(finding.events.filter(kind="recheck_failed").exists())

    def test_regression_reopens_resolved_finding_and_notifies(self):
        finding = self._observe("fail")
        self._observe("pass")
        self._observe("fail")
        finding.refresh_from_db()
        self.assertIn(finding.status, Finding.OPEN_STATES)
        self.assertEqual(finding.reopened_count, 1)
        self.assertTrue(Notification.objects.filter(kind="finding_reopened").exists())

    def test_accepted_risk_expires_and_reopens(self):
        finding = self._observe("fail")
        services.accept_risk(finding, self.owner, "Vendor migration in progress", timezone.now() + timedelta(days=1))
        finding.refresh_from_db()
        self.assertEqual(finding.status, Finding.Status.ACCEPTED)
        self._observe("fail")
        finding.refresh_from_db()
        self.assertEqual(finding.status, Finding.Status.ACCEPTED)
        services.expire_exceptions(timezone.now() + timedelta(days=2))
        finding.refresh_from_db()
        self.assertIn(finding.status, Finding.OPEN_STATES)

    def test_every_change_is_recorded(self):
        finding = self._observe("fail")
        services.assign(finding, self.analyst, None, self.owner)
        services.comment(finding, self.analyst, "Waiting for the mail provider")
        services.mark_fixed(finding, self.analyst)
        self._observe("pass")
        kinds = list(FindingEvent.objects.filter(finding=finding).order_by("created_at", "pk").values_list("kind", flat=True))
        self.assertEqual(kinds, ["created", "assigned", "comment", "marked_fixed", "verified"])


class FindingViewTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Acme")
        self.analyst = add_member(self.organization, "analyst", "analyst")
        self.viewer = add_member(self.organization, "viewer", "viewer")
        self.domain = make_domain(self.organization)
        self.finding = Finding.objects.create(organization=self.organization, domain=self.domain, control="email.dmarc",
                                              fingerprint="f", asset=self.domain.name, severity="high")

    def test_viewer_cannot_change_findings(self):
        use_workspace(self.client, self.viewer, self.organization)
        for name in ["mark_fixed", "recheck", "comment", "assign", "accept_risk"]:
            with self.subTest(action=name):
                self.assertEqual(self.client.post(reverse(f"findings:{name}", args=[self.finding.pk])).status_code, 403)

    def test_viewer_does_not_see_raw_evidence(self):
        observation = Observation.objects.create(organization=self.organization, domain=self.domain, control="email.dmarc",
                                                 result="fail", observed={"record": "v=DMARC1; p=none; rua=mailto:secret@acme.example"})
        self.finding.first_observation = self.finding.latest_observation = observation
        self.finding.save()
        use_workspace(self.client, self.viewer, self.organization)
        self.assertNotContains(self.client.get(reverse("findings:detail", args=[self.finding.pk])), "secret@acme.example")
        use_workspace(self.client, self.analyst, self.organization)
        self.assertContains(self.client.get(reverse("findings:detail", args=[self.finding.pk])), "secret@acme.example")

    def test_only_members_with_work_roles_can_be_assigned(self):
        use_workspace(self.client, self.owner, self.organization)
        self.client.post(reverse("findings:assign", args=[self.finding.pk]), {"assignee": self.viewer.pk})
        self.finding.refresh_from_db()
        self.assertIsNone(self.finding.assignee)
        self.client.post(reverse("findings:assign", args=[self.finding.pk]), {"assignee": self.analyst.pk})
        self.finding.refresh_from_db()
        self.assertEqual(self.finding.assignee, self.analyst)

    def test_analyst_cannot_accept_risk(self):
        use_workspace(self.client, self.analyst, self.organization)
        response = self.client.post(reverse("findings:accept_risk", args=[self.finding.pk]),
                                    {"reason": "x", "expires_on": (timezone.localdate() + timedelta(days=5)).isoformat()})
        self.assertEqual(response.status_code, 403)

    def test_recheck_of_unverified_domain_is_a_quick_scan(self):
        self.domain.reset_verification()
        self.domain.save()
        use_workspace(self.client, self.analyst, self.organization)
        self.client.post(reverse("findings:recheck", args=[self.finding.pk]))
        self.assertEqual(list(CheckRun.objects.values_list("trigger", flat=True)), ["quick"])

    def test_csv_export_neutralizes_formulas(self):
        Finding.objects.create(organization=self.organization, control="imported", fingerprint="i", asset="acme.example",
                               title_override='=HYPERLINK("http://evil.example")', source="imported")
        use_workspace(self.client, self.owner, self.organization)
        content = self.client.get(reverse("findings:export") + "?status=all").content.decode("utf-8-sig")
        self.assertIn("'=HYPERLINK", content)

    def test_filters_keep_query_string_in_pagination(self):
        for index in range(25):
            Finding.objects.create(organization=self.organization, control="email.spf", fingerprint=f"p{index}",
                                   asset="acme.example", severity="medium")
        use_workspace(self.client, self.owner, self.organization)
        response = self.client.get(reverse("findings:index") + "?severity=medium")
        self.assertContains(response, "severity=medium&amp;page=2")
