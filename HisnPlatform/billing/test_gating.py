from django.http import HttpResponse
from django.template import Context, Template
from django.test import RequestFactory, SimpleTestCase, TestCase

from billing.decorators import feature_required
from billing.entitlements import FEATURES, UnknownFeature, has_feature
from core.testing import make_workspace

# Master-prompt section 8 (D8 default). F0-PG1.
EXPECTED = {
    "scan_ai_report": (True, True, True),
    "pentest_addon": (False, False, True),
    "mail_monitor": (False, True, True),
    "mail_flag": (False, True, True),
    "mail_quarantine": (False, False, True),
    "mail_block": (False, False, True),
    "awareness": (False, False, True),
    "lookalike": (False, True, True),
    "report_phish": (False, True, True),
    "breach": (False, False, True),
    "marketplace_tickets": (True, True, True),
    "extension_custom": (False, False, True),
}


class PlanMatrixTests(TestCase):
    def test_section_8_matrix(self):
        for plan_index, plan in enumerate(("free", "essential", "business")):
            organization, _ = make_workspace(f"Org {plan}", plan=plan)
            for feature, expected in EXPECTED.items():
                with self.subTest(plan=plan, feature=feature):
                    self.assertIs(has_feature(organization, feature), expected[plan_index])

    def test_demo_workspace_gets_business(self):
        organization, _ = make_workspace("Demo", plan="free", is_demo=True)
        self.assertTrue(has_feature(organization, "mail_quarantine"))

    def test_existing_features_unchanged(self):
        self.assertFalse(FEATURES["free"]["daily_checks"])
        self.assertTrue(FEATURES["business"]["telegram"])


class FeatureRequiredTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

        @feature_required("mail_quarantine")
        def view(request):
            return HttpResponse("ok")

        self.view = view

    def _request(self, organization, htmx=False):
        headers = {"HX-Request": "true"} if htmx else {}
        request = self.factory.get("/x/", headers=headers)
        request.organization = organization
        request.user = organization.created_by
        return request

    def test_refused_for_plan_without_feature(self):
        organization, _ = make_workspace("Small", plan="essential")
        response = self.view(self._request(organization))
        self.assertEqual(response.status_code, 403)
        self.assertNotIn(b"modal", response.content)

    def test_htmx_gets_inline_hint(self):
        organization, _ = make_workspace("Small", plan="free")
        response = self.view(self._request(organization, htmx=True))
        self.assertEqual(response.status_code, 403)
        self.assertIn(b"data-locked-feature", response.content)

    def test_allowed_for_plan_with_feature(self):
        organization, _ = make_workspace("Big", plan="business")
        self.assertEqual(self.view(self._request(organization)).content, b"ok")

    def test_no_workspace_is_refused(self):
        request = self.factory.get("/x/")
        request.organization = None
        self.assertEqual(self.view(request).status_code, 403)


class FeatureNameTests(SimpleTestCase):
    def test_unknown_feature_is_a_programming_error(self):
        with self.assertRaises(UnknownFeature):
            feature_required("mail_quarantien")

    def test_template_tag_rejects_unknown_feature(self):
        with self.assertRaises(UnknownFeature):
            Template('{% load hisn %}{% has_feature "nope" as x %}').render(Context({}))
