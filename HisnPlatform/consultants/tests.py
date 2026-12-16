from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import AccountType
from core.testing import make_user, make_workspace, use_workspace
from staff.models import QueueItem, StaffAuditEvent
from staff.tests.helpers import make_staff, sign_in
from tickets.models import Rating, Ticket

from .models import ConsultantProfile


PROFILE_DATA = {
    "display_name": "Noura Security",
    "bio": "Cloud security consultant",
    "specialties": "Cloud, Incident response",
    "languages": "Arabic, English",
    "years_experience": 8,
    "certifications": "CISSP, ISC2, 1234",
    "portfolio": "Cloud security assessment",
    "portfolio_url": "https://example.com/work",
    "website_url": "https://example.com",
    "availability": "Weekdays",
}


@override_settings(HISN_FLAGS_ON={"marketplace", "staff_console"}, HISN_FLAGS_OFF=set(), LANGUAGE_CODE="en")
class MarketplaceProfileTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.consultant = make_user("noura")
        cls.consultant.account_type = AccountType.CONSULTANT
        cls.consultant.save(update_fields=["account_type"])
        cls.organization, cls.owner = make_workspace()
        cls.agent = make_staff("verifier", {"consultant_verification": "agent"}, enrol=False)
        cls.other_staff = make_staff("moderator", {"moderation": "agent"}, enrol=False)

    def submit_profile(self):
        self.client.force_login(self.consultant)
        response = self.client.post(reverse("consultants:home"), {**PROFILE_DATA, "action": "submit"})
        self.assertRedirects(response, reverse("consultants:home"))
        return QueueItem.objects.latest("pk")

    def test_cn1_profile_evidence_saved_and_hidden_until_approved(self):
        item = self.submit_profile()
        profile = ConsultantProfile.objects.get(user=self.consultant)
        self.assertEqual(profile.certifications, PROFILE_DATA["certifications"])
        self.assertEqual(profile.portfolio, PROFILE_DATA["portfolio"])
        self.assertEqual(profile.portfolio_url, PROFILE_DATA["portfolio_url"])
        self.assertEqual(profile.website_url, PROFILE_DATA["website_url"])
        self.assertEqual(item.subject, profile)
        self.assertContains(self.client.get(reverse("consultants:home")), "In review")
        self.assertEqual(self.client.post(reverse("consultants:home"), {**PROFILE_DATA, "action": "submit"}).status_code, 409)
        self.assertNotContains(self.client.get(reverse("consultants:directory")), profile.display_name)

    def test_cn2_public_and_workspace_filters_and_weighted_sort(self):
        fields = {**PROFILE_DATA, "status": ConsultantProfile.Status.VERIFIED}
        for name, stars, count, overrides in [
            ("Established", 5, 50, {}),
            ("New", 5, 1, {}),
            ("Different specialty", 5, 10, {"specialties": "Governance"}),
            ("Different language", 5, 10, {"languages": "French"}),
            ("Unverified", 5, 10, {"status": ConsultantProfile.Status.PENDING}),
            ("Unrated", 0, 0, {}),
        ]:
            user = make_user(name.lower().replace(" ", "-"))
            user.account_type = AccountType.CONSULTANT
            user.save(update_fields=["account_type"])
            profile = ConsultantProfile.objects.create(user=user, **{**fields, "display_name": name, **overrides})
            for index in range(count):
                ticket = Ticket.objects.create(
                    consultant=profile, organization=self.organization, title="Closed consultation",
                    status=Ticket.Status.CLOSED,
                )
                Rating.objects.create(
                    ticket=ticket, author=self.owner, stars=stars - int(name == "Established" and index < 15),
                    expertise=stars, communication=stars, timeliness=stars, visibility=Rating.Visibility.PUBLIC,
                )
        filters = {"specialty": "cloud", "language": "arabic", "min_rating": "3", "sort": "rating"}
        response = self.client.get(reverse("consultants:directory"), filters)
        self.assertEqual([p.display_name for p in response.context["page"]], ["Established", "New"])
        use_workspace(self.client, self.owner, self.organization)
        response = self.client.get(reverse("consultants:workspace_directory"), {**filters, "min_rating": "4"})
        self.assertEqual([p.display_name for p in response.context["page"]], ["Established"])

    def test_st2_staff_decisions_audited_notified_and_update_visibility(self):
        item = self.submit_profile()
        url = reverse("consultants:review", args=[item.pk])
        queue_url = reverse("staff:queue_item", args=[item.queue, item.pk])
        sign_in(self.client, self.other_staff)
        self.assertEqual(self.client.get(url).status_code, 403)
        sign_in(self.client, self.agent)
        self.assertContains(self.client.get(queue_url), url)
        self.assertEqual(self.client.post(url, {"decision": "verified", "reason": "Checked"}).status_code, 403)
        self.client.post(reverse("staff:claim", args=[item.queue, item.pk]))
        self.assertEqual(self.client.post(url, {"decision": "rejected", "reason": " "}).status_code, 400)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertRedirects(self.client.post(url, {"decision": "rejected", "reason": "Expired credential"}), queue_url)
        self.assertNotContains(self.client.get(reverse("consultants:directory")), PROFILE_DATA["display_name"])
        self.assertIn("Expired credential", mail.outbox[-1].body)
        self.assertEqual(mail.outbox[-1].to, [self.consultant.email])
        audit = StaffAuditEvent.objects.get(action="consultant.verification_decided")
        self.assertEqual(audit.before, {"status": "pending"})
        self.assertEqual(audit.after, {"status": "rejected"})
        self.assertEqual(audit.reason, "Expired credential")

        item = self.submit_profile()
        sign_in(self.client, self.agent)
        self.client.post(reverse("staff:claim", args=[item.queue, item.pk]))
        url = reverse("consultants:review", args=[item.pk])
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.post(url, {"decision": "verified", "reason": "Credential verified"}).status_code, 302)
        self.assertContains(self.client.get(reverse("consultants:directory")), PROFILE_DATA["display_name"])
        self.assertIn("Credential verified", mail.outbox[-1].body)
        item.refresh_from_db()
        self.assertEqual(item.status, QueueItem.Status.DONE)
        self.assertEqual(self.client.post(url, {"decision": "rejected", "reason": "Duplicate"}).status_code, 409)

    @override_settings(HISN_FLAGS_OFF={"marketplace"})
    def test_marketplace_off(self):
        self.client.force_login(self.consultant)
        self.assertNotContains(self.client.get(reverse("consultants:home")), "Submit for verification")
        self.assertEqual(self.client.post(reverse("consultants:home"), PROFILE_DATA).status_code, 404)
        self.assertEqual(self.client.get(reverse("consultants:directory")).status_code, 404)
