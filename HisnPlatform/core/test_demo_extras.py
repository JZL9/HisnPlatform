from django.test import TestCase, override_settings

from brandwatch.models import Lookalike
from breaches.models import Breach
from core.demo_extras import seed_extras
from core.testing import make_domain, make_workspace
from mailguard.models import Detection


@override_settings(HISN_FLAGS_ON=["mailguard", "brandwatch"])
class DemoExtrasTests(TestCase):
    def test_seeds_sample_data_without_copying_real_domains(self):
        organization, owner = make_workspace("Najd", is_demo=True)
        for name in ("najd-trading.example", "najd-store.example"):
            make_domain(organization, name)
        seed_extras(organization, owner)
        seed_extras(organization, owner)  # running twice adds nothing
        own = set(organization.domains.values_list("name", flat=True))
        names = set(Lookalike.objects.values_list("name", flat=True))
        self.assertEqual(len(names), 2)
        self.assertFalse(names & own)
        self.assertEqual(Breach.objects.count(), 1)
        self.assertEqual(Detection.objects.count(), 4)


class DemoConsultantTests(TestCase):
    @override_settings(DEMO_MODE_ENABLED=True, HISN_FLAGS_ON=["marketplace"])
    def test_consultant_can_enter_the_demo_without_a_workspace(self):
        from django.urls import reverse

        from core.demo_extras import seed_consultant

        seed_consultant()
        response = self.client.post(reverse("core:demo_login"), {"role": "consultant"})
        self.assertRedirects(response, reverse("consultants:home"), fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("consultants:home")).status_code, 200)

    def test_sar_filter(self):
        from core.templatetags.hisn import sar

        self.assertEqual([sar(50000), sar(1), sar(123456789), sar(None)], ["500.00", "0.01", "1,234,567.89", ""])
