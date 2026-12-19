import secrets
from datetime import timedelta
from unittest.mock import patch

from django.conf import settings
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.jobs import run_job
from core.models import Job
from core.testing import add_member, make_domain, make_workspace, use_workspace
from notifications.models import Notification
from organizations.models import Role

from .forms import MAX_ROWS
from .models import Campaign, Target


@override_settings(
    HISN_FLAGS_ON=["awareness"], HISN_FLAGS_OFF=[], JOBS_RUN_INLINE=True, LANGUAGE_CODE="en",
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", AWARENESS_FROM_EMAIL="simulation@hisn.example",
)
class AwarenessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organization, cls.owner = make_workspace()
        cls.analyst = add_member(cls.organization, "awareness-analyst", Role.ANALYST)
        cls.viewer = add_member(cls.organization, "awareness-viewer", Role.VIEWER)
        cls.domain = make_domain(cls.organization)
        make_domain(cls.organization, "pending.example", verified=False)
        cls.other_org, cls.other_owner = make_workspace(name="Other")
        make_domain(cls.other_org, "other.example")

    def setUp(self):
        use_workspace(self.client, self.owner, self.organization)

    def create_campaign(self, **fields):
        data = {
            "name": "Awareness exercise", "template_code": "invoice", "language": "en", "difficulty": "medium",
            "acknowledged": "on", "pasted_targets": "sam@acme.example,Sam,Finance\nlee@team.acme.example,Lee,Engineering",
        }
        data.update(fields)
        return self.client.post(reverse("awareness:create"), data)

    def send_campaign(self, campaign):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("awareness:send", args=[campaign.pk]))
        self.assertRedirects(response, reverse("awareness:results", args=[campaign.pk]))
        campaign.refresh_from_db()

    def test_em6_one_bad_domain_refuses_the_entire_list(self):
        response = self.create_campaign(pasted_targets=(
            "valid@acme.example\nexternal@other.example\nlookalike@evilacme.example\ninvalid@pending.example\n"
            "prefix@acme.example.example"
        ))
        self.assertContains(response, "Check lines 2, 3, 4, 5")
        self.assertFalse(Campaign.objects.exists())
        self.assertFalse(Target.objects.exists())

    def test_em6_landing_tracks_clicks_and_has_no_form_controls(self):
        self.create_campaign()
        target = Target.objects.get(email="sam@acme.example")
        url = reverse("awareness_public:landing", args=[target.token])
        public = Client(enforce_csrf_checks=True)
        response = public.get(url)
        self.assertContains(response, "This was a HISN phishing test")
        html = response.content.decode().lower()
        self.assertNotRegex(html, r"<\s*(form|input|textarea)\b")
        self.assertNotRegex(html, r"type\s*=\s*[\"']?(password|text)\b")
        self.assertContains(response, 'href="?a=', count=9)
        self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
        self.assertIn("no-store", response.headers["Cache-Control"])
        target.refresh_from_db()
        self.assertIsNotNone(target.clicked_at)
        first_click = target.clicked_at
        self.assertContains(public.get(url, {"a": "1"}), "Correct.")
        self.assertNotContains(public.get(url, {"a": "arbitrary input"}), "arbitrary input")
        target.refresh_from_db()
        self.assertEqual(target.clicked_at, first_click)
        self.assertEqual(public.post(url, {"a": "1"}).status_code, 403)

    def test_em6_results_by_department_and_person_and_repeat_clickers(self):
        self.create_campaign()
        campaign = Campaign.objects.get()
        self.send_campaign(campaign)
        sam = campaign.targets.get(email="sam@acme.example")
        Client().get(reverse("awareness_public:landing", args=[sam.token]))
        use_workspace(self.client, self.analyst, self.organization)
        report_url = reverse("awareness:mark_reported", args=[campaign.pk, sam.pk])
        self.assertEqual(self.client.post(report_url).status_code, 302)
        sam.refresh_from_db()
        self.assertIsNotNone(sam.reported_at)
        first_report = sam.reported_at
        self.client.post(report_url)
        sam.refresh_from_db()
        self.assertEqual(sam.reported_at, first_report)

        use_workspace(self.client, self.owner, self.organization)
        self.create_campaign(name="Second exercise")
        second = Campaign.objects.get(name="Second exercise")
        self.send_campaign(second)
        second_target = second.targets.get(email=sam.email)
        Client().get(reverse("awareness_public:landing", args=[second_target.token]))

        use_workspace(self.client, self.analyst, self.organization)
        response = self.client.get(reverse("awareness:results", args=[campaign.pk]))
        self.assertContains(response, "By department")
        self.assertContains(response, "By person")
        self.assertContains(response, "sam@acme.example")
        self.assertContains(response, "Assigned training")
        self.assertEqual(response.context["totals"]["clicked"], 1)
        departments = {row["department"]: row for row in response.context["departments"]}
        self.assertEqual(departments["Finance"]["clicked"], 1)
        self.assertEqual(departments["Finance"]["reported"], 1)
        self.assertEqual(departments["Engineering"]["clicked"], 0)
        self.assertEqual(list(response.context["training"]), [{"email": sam.email, "campaigns_clicked": 2}])

    def test_owner_acknowledgement_is_required(self):
        response = self.create_campaign(acknowledged="")
        self.assertTrue(response.context["form"].errors["acknowledged"])
        self.assertFalse(Campaign.objects.exists())

    def test_send_one_message_per_target_and_notify_owners(self):
        self.create_campaign()
        campaign = Campaign.objects.get()
        self.assertTrue(campaign.acknowledged)
        self.assertIsNotNone(campaign.acknowledged_at)
        self.send_campaign(campaign)
        self.assertEqual(campaign.status, Campaign.Status.DONE)
        simulations = [m for m in mail.outbox if m.from_email == "simulation@hisn.example"]
        self.assertEqual(len(simulations), 2)  # the owner's "finished" alert is sent separately
        for message in simulations:
            self.assertEqual(len(message.to), 1)
            self.assertEqual(message.from_email, "simulation@hisn.example")
            target = campaign.targets.get(email=message.to[0])
            self.assertIsNotNone(target.delivered_at)
            landing = reverse("awareness_public:landing", args=[target.token])
            pixel = reverse("awareness_public:pixel", args=[target.token])
            self.assertIn(settings.SITE_URL + landing, message.body)
            self.assertIn(settings.SITE_URL + pixel, message.alternatives[0].content)
        self.assertEqual(list(Notification.objects.filter(
            kind="simulation_done", dedupe_key=f"simulation:{campaign.pk}",
        ).values_list("recipient_id", flat=True)), [self.owner.pk])

    def test_future_schedule_and_cancel(self):
        future = timezone.localtime(timezone.now() + timedelta(hours=1))
        self.create_campaign(scheduled_at=future.strftime("%Y-%m-%dT%H:%M"))
        campaign = Campaign.objects.get()
        self.send_campaign(campaign)
        self.assertEqual(campaign.status, Campaign.Status.SCHEDULED)
        job = Job.objects.get(kind="awareness_send")
        self.assertEqual(job.status, Job.Status.QUEUED)
        self.assertEqual(job.run_after, campaign.scheduled_at)
        self.client.post(reverse("awareness:cancel", args=[campaign.pk]))
        job.refresh_from_db()
        campaign.refresh_from_db()
        self.assertEqual(job.status, Job.Status.CANCELED)
        self.assertEqual(campaign.status, Campaign.Status.CANCELLED)

    @override_settings(JOBS_RUN_INLINE=False)
    def test_domain_is_rechecked_before_the_worker_sends(self):
        self.create_campaign()
        campaign = Campaign.objects.get()
        self.send_campaign(campaign)
        self.domain.mark_lapsed()
        self.domain.save()
        run_job(Job.objects.get(kind="awareness_send").pk)
        campaign.refresh_from_db()
        self.assertEqual(campaign.status, Campaign.Status.CANCELLED)
        self.assertFalse(campaign.targets.filter(delivered_at__isnull=False).exists())

    def test_tokens_have_secure_random_source_and_unknown_tokens_404(self):
        with patch("awareness.models.secrets.token_urlsafe", wraps=secrets.token_urlsafe) as generator:
            self.create_campaign()
        self.assertEqual(generator.call_count, 2)
        for call in generator.call_args_list:
            self.assertEqual(call.args, (24,))
        tokens = list(Target.objects.values_list("token", flat=True))
        self.assertEqual(len(set(tokens)), 2)
        for token in tokens:
            self.assertRegex(token, r"^[A-Za-z0-9_-]{32}$")
        for view in ("landing", "pixel"):
            self.assertEqual(Client().get(reverse(f"awareness_public:{view}", args=["z" * 32])).status_code, 404)

    def test_open_pixel_records_the_first_open_only(self):
        self.create_campaign()
        target = Target.objects.first()
        url = reverse("awareness_public:pixel", args=[target.token])
        public = Client()
        response = public.get(url)
        self.assertEqual(response.headers["Content-Type"], "image/gif")
        self.assertTrue(response.content.startswith(b"GIF89a"))
        target.refresh_from_db()
        self.assertIsNotNone(target.opened_at)
        first_open = target.opened_at
        public.get(url)
        target.refresh_from_db()
        self.assertEqual(target.opened_at, first_open)
        self.assertIsNone(target.clicked_at)

    def test_other_workspace_campaign_and_target_actions_404(self):
        self.create_campaign()
        campaign = Campaign.objects.get()
        target = campaign.targets.first()
        use_workspace(self.client, self.other_owner, self.other_org)
        self.assertEqual(self.client.get(reverse("awareness:results", args=[campaign.pk])).status_code, 404)
        for view in ("send", "cancel"):
            self.assertEqual(self.client.post(reverse(f"awareness:{view}", args=[campaign.pk])).status_code, 404)
        report_url = reverse("awareness:mark_reported", args=[campaign.pk, target.pk])
        self.assertEqual(self.client.post(report_url).status_code, 404)

    def test_roles(self):
        self.create_campaign()
        campaign = Campaign.objects.get()
        target = campaign.targets.first()
        for member in (self.analyst, self.viewer):
            use_workspace(self.client, member, self.organization)
            self.assertEqual(self.client.get(reverse("awareness:create")).status_code, 403)
            for view in ("send", "cancel"):
                self.assertEqual(self.client.post(reverse(f"awareness:{view}", args=[campaign.pk])).status_code, 403)
        response = self.client.get(reverse("awareness:results", args=[campaign.pk]))
        self.assertContains(response, "Totals")
        self.assertNotContains(response, target.email)
        self.assertNotContains(response, "Finance")
        self.assertNotContains(response, "Assigned training")
        report_url = reverse("awareness:mark_reported", args=[campaign.pk, target.pk])
        self.assertEqual(self.client.post(report_url).status_code, 403)

    def test_flag_off_hides_private_and_public_views(self):
        self.create_campaign()
        target = Target.objects.first()
        with self.settings(HISN_FLAGS_OFF=["awareness"]):
            self.assertEqual(self.client.get(reverse("awareness:index")).status_code, 404)
            for view in ("landing", "pixel"):
                self.assertEqual(Client().get(reverse(f"awareness_public:{view}", args=[target.token])).status_code, 404)

    def test_csv_limits_and_type(self):
        header = b"email,name,department\n"
        rows = b"".join(f"user{i}@acme.example,,\n".encode() for i in range(501))
        cases = [
            (header + rows, "text/csv", "at most 500 target rows"),
            (header + b"x" * (200 * 1024), "text/csv", "200 KB or smaller"),
            (header + b"sam@acme.example,Sam,Finance\n", "text/plain", "text/csv content type"),
        ]
        for content, media_type, error in cases:
            with self.subTest(media_type=media_type, error=error):
                upload = SimpleUploadedFile("targets.csv", content, content_type=media_type)
                response = self.create_campaign(csv_file=upload, pasted_targets="")
                self.assertContains(response, error)
                self.assertFalse(Campaign.objects.exists())

    def test_csv_accepts_500_rows_including_verified_subdomains(self):
        rows = "".join(f"user{i}@team.acme.example,Employee {i},Finance\n" for i in range(500))
        upload = SimpleUploadedFile("targets.csv", f"email,name,department\n{rows}".encode(), content_type="text/csv")
        response = self.create_campaign(csv_file=upload, pasted_targets="")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Target.objects.count(), 500)


@override_settings(
    HISN_FLAGS_ON=["awareness"], HISN_FLAGS_OFF=[], JOBS_RUN_INLINE=True, LANGUAGE_CODE="en",
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", AWARENESS_FROM_EMAIL="simulation@hisn.example",
)
class SimplerCampaignTests(AwarenessTests):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        for user in (cls.owner, cls.analyst):
            user.email = f"{user.username}@acme.example"
            user.first_name = user.username.title()
            user.save(update_fields=["email", "first_name"])
        cls.viewer.email = "viewer@gmail.example"  # Not on a verified domain: never targeted.
        cls.viewer.save(update_fields=["email"])

    def test_whole_team_without_a_list_and_send_now(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.create_campaign(pasted_targets="", include_team="on", send_now="1")
        campaign = Campaign.objects.get()
        self.assertRedirects(response, reverse("awareness:results", args=[campaign.pk]))
        self.assertEqual(sorted(campaign.targets.values_list("email", flat=True)),
                         ["awareness-analyst@acme.example", f"{self.owner.username}@acme.example"])
        campaign.refresh_from_db()
        self.assertNotEqual(campaign.status, Campaign.Status.DRAFT)

    def test_team_plus_pasted_people_are_merged(self):
        self.create_campaign(include_team="on")
        self.assertEqual(Campaign.objects.get().targets.count(), 4)

    def test_team_only_enforces_recipient_cap(self):
        targets = [Target(email=f"staff-{index}@acme.example") for index in range(MAX_ROWS + 1)]
        with patch("awareness.forms.team_targets", return_value=targets):
            response = self.create_campaign(pasted_targets="", include_team="on")
        self.assertContains(response, "A campaign can have at most 500 people.")
        self.assertFalse(Campaign.objects.exists())

    @override_settings(JOBS_RUN_INLINE=False)
    def test_send_now_overrides_future_schedule(self):
        before = timezone.now()
        tomorrow = timezone.localtime(before + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
        response = self.create_campaign(send_now="1", scheduled_at=tomorrow)
        campaign = Campaign.objects.get()
        self.assertRedirects(response, reverse("awareness:results", args=[campaign.pk]))
        job = Job.objects.get(dedupe_key=f"awareness-send:{campaign.pk}")
        self.assertLessEqual(before, job.run_after)
        self.assertLessEqual(job.run_after, timezone.now())

    def test_nobody_chosen_is_refused(self):
        response = self.create_campaign(pasted_targets="")
        self.assertContains(response, "Choose who receives the test")
        self.assertFalse(Campaign.objects.exists())

    def test_click_alerts_owners_once_and_shows_on_dashboard(self):
        self.create_campaign()
        campaign = Campaign.objects.get()
        sam, lee = campaign.targets.order_by("email")[1], campaign.targets.order_by("email")[0]
        public = Client()
        for target in (sam, sam, lee):
            public.get(reverse("awareness_public:landing", args=[target.token]))
        alerts = Notification.objects.filter(kind="simulation_click")
        self.assertEqual(alerts.filter(recipient=self.owner).count(), 1)
        self.assertFalse(alerts.filter(recipient=self.viewer).exists())
        Campaign.objects.filter(pk=campaign.pk).update(status=Campaign.Status.DONE)
        page = self.client.get(reverse("core:overview"))
        self.assertContains(page, "data-phishing-summary")
        self.assertContains(page, "2 of 2 fell for it (100%)")
        self.assertContains(page, "Sam")
        results = self.client.get(reverse("awareness:results", args=[campaign.pk]))
        self.assertContains(results, "data-fell-for-it")
        use_workspace(self.client, self.viewer, self.organization)
        self.assertNotContains(self.client.get(reverse("core:overview")), "data-phishing-summary")


for _name in [n for n in dir(AwarenessTests) if n.startswith("test_")]:
    setattr(SimplerCampaignTests, _name, None)
