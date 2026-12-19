import io
import json
import zipfile
from datetime import timedelta

from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from billing.models import Subscription
from brandwatch.models import Lookalike
from core.testing import add_member, make_domain, make_workspace, use_workspace
from organizations.models import AuditEvent, Role
from staff.tests.helpers import TEST_KEY

from .forms import WarningSettingsForm
from .models import ExtensionDevice, WarningSettings
from .risk import rate


class RiskTests(SimpleTestCase):
    def level(self, url, **kwargs):
        return rate(url, **kwargs).level

    def test_levels(self):
        own = ["najd-trading.example"]
        self.assertEqual(self.level("https://www.najd-trading.example", company_domains=own), "safe")
        self.assertEqual(self.level("https://wikipedia.org"), "safe")
        self.assertEqual(self.level("http://example.org"), "caution")
        self.assertEqual(self.level("https://bit.ly"), "caution")
        self.assertEqual(self.level("https://185.12.4.9"), "warning")
        self.assertEqual(self.level("https://xn--pypal-4ve.com"), "danger")  # Punycode plus brand name.
        self.assertEqual(self.level("https://najd-tradlng.example", company_domains=own), "danger")
        self.assertEqual(self.level("https://alrajhi-verify.top"), "danger")
        self.assertEqual(self.level("https://alrajhibank.com.sa"), "safe")
        self.assertEqual(self.level("http://secure-login-update.example"), "warning")
        self.assertEqual(self.level("https://shop.example", watched={"shop.example"}), "danger")

    def test_international_address_is_not_blamed_on_the_company(self):
        verdict = rate("https://xn--pypal-4ve.com", company_domains=["najd-trading.example"])
        self.assertEqual([r["code"] for r in verdict.reasons], ["punycode", "brand_lookalike"])
        own = rate("https://xn--najd-trding-4ij.example", company_domains=["najd-trading.example"])
        self.assertIn("own_lookalike", [r["code"] for r in own.reasons])

    def test_only_web_addresses(self):
        self.assertIsNone(rate("javascript:alert(1)"))
        self.assertIsNone(rate("chrome://settings"))

    def test_trusted_sites_and_their_subdomains_are_never_warned(self):
        trusted = ["185.12.4.9", "partner-portal.example"]
        self.assertEqual(self.level("https://185.12.4.9", trusted=trusted), "safe")
        verdict = rate("http://login.partner-portal.example", trusted=trusted)
        self.assertEqual((verdict.level, [r["code"] for r in verdict.reasons]), ("safe", ["trusted"]))
        tricked = rate("https://partner-portal.example.evil.top", trusted=trusted)
        self.assertNotIn("trusted", [r["code"] for r in tricked.reasons])
        neighbour = rate("https://notpartner-portal.example", trusted=trusted)  # Only the same name or its subdomains.
        self.assertNotIn("trusted", [r["code"] for r in neighbour.reasons])


class WarningSettingsFormTests(SimpleTestCase):
    def form(self, **data):
        base = {"accent_color": "#0B6B50", "message": "", "report_contact": "", "trusted_sites": ""}
        return WarningSettingsForm({**base, **data})

    def test_valid_settings_are_cleaned(self):
        form = self.form(message="  Call   IT \n first ", report_contact="it@najd-trading.example", block_dangerous="on",
                         trusted_sites="https://Intranet.Najd.example/home\n*.partner.example, intranet.najd.example\nمثال.السعودية")
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["accent_color"], "#0b6b50")
        self.assertEqual(form.cleaned_data["message"], "Call IT first")
        self.assertTrue(form.cleaned_data["block_dangerous"])
        self.assertEqual(form.cleaned_data["trusted_sites"].split("\n"),
                         ["intranet.najd.example", "partner.example", "xn--mgbh0fb.xn--mgberp4a5d4ar"])
        self.assertTrue(self.form(report_contact="https://help.najd.example/report").is_valid())

    def test_bad_values_are_refused(self):
        self.assertIn("accent_color", self.form(accent_color="red").errors)
        for contact in ["http://help.example", "javascript:alert(1)", "not an address"]:
            self.assertIn("report_contact", self.form(report_contact=contact).errors, contact)
        self.assertIn("localhost", str(self.form(trusted_sites="localhost\nok.example").errors["trusted_sites"]))
        many = "\n".join(f"site{number}.example" for number in range(101))
        self.assertIn("trusted_sites", self.form(trusted_sites=many).errors)
        self.assertIn("message", self.form(message="x" * 281).errors)


@override_settings(HISN_FLAGS_ON=["extension"], HISN_FLAGS_OFF=[], CREDENTIALS_ENCRYPTION_KEY=TEST_KEY, LANGUAGE_CODE="en")
class ExtensionTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Najd", plan="essential")
        make_domain(self.organization, "najd-trading.example")
        self.subscription = Subscription.objects.create(
            organization=self.organization, plan_code="essential", provider_id="sub_1", status="active",
            current_period_end=timezone.now() + timedelta(days=20))
        use_workspace(self.client, self.owner, self.organization)
        page = self.client.get(reverse("extension:index"))
        self.key = page.context["key"]

    def api(self, name, token=None, **body):
        headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
        response = self.client.post(f"/api/extension/{name}/", json.dumps(body), content_type="application/json", **headers)
        return response.status_code, response.json()

    def activate(self, device="device-0001", key=None):
        return self.api("activate", key=key or self.key, device_id=device, label="Sara's laptop")

    def test_activation_check_and_expiry_follow_the_subscription(self):
        status, data = self.activate()
        self.assertEqual(status, 200)
        token = data["token"]
        device = ExtensionDevice.objects.get()
        self.assertNotEqual(device.token_hash, token)
        self.assertEqual(device.expires_at, self.subscription.current_period_end + timedelta(days=3))
        status, verdict = self.api("check", token, url="https://najd-tradlng.example/login?user=sara")
        self.assertEqual((status, verdict["level"], verdict["host"]), (200, "danger", "najd-tradlng.example"))
        self.assertIn("imitates your company", verdict["reasons"][0]["text"])
        status, verdict = self.api("check", token, url="https://najd-trading.example/")
        self.assertEqual(verdict["level"], "safe")
        # The subscription ends: the workspace falls back to Free, which has no seats.
        self.subscription.status = "canceled"
        self.subscription.save()
        self.organization.plan_code = "free"
        self.organization.save()
        status, data = self.api("status", token)
        self.assertEqual((status, data["active"], data["error"]), (403, False, "subscription_ended"))

    def test_wrong_key_and_seat_limit(self):
        self.assertEqual(self.activate(key="HISN-WRONG")[0], 401)
        for number in range(10):
            cache.clear()  # Activation is limited to 10 tries a minute per address.
            self.assertEqual(self.activate(f"device-{number:04d}")[0], 200)
        status, data = self.activate("device-9999")
        self.assertEqual((status, data["error"]), (403, "no_seats"))
        self.assertEqual(self.activate("device-0003")[0], 200)  # Re-activating the same browser uses no new seat.
        self.assertEqual(ExtensionDevice.objects.filter(revoked_at=None).count(), 10)

    def test_essential_gets_the_standard_warning_and_an_upgrade_prompt(self):
        status, data = self.activate()
        self.assertEqual(data["policy"], {"version": "standard", "sample_domain": "najd-trading.example"})
        page = self.client.get(reverse("extension:index"))
        self.assertContains(page, "Customize the warning")
        self.assertContains(page, "On the Business plan")
        self.assertNotContains(page, 'name="trusted_sites"')
        response = self.client.post(reverse("extension:customize"), {"accent_color": "#123456", "trusted_sites": "x.example"})
        self.assertRedirects(response, reverse("extension:index"))
        self.assertFalse(WarningSettings.objects.exists())

    def test_owner_removes_a_device_and_rotates_the_key(self):
        _status, data = self.activate()
        device = ExtensionDevice.objects.get()
        self.client.post(reverse("extension:remove", args=[device.pk]))
        self.assertEqual(self.api("check", data["token"], url="https://example.org")[1]["error"], "revoked")
        self.client.post(reverse("extension:rotate"))
        self.assertEqual(self.activate("device-0002")[0], 401)
        analyst = add_member(self.organization, "ext-analyst", Role.ANALYST)
        use_workspace(self.client, analyst, self.organization)
        self.assertEqual(self.client.post(reverse("extension:rotate")).status_code, 403)
        self.assertContains(self.client.get(reverse("extension:index")), "data-extension-key")

    def test_watched_lookalike_and_arabic_reasons(self):
        Lookalike.objects.create(organization=self.organization, source=self.organization.domains.get(),
                                 name="najd-store.example", has_address=True)
        _status, data = self.activate()
        _status, verdict = self.api("check", data["token"], url="https://najd-store.example", lang="ar-SA")
        self.assertEqual(verdict["level"], "danger")
        self.assertNotIn("watching", verdict["reasons"][0]["text"])

    def test_free_plan_has_no_seats(self):
        self.organization.plan_code = "free"
        self.organization.save()
        self.subscription.delete()
        page = self.client.get(reverse("extension:index"))
        self.assertIsNone(page.context["key"])
        self.assertContains(page, "included in the Essential and Business plans")

    def test_download_is_pointed_at_this_server(self):
        response = self.client.get(reverse("extension:download"))
        archive = zipfile.ZipFile(io.BytesIO(response.content))
        manifest = json.loads(archive.read("manifest.json"))
        self.assertEqual(manifest["host_permissions"], ["http://testserver/*"])
        self.assertIn('"http://testserver"', archive.read("config.js").decode())
        self.assertIn("icons/128.png", archive.namelist())

    @override_settings(DEBUG=True, EXTENSION_CHROME_STORE_URL="", EXTENSION_EDGE_STORE_URL="")
    def test_workspace_offers_local_setup_without_a_download(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "manifest.json").write_text("{}", encoding="utf-8")
            with override_settings(EXTENSION_LOCAL_PATH=folder):
                page = self.client.get(reverse("extension:index"), HTTP_USER_AGENT="Edg/140.0")
                self.assertContains(page, "Add to browser")
                self.assertContains(page, "edge://extensions")
                self.assertContains(page, str(Path(folder).resolve()))
                self.assertNotContains(page, f'href="{reverse("extension:download")}"')
                remote_page = self.client.get(reverse("extension:index"), REMOTE_ADDR="192.0.2.1")
                self.assertNotContains(remote_page, str(Path(folder).resolve()))

    def test_api_works_without_cookies_or_csrf(self):
        from django.test import Client

        client = Client(enforce_csrf_checks=True)
        response = client.post("/api/extension/activate/", json.dumps({"key": self.key, "device_id": "device-0001"}),
                               content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(client.get("/api/extension/status/").status_code, 405)

    @override_settings(HISN_FLAGS_ON=[])
    def test_flag_off_hides_everything(self):
        self.assertEqual(self.client.get(reverse("extension:index")).status_code, 404)
        self.assertEqual(self.client.post("/api/extension/check/", "{}", content_type="application/json").status_code, 404)


@override_settings(HISN_FLAGS_ON=["extension"], HISN_FLAGS_OFF=[], CREDENTIALS_ENCRYPTION_KEY=TEST_KEY, LANGUAGE_CODE="en",
                   EXTENSION_CHROME_STORE_URL="https://chromewebstore.google.com/detail/hisn/abc",
                   EXTENSION_EDGE_STORE_URL="https://microsoftedge.microsoft.com/addons/detail/hisn/xyz")
class StoreInstallTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Najd", plan="business")
        use_workspace(self.client, self.owner, self.organization)

    def test_one_click_button_matches_the_browser(self):
        chrome = self.client.get(reverse("extension:index"), HTTP_USER_AGENT="Mozilla/5.0 Chrome/140.0 Safari/537.36")
        self.assertContains(chrome, "Add to Chrome")
        self.assertContains(chrome, "chromewebstore.google.com/detail/hisn/abc")
        edge = self.client.get(reverse("extension:index"), HTTP_USER_AGENT="Mozilla/5.0 Chrome/140.0 Edg/140.0")
        self.assertContains(edge, "Add to Edge")
        self.assertContains(edge, "data-extension-status")

    def test_store_package_has_manifest_at_root_and_auto_connect(self):
        import tempfile
        from pathlib import Path

        from django.core.management import call_command
        from django.core.management.base import CommandError

        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "pkg.zip"
            call_command("build_extension", origin="https://app.hisn.example", out=str(out), stdout=io.StringIO())
            manifest = json.loads(zipfile.ZipFile(out).read("manifest.json"))
        self.assertEqual(manifest["host_permissions"], ["https://app.hisn.example/*"])
        self.assertIn({"matches": ["https://app.hisn.example/app/extension/*"], "js": ["connect.js"],
                       "run_at": "document_idle"}, manifest["content_scripts"])
        with self.assertRaises(CommandError):
            call_command("build_extension", origin="http://insecure.example", out="unused.zip")


@override_settings(DEBUG=True, HISN_ENV="local", ALLOWED_HOSTS=["localhost", "paypal-login.localhost"])
class LocalTestSiteTests(SimpleTestCase):
    def test_local_test_sites_open_without_a_workspace_session(self):
        url = reverse("extension:test_site")
        company = self.client.get(url, {"case": "demo-domain"}, HTTP_HOST="localhost")
        self.assertContains(company, "najd-trading.example")
        lookalike = self.client.get(url, HTTP_HOST="paypal-login.localhost")
        self.assertContains(lookalike, "paypal-login.localhost")

        self.assertEqual(self.client.get(url, HTTP_HOST="localhost", REMOTE_ADDR="192.0.2.1").status_code, 404)
        with override_settings(DEBUG=False):
            self.assertEqual(self.client.get(url, HTTP_HOST="localhost").status_code, 404)


class CrxBuildTests(SimpleTestCase):
    def test_crx_contains_a_signed_archive_and_reuses_its_key(self):
        import struct
        import tempfile
        from hashlib import sha256
        from pathlib import Path

        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding
        from django.core.management import call_command

        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "guard.crx"
            call_command("build_extension", origin="http://localhost:8000", out=str(out), stdout=io.StringIO())
            private_key = out.with_suffix(".pem").read_bytes()
            call_command("build_extension", origin="http://localhost:8000", out=str(out), stdout=io.StringIO())
            self.assertEqual(out.with_suffix(".pem").read_bytes(), private_key)
            contents = out.read_bytes()

        magic, version, header_size = struct.unpack_from("<4sII", contents)
        self.assertEqual((magic, version), (b"Cr24", 3))
        header = contents[12:12 + header_size]
        archive = contents[12 + header_size:]
        public = serialization.load_pem_private_key(private_key, password=None).public_key()
        public_der = public.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        self.assertIn(public_der, header)
        signed_data = header[-18:]
        self.assertEqual(signed_data, b"\x0a\x10" + sha256(public_der).digest()[:16])
        signature_end = len(header) - 22  # Field 10000's three-byte tag, length, and 18-byte message.
        signature = header[signature_end - public.key_size // 8:signature_end]
        public.verify(
            signature, b"CRX3 SignedData\0" + struct.pack("<I", len(signed_data)) + signed_data + archive,
            padding.PKCS1v15(), hashes.SHA256(),
        )
        with zipfile.ZipFile(io.BytesIO(archive)) as package:
            manifest = json.loads(package.read("manifest.json"))
            self.assertEqual(manifest["host_permissions"], ["http://localhost:8000/*"])
            self.assertIsNone(package.testzip())


@override_settings(HISN_FLAGS_ON=["extension"], HISN_FLAGS_OFF=[], CREDENTIALS_ENCRYPTION_KEY=TEST_KEY, LANGUAGE_CODE="en")
class WarningCustomizationTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Najd Trading", plan="business")
        make_domain(self.organization, "najd-trading.example")
        Subscription.objects.create(organization=self.organization, plan_code="business", provider_id="sub_2",
                                    status="active", current_period_end=timezone.now() + timedelta(days=20))
        use_workspace(self.client, self.owner, self.organization)
        self.key = self.client.get(reverse("extension:index")).context["key"]

    def api(self, name, token=None, **body):
        headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
        response = self.client.post(f"/api/extension/{name}/", json.dumps(body), content_type="application/json", **headers)
        return response.json()

    def save(self, **data):
        base = {"accent_color": "#c98a1b", "message": "Call IT on 1234.", "report_contact": "it@najd-trading.example",
                "block_dangerous": "on", "trusted_sites": "185.12.4.9"}
        return self.client.post(reverse("extension:customize"), {**base, **data})

    def test_saved_settings_reach_the_extension(self):
        token = self.api("activate", key=self.key, device_id="device-0001")["token"]
        before = self.api("status", token)["policy"]
        self.assertEqual(before, {"version": "custom", "sample_domain": "najd-trading.example", "company": "Najd Trading"})
        self.assertEqual(self.api("check", token, url="https://185.12.4.9")["level"], "warning")

        response = self.save()
        self.assertRedirects(response, reverse("extension:index") + "#customize", fetch_redirect_response=False)
        saved = WarningSettings.objects.get()
        self.assertEqual(saved.updated_by, self.owner)
        self.assertTrue(AuditEvent.objects.filter(organization=self.organization, action="extension.warning_updated").exists())

        verdict = self.api("check", token, url="https://185.12.4.9")
        self.assertEqual((verdict["level"], verdict["reasons"][0]["code"]), ("safe", "trusted"))
        policy = verdict["policy"]
        self.assertTrue(policy["version"].startswith("custom-"))
        self.assertEqual(policy["accent"], "#c98a1b")
        self.assertEqual(policy["message"], "Call IT on 1234.")
        self.assertEqual(policy["report"], {"kind": "email", "address": "it@najd-trading.example"})
        self.assertTrue(policy["block_dangerous"])

        self.save(report_contact="https://help.najd-trading.example/report", block_dangerous="")
        policy = self.api("status", token)["policy"]
        self.assertEqual(policy["report"], {"kind": "url", "address": "https://help.najd-trading.example/report"})
        self.assertFalse(policy["block_dangerous"])

    def test_page_shows_the_form_and_errors_keep_what_was_typed(self):
        page = self.client.get(reverse("extension:index"))
        self.assertContains(page, 'name="trusted_sites"')
        self.assertContains(page, 'value="#0b6b50"')  # The HISN colour until the owner picks one.
        response = self.save(report_contact="http://help.example", message="Keep this text")
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, "Keep this text", status_code=400)
        self.assertContains(response, "starts with https://", status_code=400)
        self.assertFalse(WarningSettings.objects.exists())

    def test_only_owners_customize(self):
        analyst = add_member(self.organization, "ext-analyst-2", Role.ANALYST)
        use_workspace(self.client, analyst, self.organization)
        self.assertNotContains(self.client.get(reverse("extension:index")), "Customize the warning")
        self.assertEqual(self.save().status_code, 403)
        self.assertFalse(WarningSettings.objects.exists())

    def test_settings_stop_applying_when_the_plan_drops(self):
        self.save()
        self.organization.plan_code = "essential"
        self.organization.save()
        token = self.api("activate", key=self.key, device_id="device-0001")["token"]
        verdict = self.api("check", token, url="https://185.12.4.9")
        self.assertEqual(verdict["level"], "warning")
        self.assertEqual(verdict["policy"]["version"], "standard")


@override_settings(HISN_FLAGS_ON=["extension"], HISN_FLAGS_OFF=[], CREDENTIALS_ENCRYPTION_KEY=TEST_KEY, LANGUAGE_CODE="en",
                   EXTENSION_CHROME_STORE_URL="", EXTENSION_EDGE_STORE_URL="")
class DemoInstallTests(TestCase):
    def setUp(self):
        self.organization, self.owner = make_workspace("Nakheel", plan="business", is_demo=True)
        use_workspace(self.client, self.owner, self.organization)

    def test_demo_page_has_the_one_click_install(self):
        page = self.client.get(reverse("extension:index"))
        self.assertContains(page, 'data-install-panel data-state="idle"')
        self.assertContains(page, "data-extension-install")
        self.assertContains(page, "js/extension-install.js")
        self.assertContains(page, "data-extension-key")

    def test_a_fresh_demo_browser_takes_the_oldest_seat(self):
        from extension import services

        key = self.client.get(reverse("extension:index")).context["key"]
        seats = services.seats_for(self.organization)
        for number in range(seats):
            cache.clear()
            self.client.post("/api/extension/activate/", json.dumps({"key": key, "device_id": f"device-{number:04d}"}),
                             content_type="application/json")
        ExtensionDevice.objects.filter(device_id="device-0000").update(last_seen_at=timezone.now() - timedelta(days=9))
        cache.clear()
        response = self.client.post("/api/extension/activate/", json.dumps({"key": key, "device_id": "device-new1"}),
                                    content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(ExtensionDevice.objects.get(device_id="device-0000").revoked_at)
        self.assertEqual(ExtensionDevice.objects.filter(revoked_at=None).count(), seats)
