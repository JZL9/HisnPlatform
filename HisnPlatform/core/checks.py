"""HISN deploy checks (`manage.py check --deploy`)."""

from django.conf import settings
from django.core.checks import Error, Tags, Warning, register
from django.db import connection
from django.db.utils import DatabaseError


@register(Tags.security, deploy=True)
def hisn_deploy_checks(app_configs, **kwargs):
    issues = []
    backend = settings.CACHES["default"]["BACKEND"]
    if backend.endswith("LocMemCache"):
        issues.append(Warning(
            "The cache is per process, so sign-up and 2FA rate limits are multiplied by the worker count.",
            hint="Set HISN_CACHE=database and run `python manage.py createcachetable`.",
            id="hisn.W001",
        ))
    elif backend.endswith("DatabaseCache"):
        table = settings.CACHES["default"]["LOCATION"]
        try:
            exists = table in connection.introspection.table_names()
        except DatabaseError:
            exists = True  # Database unreachable here; the database check reports that.
        if not exists:
            issues.append(Error(
                f"The cache table '{table}' does not exist.",
                hint="Run `python manage.py createcachetable`.",
                id="hisn.E001",
            ))
    if not settings.CREDENTIALS_ENCRYPTION_KEY:
        issues.append(Warning(
            "CREDENTIALS_ENCRYPTION_KEY is empty: staff cannot set up two-factor sign-in and live "
            "provider connections cannot be saved.",
            id="hisn.W002",
        ))
    if settings.EMAIL_BACKEND.endswith((".console.EmailBackend", ".locmem.EmailBackend", ".dummy.EmailBackend")):
        issues.append(Warning(
            "Email goes to the console, not to people: verification, password reset and invitations "
            "will not arrive.",
            hint="Set EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend and the EMAIL_HOST settings.",
            id="hisn.W003",
        ))
    if settings.ADMIN_URL.strip("/") == "admin":
        issues.append(Warning(
            "The Django admin is at the default /admin/ address, which scanners try first.",
            hint="Set DJANGO_ADMIN_URL to a less obvious path, e.g. ops-7f3k/.",
            id="hisn.W004",
        ))
    if not getattr(settings, "SECURITY_CONTACT", ""):
        issues.append(Warning(
            "No security contact: /.well-known/security.txt is not served.",
            hint="Set HISN_SECURITY_CONTACT, e.g. mailto:security@your-domain.",
            id="hisn.W005",
        ))
    return issues


@register()
def ai_model_check(app_configs, **kwargs):
    """An AI model without a price list switches the AI off without a word; say so at start-up instead."""
    if getattr(settings, "DEEPSEEK_ENABLED", False) and settings.DEEPSEEK_MODEL not in settings.DEEPSEEK_PRICING:
        return [Warning(
            f"DEEPSEEK_MODEL={settings.DEEPSEEK_MODEL!r} has no price in DEEPSEEK_PRICING, so AI explanations stay off.",
            hint="Use one of: " + ", ".join(sorted(settings.DEEPSEEK_PRICING)),
            id="hisn.W006",
        )]
    return []
