from django.test import TestCase
from django.urls import reverse

from core.testing import make_user, make_workspace, use_workspace
from domains.models import CheckRun, Domain
from findings.models import Finding
from organizations.models import Membership, Role


def _verified_domain(organization, name, score, coverage):
    from django.utils import timezone

    domain = Domain.objects.create(organization=organization, name=name, status=Domain.Status.VERIFIED,
                                   verified_at=timezone.now())
    CheckRun.objects.create(organization=organization, domain=domain, status=CheckRun.Status.COMPLETE, score=score, coverage=coverage)
    return domain


class OverviewTests(TestCase):
    """phase-0.5 §4.5: one score and the next three actions; everything else under Details."""

    def test_score_is_the_average_of_domain_scores(self):
        organization, owner = make_workspace("Acme", plan="business")
        _verified_domain(organization, "a.example", 80, 90)
        _verified_domain(organization, "b.example", 61, 70)
        use_workspace(self.client, owner, organization)
        score = self.client.get(reverse("core:overview")).context["score"]
        self.assertEqual(score, {"value": 70, "coverage": 70, "domains": 2})

    def test_no_score_without_a_checked_domain(self):
        organization, owner = make_workspace("Acme")
        use_workspace(self.client, owner, organization)
        response = self.client.get(reverse("core:overview"))
        self.assertIsNone(response.context["score"])
        # A new owner sees "add your domain" in the getting-started list, not twice.
        self.assertEqual(response.context["next_actions"], [])
        self.assertTrue(response.context["setup"]["steps"][2]["current"])

    def test_at_most_three_actions_most_severe_first(self):
        organization, owner = make_workspace("Acme")
        _verified_domain(organization, "a.example", 50, 100)
        for i, severity in enumerate(["low", "critical", "medium", "high"]):
            Finding.objects.create(organization=organization, control="email.dmarc", fingerprint=f"f{i}",
                                   asset="a.example", severity=severity)
        use_workspace(self.client, owner, organization)
        response = self.client.get(reverse("core:overview"))
        actions = response.context["next_actions"]
        self.assertEqual(len(actions), 3)
        self.assertEqual([a.get("severity", a["kind"]) for a in actions], ["critical", "high", "medium"])
        self.assertContains(response, "<details", count=1)

    def test_viewer_gets_no_owner_only_actions(self):
        organization, _owner = make_workspace("Acme")
        Domain.objects.create(organization=organization, name="pending.example")
        viewer = make_user("viewer")
        Membership.objects.create(organization=organization, user=viewer, role=Role.VIEWER)
        use_workspace(self.client, viewer, organization)
        kinds = [a["kind"] for a in self.client.get(reverse("core:overview")).context["next_actions"]]
        self.assertNotIn("verify", kinds)
        self.assertNotIn("domain", kinds)
