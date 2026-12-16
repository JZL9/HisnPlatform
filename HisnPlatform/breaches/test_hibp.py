from datetime import date
from unittest.mock import Mock, call, patch

import requests
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase, override_settings

from core.jobs import enqueue, run_job
from core.models import Job
from core.testing import make_domain, make_workspace

from .jobs import JOB_KIND
from .models import BreachExposure
from .providers import BreachProviderError, BreachRecord, get_provider

BASE_URL = "https://haveibeenpwned.com/api/v3"
API_KEY = "test-hibp-key"
DOMAIN = "acme.example"
CATALOG = [
    {
        "Name": "SampleDirectory",
        "Title": "Sample Directory",
        "BreachDate": "2025-01-10",
        "AddedDate": "2025-01-20T16:30:00Z",
        "DataClasses": ["Email addresses", "pAsSwOrDs", "Salted HASHes"],
    },
]


def hibp_response(status=200, payload=None, headers=None):
    response = Mock(status_code=status, headers=headers or {})
    response.json.return_value = payload
    return response


@override_settings(BREACH_PROVIDER="hibp", HIBP_API_KEY=API_KEY)
class HIBPProviderTests(SimpleTestCase):
    @patch("breaches.providers.requests.get")
    def test_search_joins_aliases_to_catalog_and_sends_key_only_for_domain(self, get):
        get.side_effect = [
            hibp_response(payload={
                "ops": ["SampleDirectory", "Reference Title"],
                "support": ["SampleDirectory"],
                "bad@alias": ["SampleDirectory"],
                "bad alias": ["SampleDirectory"],
                "x" * 65: ["SampleDirectory"],
                "": ["SampleDirectory"],
            }),
            hibp_response(payload=[*CATALOG, {**CATALOG[0], "Name": "", "Title": "Reference Title"}]),
        ]

        records = get_provider().search_domain(DOMAIN)

        expected = [
            BreachRecord(name, date(2025, 1, 10), date(2025, 1, 20), f"{alias}@{DOMAIN}",
                         CATALOG[0]["DataClasses"])
            for alias, name in (
                ("ops", "SampleDirectory"), ("ops", "Reference Title"), ("support", "SampleDirectory"),
            )
        ]
        self.assertEqual(records, expected)
        self.assertEqual(get.call_args_list, [
            call(f"{BASE_URL}/breacheddomain/{DOMAIN}",
                 headers={"hibp-api-key": API_KEY, "user-agent": "HISN-breach-check"},
                 timeout=20, allow_redirects=False),
            call(f"{BASE_URL}/breaches", headers={"user-agent": "HISN-breach-check"},
                 timeout=20, allow_redirects=False),
        ])

    @patch("breaches.providers.requests.get")
    def test_404_returns_no_breaches(self, get):
        get.return_value = hibp_response(404)
        self.assertEqual(get_provider().search_domain(DOMAIN), [])
        get.return_value.json.assert_not_called()
        get.assert_called_once()

    @patch("breaches.providers.requests.get")
    def test_unauthorized_statuses(self, get):
        for status in (401, 403):
            with self.subTest(status=status):
                get.return_value = hibp_response(status)
                with self.assertRaises(BreachProviderError) as caught:
                    get_provider().search_domain(DOMAIN)
                self.assertEqual(caught.exception.code, "not_authorized")
                get.return_value.json.assert_not_called()

    @patch("breaches.providers.requests.get")
    def test_429_includes_retry_after(self, get):
        get.return_value = hibp_response(429, headers={"Retry-After": "60"})
        with self.assertRaises(BreachProviderError) as caught:
            get_provider().search_domain(DOMAIN)
        self.assertEqual(caught.exception.code, "rate_limited")
        self.assertEqual(caught.exception.retry_after, "60")
        get.assert_called_once()

    @patch("breaches.providers.requests.get")
    def test_unexpected_http_and_network_errors_are_unavailable(self, get):
        for failure in (hibp_response(302), hibp_response(500), requests.Timeout(API_KEY)):
            with self.subTest(failure_type=type(failure).__name__):
                get.side_effect = [failure]
                with self.assertRaises(BreachProviderError) as caught:
                    get_provider().search_domain(DOMAIN)
                self.assertEqual(caught.exception.code, "unavailable")
                self.assertNotIn(API_KEY, str(caught.exception))

    @override_settings(HIBP_USER_AGENT="HISN-test")
    @patch("breaches.providers.requests.get")
    def test_unknown_breach_is_skipped(self, get):
        get.side_effect = [
            hibp_response(payload={"ops": ["UnknownBreach", "SampleDirectory"]}),
            hibp_response(payload=CATALOG),
        ]
        records = get_provider().search_domain(DOMAIN)
        self.assertEqual([record.breach_name for record in records], ["SampleDirectory"])
        self.assertEqual([request.kwargs["headers"]["user-agent"] for request in get.call_args_list],
                         ["HISN-test", "HISN-test"])

    @override_settings(HIBP_API_KEY=None)
    @patch("breaches.providers.requests.get")
    def test_missing_key_raises_at_search_time(self, get):
        provider = get_provider()
        with self.assertRaises(ImproperlyConfigured):
            provider.search_domain(DOMAIN)
        get.assert_not_called()


@override_settings(
    BREACH_PROVIDER="hibp", HIBP_API_KEY=API_KEY, HISN_FLAGS_ON=["brandwatch"],
    HISN_FLAGS_OFF=[], JOBS_RUN_INLINE=False,
)
class HIBPBreachJobTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.workspace, _ = make_workspace()
        cls.domain = make_domain(cls.workspace, DOMAIN)

    @patch("breaches.providers.requests.get")
    def test_password_and_hash_data_classes_are_dropped(self, get):
        get.side_effect = [
            hibp_response(payload={"ops": ["SampleDirectory"]}),
            hibp_response(payload=CATALOG),
        ]
        job = run_job(enqueue(JOB_KIND, self.workspace).pk)
        self.assertEqual(job.status, Job.Status.DONE)
        exposure = BreachExposure.objects.get(email=f"ops@{DOMAIN}")
        self.assertEqual(exposure.data_classes, ["Email addresses"])

    @patch("breaches.providers.requests.get")
    def test_error_on_one_domain_does_not_stop_the_next(self, get):
        second = make_domain(self.workspace, "shop.example")
        get.side_effect = [
            hibp_response(401, payload={"message": API_KEY}),
            hibp_response(payload={"support": ["SampleDirectory"]}),
            hibp_response(payload=CATALOG),
        ]
        with self.assertLogs("breaches.jobs", level="WARNING") as logs:
            job = run_job(enqueue(JOB_KIND, self.workspace).pk)

        self.assertEqual(job.status, Job.Status.DONE)
        self.assertEqual(job.attempts, 1)
        self.assertEqual(get.call_args_list[0].args, (f"{BASE_URL}/breacheddomain/{self.domain.name}",))
        self.assertEqual(get.call_args_list[1].args, (f"{BASE_URL}/breacheddomain/{second.name}",))
        self.assertIn("not_authorized", logs.output[0])
        self.assertNotIn(API_KEY, logs.output[0])
        self.assertEqual(BreachExposure.objects.get().email, f"support@{second.name}")


class DemoProviderTests(TestCase):
    @override_settings(BREACH_PROVIDER="hibp", HIBP_API_KEY="")
    def test_demo_workspaces_always_use_the_mock(self):
        from types import SimpleNamespace

        from .providers import HIBPBreachProvider, MockBreachProvider, get_provider

        self.assertIsInstance(get_provider(SimpleNamespace(is_demo=True)), MockBreachProvider)
        self.assertIsInstance(get_provider(SimpleNamespace(is_demo=False)), HIBPBreachProvider)
