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
        self.assertRedirects(response, reverse("consultants:overview"), fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("consultants:overview")).status_code, 200)
        self.assertEqual(self.client.get(reverse("consultants:home")).status_code, 200)

    @override_settings(DEMO_MODE_ENABLED=True, HISN_FLAGS_ON=["marketplace"])
    def test_sample_profile_changes_keep_the_consultant_in_the_directory(self):
        from django.urls import reverse

        from consultants.models import ConsultantProfile
        from core.demo_extras import seed_consultant

        user = seed_consultant()
        self.client.force_login(user)
        profile_url = reverse("consultants:home")
        response = self.client.post(profile_url, {
            "action": "save", "display_name": "Sample Consultant", "years_experience": 12,
            "bio": "Sample consultant biography.", "specialties": "Web security",
            "languages": "Arabic, English", "availability": "Weekdays",
            "website_url": "https://example.com",
        })
        self.assertRedirects(response, profile_url)
        profile = ConsultantProfile.public().get(user=user)
        self.assertEqual(profile.display_name, "Sample Consultant")
        self.assertEqual(profile.website_url, "")

    def test_sar_filter(self):
        from core.templatetags.hisn import sar

        self.assertEqual([sar(50000), sar(1), sar(123456789), sar(None)], ["500.00", "0.01", "1,234,567.89", ""])
