from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import override

from core import charts
from core.testing import add_member, make_domain, make_workspace, use_workspace
from domains.models import CheckRun, Domain, Observation
from findings import guides
from findings.models import Finding


class RecordValueTests(TestCase):
    def test_spf_keeps_existing_senders_and_ends_strict(self):
        value = guides.spf_value("v=spf1 include:mailer.example +all", ["aspmx.l.google.com"])
        self.assertEqual(value, "v=spf1 include:mailer.example include:_spf.google.com ~all")

    def test_spf_without_record_or_known_mail_service_uses_mx(self):
        self.assertEqual(guides.spf_value("", []), "v=spf1 mx ~all")

    def test_spf_for_microsoft_mail(self):
        value = guides.spf_value(None, ["acme-example.mail.protection.outlook.com"])
        self.assertEqual(value, "v=spf1 include:spf.protection.outlook.com ~all")

    def test_spf_with_redirect_is_not_replaced(self):
        self.assertIsNone(guides.spf_value("v=spf1 redirect=_spf.example.com", ["aspmx.l.google.com"]))

    def test_dmarc_upgrades_policy_and_keeps_report_address(self):
        value = guides.dmarc_value("v=DMARC1; p=none; rua=mailto:reports@acme.example", "acme.example")
        self.assertEqual(value, "v=DMARC1; p=quarantine; rua=mailto:reports@acme.example")

    def test_new_dmarc_sends_reports_to_the_domain(self):
        self.assertEqual(guides.dmarc_value("", "acme.example"),
                         "v=DMARC1; p=quarantine; rua=mailto:dmarc@acme.example")

    def test_ca_domain_from_certificate_issuer(self):
        self.assertEqual(guides.ca_domain("Let's Encrypt"), "letsencrypt.org")
        self.assertEqual(guides.ca_domain("Unknown CA"), "")


@patch("findings.guides.nameservers", return_value=["kim.ns.cloudflare.com", "tom.ns.cloudflare.com"])
class GuidePageTests(TestCase):
    def setUp(self):
        cache.clear()
        self.organization, self.owner = make_workspace("Acme")
        self.domain = make_domain(self.organization)
        observation = Observation.objects.create(
            organization=self.organization, domain=self.domain, control="email.dmarc", result="fail",
            severity="high", observed={"record": "v=DMARC1; p=none", "mx": ["aspmx.l.google.com"]})
        self.finding = Finding.objects.create(
            organization=self.organization, domain=self.domain, control="email.dmarc", severity="high",
            fingerprint=f"domain:{self.domain.pk}:email.dmarc", asset=self.domain.name,
            first_observation=observation, latest_observation=observation)
        use_workspace(self.client, self.owner, self.organization)

    def test_guide_shows_provider_steps_record_and_check_again(self, _nameservers):
        response = self.client.get(reverse("findings:detail", args=[self.finding.pk]))
        self.assertContains(response, "data-fix-guide")
        self.assertEqual(response.context["guide"].provider.key, "cloudflare")
        self.assertContains(response, "<code id=\"record-1-host\">_dmarc</code>", html=False)
        self.assertContains(response, "v=DMARC1; p=quarantine; rua=mailto:dmarc@acme.example")
        self.assertContains(response, 'data-copy="record-1-value"')
        self.assertContains(response, reverse("findings:recheck", args=[self.finding.pk]))
        self.assertTrue(response.context["guide"].detected)

    def test_another_provider_can_be_chosen(self, _nameservers):
        response = self.client.get(reverse("findings:detail", args=[self.finding.pk]), {"dns": "godaddy"})
        self.assertEqual(response.context["guide"].provider.key, "godaddy")
        self.assertContains(response, 'value="godaddy" selected')
        self.assertFalse(response.context["guide"].detected)

    def test_unknown_provider_choice_falls_back_to_the_detected_one(self, _nameservers):
        response = self.client.get(reverse("findings:detail", args=[self.finding.pk]), {"dns": "nope"})
        self.assertEqual(response.context["guide"].provider.key, "cloudflare")

    def test_nameservers_are_looked_up_once_a_day(self, nameservers):
        self.client.get(reverse("findings:detail", args=[self.finding.pk]))
        self.client.get(reverse("findings:detail", args=[self.finding.pk]))
        self.assertEqual(nameservers.call_count, 1)

    def test_spf_guide_withholds_a_replacement_for_delegated_or_incomplete_policy(self, _nameservers):
        self.finding.control = "email.spf"
        for observed in (
            {"record": "v=spf1 Redirect=_spf.example.com"},
            {"record": "v=spf1 " + "a" * 248},
            {"record": "v=spf1 mx ~all", "count": 2},
        ):
            with self.subTest(observed=observed), override("en"):
                self.finding.latest_observation.observed = observed
                guide = guides.build(self.finding)
                self.assertEqual(guide.records, [])
                self.assertIn("Review the full SPF policy", str(guide.steps[-1]))

    def test_viewers_get_the_plain_advice_only(self, _nameservers):
        viewer = add_member(self.organization, "viewer", "viewer")
        use_workspace(self.client, viewer, self.organization)
        response = self.client.get(reverse("findings:detail", args=[self.finding.pk]))
        self.assertNotContains(response, "data-fix-guide")

    def test_no_guide_once_resolved(self, _nameservers):
        self.finding.status = Finding.Status.RESOLVED
        self.finding.save()
        self.assertIsNone(guides.build(self.finding))

    def test_cloudflare_website_settings_get_steps(self, _nameservers):
        self.finding.control = "web.redirect"
        self.assertIn("Always Use HTTPS", str(guides.build(self.finding).steps[-1]))

    def test_website_settings_elsewhere_have_no_guide(self, _nameservers):
        self.finding.control = "web.redirect"
        self.assertIsNone(guides.build(self.finding, "godaddy"))


class FortressTests(TestCase):
    def test_each_stone_is_two_points(self):
        wall = charts.fortress(62)
        for score in (0, 1, 61, 62, 99, 100):
            stones = charts.fortress(score)["stones"]
            shown = sum(s["value"] if s["on"] else (1 if s["part_w"] else 0) for s in stones)
            self.assertEqual(shown, score)
        self.assertEqual(sum(s["value"] for s in wall["stones"]), 100)
        self.assertFalse(wall["crowned"])

    def test_strong_score_is_crowned(self):
        self.assertTrue(charts.fortress(80)["crowned"])
        self.assertIsNone(charts.fortress(None))

    def test_overview_draws_the_wall(self):
        organization, owner = make_workspace("Acme")
        domain = Domain.objects.create(organization=organization, name="a.example", status=Domain.Status.VERIFIED,
                                       verified_at=timezone.now())
        CheckRun.objects.create(organization=organization, domain=domain, status=CheckRun.Status.COMPLETE,
                                score=84, coverage=100)
        use_workspace(self.client, owner, organization)
        response = self.client.get(reverse("core:overview"))
        self.assertContains(response, "data-fortress")
        self.assertContains(response, 'data-count-up="84"')
        self.assertContains(response, "is-crowned")
