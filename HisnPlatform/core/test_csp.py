import re
from pathlib import Path

from django.conf import settings
from django.test import TestCase
from django.urls import reverse


class ContentSecurityPolicyTests(TestCase):
    def test_policy_header_is_sent(self):
        header = self.client.get(reverse("core:pricing"))["Content-Security-Policy"]
        for part in ("default-src 'self'", "script-src 'self' https://cdn.jsdelivr.net", "frame-ancestors 'none'",
                     "object-src 'none'", "https://checkout.moyasar.com"):
            self.assertIn(part, header)
        self.assertNotIn("unsafe-inline", header)

    def test_browser_templates_have_no_inline_script_style_or_handlers(self):
        root = Path(settings.BASE_DIR) / "templates"
        server_only = {"reports/pdf.html"}  # rendered by WeasyPrint on the server
        problems = []
        for path in root.rglob("*.html"):
            rel = path.relative_to(root).as_posix()
            if rel in server_only:
                continue
            text = path.read_text(encoding="utf-8")
            if re.search(r"<script(?![^>]*\bsrc=)[^>]*>", text) or "<style" in text \
                    or re.search(r'\sstyle="', text) or re.search(r"\son[a-z]+=\"", text) or "javascript:" in text:
                problems.append(rel)
        self.assertEqual(problems, [])
