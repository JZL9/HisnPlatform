from unittest import mock

from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from core.testing import add_member, make_domain, make_workspace, use_workspace
from mailguard.detect import Context, MessageMeta, analyze
from notifications.models import Notification

from .models import Lookalike
from .permutations import candidates
from .services import check_organization, known_lookalikes


class PermutationTests(SimpleTestCase):
    def test_covers_typos_homoglyphs_and_tld_swaps(self):
        names = candidates("najd-store.sa")
        for expected in ("najd-store.com", "najd-store.com.sa", "najd-stor.sa", "najd-st0re.sa", "najdstore.sa",
                         "najd-storre.sa", "najd-store-pay.sa"):
            self.assertIn(expected, names)
        self.assertNotIn("najd-store.sa", names)
        self.assertTrue(any(name.startswith("xn--") for name in names))  # Cyrillic look-alike letters
        self.assertLessEqual(len(names), 400)


def fake_dns(table):
    return lambda name: table.get(name, (False, False))


@override_settings(HISN_FLAGS_ON=("brandwatch",), LANGUAGE_CODE="en", BRANDWATCH_CT_ENABLED=False)
class WatchTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Najd")
        self.domain = make_domain(self.organization, "najd-store.sa")
        make_domain(self.organization, "unverified.sa", verified=False)
        self.viewer = add_member(self.organization, "viewer", "viewer")

    def run_check(self, table):
        with mock.patch("brandwatch.lookup.registered", side_effect=fake_dns(table)) as lookup:
            check_organization(self.organization)
        return lookup

    def test_em7_lookalike_with_mx_alerts_once_not_daily(self):
        table = {"najd-st0re.sa": (True, True)}
        for _day in range(3):
            lookup = self.run_check(table)
        self.assertFalse(any("unverified" in call.args[0] for call in lookup.call_args_list))
        item = Lookalike.objects.get()
        self.assertTrue(item.has_mx)
        alerts = Notification.objects.filter(kind="lookalike_mx")
        self.assertEqual(list(alerts.values_list("recipient", "severity")), [(self.owner.pk, "high")])

    def test_registration_then_mx_alerts_each_stage_once(self):
        self.run_check({"najdstore.sa": (True, False)})
        self.run_check({"najdstore.sa": (True, False)})
        self.assertEqual(Notification.objects.filter(kind="lookalike").count(), 1)
        self.run_check({"najdstore.sa": (True, True)})
        self.run_check({"najdstore.sa": (True, True)})
        self.assertEqual(Notification.objects.filter(kind="lookalike_mx").count(), 1)

    def test_dns_errors_do_not_change_state_and_gone_names_stop_feeding_scoring(self):
        self.run_check({"najdstore.sa": (True, True)})
        with mock.patch("brandwatch.lookup.registered", return_value=None):
            check_organization(self.organization)
        self.assertEqual(Lookalike.objects.get().status, Lookalike.Status.ACTIVE)
        self.assertEqual(known_lookalikes(self.organization), {"najdstore.sa"})
        self.run_check({})
        self.assertEqual(Lookalike.objects.get().status, Lookalike.Status.GONE)
        self.assertEqual(known_lookalikes(self.organization), set())

    def test_feeds_email_sender_scoring(self):
        message = MessageMeta(id="1", mailbox="a@najd-store.sa", from_header="<billing@totally-different.sa>",
                              auth_results="spf=pass dkim=pass dmarc=pass")
        plain = analyze(message, Context(company_domains={"najd-store.sa"}))
        watched = analyze(message, Context(company_domains={"najd-store.sa"},
                                           known_lookalikes={"totally-different.sa"}))
        self.assertNotIn("lookalike_domain", {r["code"] for r in plain.reasons})
        self.assertIn("lookalike_domain", {r["code"] for r in watched.reasons})

    def test_page_roles_and_tenancy(self):
        self.run_check({"najdstore.sa": (True, True)})
        item = Lookalike.objects.get()
        use_workspace(self.client, self.viewer, self.organization)
        self.assertContains(self.client.get(reverse("brandwatch:index")), "data-mx")
        self.assertEqual(self.client.post(reverse("brandwatch:decide", args=[item.pk]),
                                          {"decision": "dismiss"}).status_code, 403)
        other, other_owner = make_workspace("Other")
        use_workspace(self.client, other_owner, other)
        self.assertEqual(self.client.post(reverse("brandwatch:decide", args=[item.pk]),
                                          {"decision": "dismiss"}).status_code, 404)
        use_workspace(self.client, self.owner, self.organization)
        self.client.post(reverse("brandwatch:decide", args=[item.pk]), {"decision": "dismiss"})
        item.refresh_from_db()
        self.assertEqual(item.status, Lookalike.Status.DISMISSED)
        with override_settings(HISN_FLAGS_ON=()):
            self.assertEqual(self.client.get(reverse("brandwatch:index")).status_code, 404)

    @override_settings(BRANDWATCH_CT_ENABLED=True)
    def test_certificate_transparency_names_are_checked(self):
        reply = mock.Mock(status_code=200)
        reply.raise_for_status.return_value = None
        reply.json.return_value = [{"name_value": "www.najd-storesa.com\nnajd-storesa.com"},
                                   {"name_value": "unrelated.example"}]
        with mock.patch("brandwatch.lookup.requests.get", return_value=reply):
            self.run_check({"najd-storesa.com": (True, False)})
        self.assertTrue(Lookalike.objects.get(name="najd-storesa.com").seen_in_ct)
        self.assertFalse(Lookalike.objects.filter(name="unrelated.example").exists())
