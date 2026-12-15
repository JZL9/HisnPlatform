from django.test import TestCase
from django.urls import reverse

from core.testing import add_member, make_domain, make_workspace, use_workspace
from domains.models import CheckRun
from domains.runner import execute_run
from reports.models import Report
from reports.views import create_report


class ReportTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Demo Co", is_demo=True)
        domain = make_domain(self.organization, "najd.example")
        run = CheckRun.objects.create(organization=self.organization, domain=domain)
        execute_run(run.pk)
        self.report = create_report(self.organization, self.owner, language="ar")

    def test_snapshot_is_frozen_at_creation(self):
        self.assertTrue(self.report.snapshot["open_findings"])
        self.organization.findings.update(status="resolved")
        self.report.refresh_from_db()
        self.assertTrue(self.report.snapshot["open_findings"])

    def test_viewer_sees_summary_without_technical_evidence(self):
        viewer = add_member(self.organization, "viewer", "viewer")
        use_workspace(self.client, viewer, self.organization)
        response = self.client.get(reverse("reports:detail", args=[self.report.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "spf.protection.example")
        use_workspace(self.client, self.owner, self.organization)
        self.assertContains(self.client.get(reverse("reports:detail", args=[self.report.pk])), "spf.protection.example")

    def test_pdf_download_or_clear_fallback(self):
        use_workspace(self.client, self.owner, self.organization)
        response = self.client.get(reverse("reports:pdf", args=[self.report.pk]))
        if response.status_code == 200:
            self.assertEqual(response["Content-Type"], "application/pdf")
            self.assertTrue(response.content.startswith(b"%PDF"))
        else:
            self.assertRedirects(response, reverse("reports:detail", args=[self.report.pk]), fetch_redirect_response=False)

    def test_viewer_cannot_create_reports(self):
        viewer = add_member(self.organization, "viewer2", "viewer")
        use_workspace(self.client, viewer, self.organization)
        self.assertEqual(self.client.post(reverse("reports:create")).status_code, 403)
        self.assertEqual(Report.objects.count(), 1)
