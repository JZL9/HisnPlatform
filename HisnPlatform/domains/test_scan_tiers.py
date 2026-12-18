"""Quick scans without proof, ownership by DNS or file, and pentest only with the DNS proof."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import mock

from django.db import connections
from django.test import TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.urls import reverse

from core.jobs import run_job
from core.models import Job
from core.testing import add_member, make_domain, make_workspace, use_workspace
from domains.checks import netguard, passed
from domains.models import CheckRun, Domain
from domains.runner import NEEDS_OWNERSHIP, execute_run, live_results
from domains.services import CheckRefused, request_check
from domains.verification import VerificationError, has_verification_file
from organizations.models import Role
from pentest.scope import hosts_are_verified


class QuickScanTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace()
        self.domain = make_domain(self.organization, verified=False)

    def collectors(self):
        answers = {"email_results": [], "web_results": [], "check_dnssec": passed("dns.dnssec"),
                   "check_caa": passed("dns.caa"), "check_domain_expiry": passed("domain.expiry")}
        patches = [mock.patch(f"domains.runner.{name}", return_value=value) for name, value in answers.items()]
        surface = mock.patch("domains.runner.surface_results",
                             return_value=[passed("web.exposure"), passed("web.security_txt")])
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)
        started = surface.start()
        self.addCleanup(surface.stop)
        return started

    def test_quick_scan_never_probes_private_files(self):
        surface = self.collectors()
        results, _partial = live_results(self.domain, quick=True)
        self.assertEqual(surface.call_args.kwargs, {"include_exposure": False})
        exposure = next(result for result in results if result.control in NEEDS_OWNERSHIP)
        self.assertEqual((exposure.result, exposure.reason), ("not_applicable", "needs_ownership"))

    def test_quick_scan_of_an_unverified_domain_completes(self):
        self.collectors()
        run, _created = request_check(self.domain, self.owner)
        execute_run(run.pk)
        run.refresh_from_db()
        self.assertEqual(run.status, CheckRun.Status.COMPLETE)

    def test_quick_scan_records_findings_but_sends_no_alerts(self):
        self.collectors()
        from domains.checks import failed
        with mock.patch("domains.runner.check_dnssec", return_value=failed("dns.dnssec", "high")), \
                mock.patch("findings.services._send") as send:
            run, _created = request_check(self.domain, self.owner)
            execute_run(run.pk)
        send.assert_not_called()
        self.assertTrue(self.domain.findings.filter(control="dns.dnssec").exists())

    def test_a_verified_domain_still_runs_every_check(self):
        surface = self.collectors()
        self.domain.mark_verified()
        self.domain.save()
        live_results(self.domain)
        self.assertEqual(surface.call_args.kwargs, {"include_exposure": True})


def _response(status=200, body=b""):
    return {"status": status, "body": body, "headers": {}, "cookies": [], "certificate": None,
            "tls_version": None, "address": "93.184.216.34"}


class VerificationFileTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace()
        self.domain = make_domain(self.organization, verified=False)

    def read(self, **response):
        with mock.patch("domains.checks.netguard.fetch", return_value=_response(**response)) as fetch:
            found = has_verification_file(self.domain)
        return found, fetch

    def test_the_token_on_the_first_line_proves_access(self):
        found, fetch = self.read(body=(self.domain.verification_token + "\n").encode())
        self.assertTrue(found)
        self.assertEqual(fetch.call_args.args, (self.domain.name, "https", "/.well-known/hisn-verify.txt"))
        self.assertEqual(fetch.call_args.kwargs, {"max_body": 512})

    def test_wrong_token_missing_file_or_redirect_is_no(self):
        self.assertFalse(self.read(body=b"hisn-verify-someone-else")[0])
        self.assertFalse(self.read(status=404)[0])
        self.assertFalse(self.read(status=301)[0])

    def test_an_unreachable_site_is_not_an_answer(self):
        with mock.patch("domains.checks.netguard.fetch", side_effect=netguard.TargetUnavailable("connect")):
            with self.assertRaises(VerificationError):
                has_verification_file(self.domain)


class QuickScanPlanLimitTests(TestCase):
    """Quick scans of unverified domains per workspace per day: Free 1, Essential 5, Business no limit."""

    def scan_new_domains(self, plan, count):
        organization, owner = make_workspace(name=f"Plan {plan}", plan=plan)
        refused = 0
        for index in range(count):
            domain = make_domain(organization, name=f"site{index}.example", verified=False)
            try:
                run, _created = request_check(domain, owner)
            except CheckRefused as error:
                self.assertEqual(error.code, "quick_limit")
                refused += 1
                continue
            run.status = CheckRun.Status.COMPLETE
            run.save(update_fields=["status"])
        return count - refused

    def test_free_gets_one_quick_scan_a_day(self):
        self.assertEqual(self.scan_new_domains("free", 3), 1)

    def test_essential_gets_five(self):
        self.assertEqual(self.scan_new_domains("essential", 7), 5)

    def test_business_has_no_daily_limit(self):
        self.assertEqual(self.scan_new_domains("business", 8), 8)

    def test_business_still_waits_two_minutes_on_the_same_domain(self):
        organization, owner = make_workspace(name="Busy", plan="business")
        domain = make_domain(organization, name="busy.example", verified=False)
        run, _created = request_check(domain, owner)
        run.status = CheckRun.Status.COMPLETE
        run.save(update_fields=["status"])
        with self.assertRaises(CheckRefused) as refused:
            request_check(domain, owner)
        self.assertEqual(refused.exception.code, "cooldown")


class ConcurrentQuickScanTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_concurrent_reservations_obey_the_workspace_quota(self):
        organization, owner = make_workspace(plan="free")
        domains = [make_domain(organization, name=f"site{index}.example", verified=False) for index in range(2)]
        ready = Barrier(len(domains))

        def reserve(domain):
            try:
                ready.wait(timeout=10)
                request_check(domain, owner)
            except CheckRefused as error:
                return error.code
            finally:
                connections.close_all()
            return "created"

        with mock.patch("domains.services.enqueue"), ThreadPoolExecutor(max_workers=2) as workers:
            self.assertCountEqual(workers.map(reserve, domains), ["created", "quick_limit"])
        self.assertEqual(CheckRun.objects.filter(organization=organization, trigger="quick").count(), 1)


@override_settings(LANGUAGE_CODE="en")
class VerifyByMethodTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace(plan="business")
        self.domain = make_domain(self.organization, verified=False)
        use_workspace(self.client, self.owner, self.organization)

    def test_file_proof_verifies_for_monitoring_but_not_pentest(self):
        with mock.patch("domains.verification.has_verification_file", return_value=True), \
                mock.patch("domains.verification.has_verification_record") as dns:
            self.client.post(reverse("domains:verify", args=[self.domain.pk]), {"method": "file"})
        dns.assert_not_called()
        self.domain.refresh_from_db()
        self.assertEqual((self.domain.status, self.domain.verification_method), ("verified", "file"))
        self.assertTrue(self.domain.can_be_checked)
        self.assertFalse(hosts_are_verified(self.organization.pk, [self.domain.name]))

    def test_dns_proof_unlocks_pentest(self):
        with mock.patch("domains.verification.has_verification_record", return_value=True):
            self.client.post(reverse("domains:verify", args=[self.domain.pk]), {"method": "dns"})
        self.domain.refresh_from_db()
        self.assertEqual(self.domain.verification_method, "dns")
        self.assertTrue(hosts_are_verified(self.organization.pk, [self.domain.name]))

    def test_dns_proof_can_replace_file_proof_without_restarting_monitoring(self):
        self.domain.mark_verified(Domain.Method.FILE)
        self.domain.save()
        page = self.client.get(reverse("domains:detail", args=[self.domain.pk]))
        self.assertContains(page, 'name="method" value="dns"')
        self.assertNotContains(page, 'name="method" value="file"')

        url = reverse("domains:verify", args=[self.domain.pk])
        with mock.patch("domains.verification.has_verification_record", return_value=False):
            self.client.post(url, {"method": "dns"})
        self.domain.refresh_from_db()
        self.assertEqual(self.domain.verification_method, Domain.Method.FILE)
        self.assertTrue(self.domain.can_be_checked)

        with mock.patch("domains.verification.has_verification_record", return_value=True), \
                mock.patch("domains.views.request_check") as request_check:
            self.client.post(url, {"method": "dns"})
        request_check.assert_not_called()
        self.domain.refresh_from_db()
        self.assertTrue(self.domain.proven_by_dns)
        self.assertTrue(self.domain.can_be_checked)

    def test_weekly_recheck_uses_the_same_proof(self):
        self.domain.mark_verified(Domain.Method.FILE)
        self.domain.save()
        with mock.patch("domains.verification.has_verification_file", return_value=False), \
                mock.patch("domains.verification.has_verification_record", return_value=True):
            from core.jobs import enqueue
            job = enqueue("revalidate_domain", self.organization, {"domain": self.domain.pk})
            run_job(job.pk if hasattr(job, "pk") else Job.objects.latest("pk").pk)
        self.domain.refresh_from_db()
        self.assertEqual(self.domain.status, Domain.Status.LAPSED)

    def test_the_file_downloads_with_the_token(self):
        response = self.client.get(reverse("domains:verification_file", args=[self.domain.pk]))
        self.assertEqual(response.content.decode().strip(), self.domain.verification_token)
        self.assertIn("hisn-verify.txt", response["Content-Disposition"])

    def test_a_viewer_cannot_download_the_file(self):
        viewer = add_member(self.organization, "tier-viewer", Role.VIEWER)
        use_workspace(self.client, viewer, self.organization)
        response = self.client.get(reverse("domains:verification_file", args=[self.domain.pk]))
        self.assertNotEqual(response.status_code, 200)

    def test_unverified_page_offers_a_quick_scan_and_both_proofs(self):
        page = self.client.get(reverse("domains:detail", args=[self.domain.pk]))
        self.assertContains(page, "Quick scan")
        self.assertContains(page, 'name="method" value="dns"')
        self.assertContains(page, 'name="method" value="file"')


class AdminRecheckByMethodTests(TestCase):
    def test_admin_recheck_keeps_a_file_verified_domain_on_its_file(self):
        from django.contrib.auth import get_user_model

        organization, _owner = make_workspace(name="Files")
        domain = make_domain(organization, name="files.example", verified=False)
        domain.mark_verified(Domain.Method.FILE)
        domain.save()
        admin = get_user_model().objects.create_superuser("root2", "root2@example.com", "Long-Enough-Pass-2026!")
        self.client.force_login(admin)
        with mock.patch("domains.verification.has_verification_file", return_value=True) as by_file, \
                mock.patch("domains.verification.has_verification_record", return_value=False):
            self.client.post(reverse("admin:domains_domain_changelist"),
                             {"action": "recheck_ownership", "_selected_action": [domain.pk]})
        domain.refresh_from_db()
        by_file.assert_called_once()
        self.assertEqual((domain.status, domain.verification_method), ("verified", "file"))
