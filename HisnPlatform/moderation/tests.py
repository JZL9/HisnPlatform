import json

import requests
from unittest import mock

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from core.models import AIBudget
from core.testing import make_domain, make_user, make_workspace
from findings.models import Finding, FindingEvent
from staff.models import QueueItem, StaffAuditEvent
from staff.tests.helpers import make_staff, sign_in

from . import adapters, queues, services
from .models import Appeal, ModerationCase

ABUSIVE_AR = "يا نصاب يا حرامي، أسوأ مستشار، الله ياخذك"
CLEAN_AR = "خدمة ممتازة وشرح واضح، حل المشكلة في يومين"
STATES = {}


def _response(content):
    response = mock.Mock(status_code=200)
    response.json.return_value = {"choices": [{"message": {"content": json.dumps(content)}}],
                                  "usage": {"prompt_tokens": 50, "completion_tokens": 20}}
    return response


def ai_answer(text_scores):
    """Fake provider: score each text by a lookup, like a real classifier would."""
    def post(*args, **kwargs):
        text = json.loads(kwargs["json"]["messages"][-1]["content"])["text"]
        categories, score = text_scores.get(text, ([], 0.05))
        return _response({"categories": categories, "score": score})
    return post


# Ticket and rating models register their own adapters; tests use a finding note as stand-in content.
adapters.register(FindingEvent, adapters.Adapter(
    kind="test_note", label="Test note",
    text=lambda obj: obj.note, author=lambda obj: obj.actor,
    apply=lambda obj, state: STATES.__setitem__(obj.pk, state),
    can_report=lambda obj, user: user.pk == obj.finding.organization.created_by_id,
))


@override_settings(DEEPSEEK_ENABLED=True, DEEPSEEK_API_KEY="test-key-not-real", DEEPSEEK_BUDGET_USD="5.00",
                   HISN_FLAGS_ON=("moderation",), LANGUAGE_CODE="en")
class ModerationTests(TestCase):
    def setUp(self):
        AIBudget.objects.all().delete()
        STATES.clear()
        self.organization, self.owner = make_workspace("Acme")
        self.owner.email = "owner@example.com"
        self.owner.save()
        domain = make_domain(self.organization)
        self.finding = Finding.objects.create(organization=self.organization, domain=domain, control="email.dmarc",
                                              fingerprint="dmarc", asset=domain.name, severity="high")
        self.lead = make_staff("modlead", {"moderation": "lead"}, enrol=False)
        self.agent = make_staff("modagent", {"moderation": "agent"}, enrol=False)

    def note(self, text):
        return FindingEvent.objects.create(finding=self.finding, organization=self.organization, actor=self.owner,
                                           kind="comment", note=text)

    def submit(self, text, scores=None):
        obj = self.note(text)
        with mock.patch("core.ai_gateway.requests.post", side_effect=ai_answer(scores or {})):
            return obj, services.submit(obj)

    # MD2 ----------------------------------------------------------------
    def test_abusive_arabic_review_is_held_not_published(self):
        obj, case = self.submit(ABUSIVE_AR, {ABUSIVE_AR: (["insult"], 0.7)})
        self.assertEqual(case.status, ModerationCase.Status.HELD)
        self.assertEqual(STATES[obj.pk], "pending")
        self.assertFalse(services.is_public(obj))
        self.assertTrue(QueueItem.objects.filter(kind=queues.HELD, object_id=str(case.pk)).exists())

    def test_clean_arabic_review_is_published(self):
        obj, case = self.submit(CLEAN_AR)
        self.assertEqual(case.status, ModerationCase.Status.PUBLISHED)
        self.assertEqual(STATES[obj.pk], "public")
        self.assertFalse(QueueItem.objects.exists())

    def test_very_abusive_text_is_hidden_but_never_deleted_by_ai(self):
        with self.captureOnCommitCallbacks(execute=True):
            obj, case = self.submit(ABUSIVE_AR, {ABUSIVE_AR: (["insult", "hate"], 0.95)})
        self.assertEqual(case.status, ModerationCase.Status.HIDDEN)
        self.assertEqual(case.text, ABUSIVE_AR)
        self.assertTrue(QueueItem.objects.filter(kind=queues.HIDDEN).exists())
        self.assertEqual(len(mail.outbox), 1)

    def test_ai_outage_holds_everything_for_humans(self):
        obj = self.note(CLEAN_AR)
        with mock.patch("core.ai_gateway.requests.post", side_effect=requests.ConnectionError("down")):
            case = services.submit(obj)
        self.assertEqual(case.status, ModerationCase.Status.HELD)
        self.assertEqual(case.verdicts.get().source, "fallback")

    @override_settings(DEEPSEEK_ENABLED=False)
    def test_ai_not_configured_holds_everything(self):
        self.assertEqual(services.submit(self.note(CLEAN_AR)).status, ModerationCase.Status.HELD)

    def test_off_platform_payment_is_held_even_if_ai_says_clean(self):
        _, case = self.submit("حوّل لي على واتساب 0551234567 وأعطيك خصم")
        self.assertEqual(case.status, ModerationCase.Status.HELD)
        self.assertIn("off_platform_payment", case.verdicts.get().categories)

    # MD1 ----------------------------------------------------------------
    def _held_item(self, text=ABUSIVE_AR):
        obj, case = self.submit(text, {text: (["insult"], 0.7)})
        return obj, case, QueueItem.objects.get(object_id=str(case.pk), kind=queues.HELD)

    def test_hide_and_delete_need_a_reason(self):
        _, _, item = self._held_item()
        for decision in ("hide", "delete"):
            with self.assertRaises(services.ModerationError):
                services.decide(self.lead, item, decision, " ")

    def test_delete_removes_content_notifies_and_audits(self):
        obj, case, item = self._held_item()
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            services.decide(self.lead, item, "delete", "Insults another person")
        case.refresh_from_db()
        self.assertEqual((case.status, case.text), (ModerationCase.Status.DELETED, ""))
        self.assertEqual(STATES[obj.pk], "deleted")
        self.assertFalse(services.is_public(obj))
        self.assertEqual(mail.outbox[0].to, ["owner@example.com"])
        self.assertIn("Insults another person", mail.outbox[0].body)
        self.assertTrue(StaffAuditEvent.objects.filter(action="moderation.delete", actor=self.lead).exists())
        item.refresh_from_db()
        self.assertEqual(item.status, QueueItem.Status.DONE)

    def test_agent_must_claim_before_deciding(self):
        _, _, item = self._held_item()
        with self.assertRaises(Exception):
            services.decide(self.agent, item, "publish", "")

    def test_staff_review_page_decides_with_reason(self):
        _, case, item = self._held_item()
        sign_in(self.client, self.lead)
        url = reverse("moderation:review", args=[item.pk])
        self.assertContains(self.client.get(url), "data-case-text")
        response = self.client.post(url, {"decision": "hide", "reason": ""})
        self.assertEqual(response.status_code, 400)
        self.client.post(url, {"decision": "hide", "reason": "Personal attack"})
        case.refresh_from_db()
        self.assertEqual(case.status, ModerationCase.Status.HIDDEN)

    def test_other_staff_groups_cannot_open_moderation_items(self):
        _, _, item = self._held_item()
        verifier = make_staff("verifier", {"consultant_verification": "lead"}, enrol=False)
        sign_in(self.client, verifier)
        self.assertEqual(self.client.get(reverse("moderation:review", args=[item.pk])).status_code, 403)

    # Appeals --------------------------------------------------------------
    def test_author_may_appeal_once_and_a_restore_publishes_again(self):
        obj, case, item = self._held_item()
        services.decide(self.lead, item, "hide", "Looks like an insult")
        appeal = services.appeal(case, self.owner, "It was a quote from the consultant")
        with self.assertRaises(services.ModerationError):
            services.appeal(ModerationCase.objects.get(pk=case.pk), self.owner, "again")
        appeal_item = QueueItem.objects.get(kind=queues.APPEAL)
        services.decide_appeal(self.lead, appeal_item, True, "Context shows a quote")
        case.refresh_from_db()
        self.assertEqual(case.status, ModerationCase.Status.PUBLISHED)
        self.assertEqual(Appeal.objects.get(pk=appeal.pk).status, Appeal.Status.OVERTURNED)
        self.assertEqual(STATES[obj.pk], "public")

    def test_only_the_author_can_appeal(self):
        _, case, item = self._held_item()
        services.decide(self.lead, item, "hide", "Insult")
        with self.assertRaises(Exception):
            services.appeal(case, make_user("someone"), "let me")

    def test_author_page_lists_removed_posts_with_appeal_link(self):
        _, case, item = self._held_item()
        services.decide(self.lead, item, "hide", "Insult")
        self.client.force_login(self.owner)
        response = self.client.get(reverse("moderation:mine"))
        self.assertContains(response, reverse("moderation:appeal", args=[case.pk]))

    # Reports ----------------------------------------------------------------
    def test_reporting_needs_permission_and_a_reason(self):
        obj = self.note("private message text")
        url = reverse("moderation:report", args=["findings.findingevent", obj.pk])
        self.client.force_login(make_user("outsider"))
        self.assertEqual(self.client.post(url, {"reason": "spam"}).status_code, 403)
        self.client.force_login(self.owner)
        self.client.post(url, {"reason": "Asks me to pay by bank transfer", "next": "https://evil.example/"})
        case = ModerationCase.objects.get(origin=ModerationCase.Origin.REPORTED)
        self.assertEqual(case.status, ModerationCase.Status.PUBLISHED)
        self.assertTrue(QueueItem.objects.filter(kind=queues.REPORTED).exists())

    def test_agreement_rate_tracks_ai_vs_moderator(self):
        _, _, item = self._held_item()
        services.decide(self.lead, item, "publish", "")
        _, case = self.submit("bad", {"bad": (["spam"], 0.95)})
        hidden_item = QueueItem.objects.get(kind=queues.HIDDEN)
        services.decide(self.lead, hidden_item, "delete", "Spam")
        stats = services.agreement_stats()
        self.assertEqual((stats["total"], stats["agreed"]), (1, 1))


class FlagTests(TestCase):
    @override_settings(HISN_FLAGS_ON=[])  # independent of a developer's local .env
    def test_pages_are_hidden_while_flag_is_off(self):
        user = make_user("someone")
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("moderation:mine")).status_code, 404)
