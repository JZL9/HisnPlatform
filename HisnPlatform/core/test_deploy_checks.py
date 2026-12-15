from django.test import TestCase, override_settings

from core.checks import hisn_deploy_checks

DB_CACHE = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "hisn_cache_test"}}
LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


GOOD = {
    "CREDENTIALS_ENCRYPTION_KEY": "x",
    "EMAIL_BACKEND": "django.core.mail.backends.smtp.EmailBackend",
    "ADMIN_URL": "ops-7f3k/",
    "SECURITY_CONTACT": "mailto:security@example.com",
}


def _ids(**overrides):
    with override_settings(**overrides):
        return {issue.id for issue in hisn_deploy_checks(None)}


class DeployCheckTests(TestCase):
    def test_locmem_cache_warns(self):
        self.assertIn("hisn.W001", _ids(CACHES=LOCMEM, CREDENTIALS_ENCRYPTION_KEY="x"))

    def test_missing_cache_table_is_an_error(self):
        self.assertIn("hisn.E001", _ids(CACHES=DB_CACHE, CREDENTIALS_ENCRYPTION_KEY="x"))

    def test_existing_cache_table_passes(self):
        from django.core.management import call_command

        with override_settings(CACHES=DB_CACHE):
            call_command("createcachetable", verbosity=0)
        self.assertEqual(_ids(CACHES=DB_CACHE, **GOOD), set())

    def test_missing_encryption_key_warns(self):
        self.assertIn("hisn.W002", _ids(CACHES=LOCMEM, CREDENTIALS_ENCRYPTION_KEY=""))

    def test_console_email_warns(self):
        self.assertIn("hisn.W003", _ids(CACHES=LOCMEM, EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend"))
        self.assertNotIn("hisn.W003", _ids(CACHES=LOCMEM, EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend"))

    def test_default_admin_path_warns(self):
        self.assertIn("hisn.W004", _ids(CACHES=LOCMEM, ADMIN_URL="admin/"))
        self.assertNotIn("hisn.W004", _ids(CACHES=LOCMEM, ADMIN_URL="ops-7f3k/"))

    def test_missing_security_contact_warns(self):
        self.assertIn("hisn.W005", _ids(CACHES=LOCMEM, SECURITY_CONTACT=""))
