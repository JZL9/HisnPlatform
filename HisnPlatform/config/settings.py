import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.utils.csp import CSP
from django.utils.translation import gettext_lazy as _
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


HISN_ENV = os.getenv("HISN_ENV", "local")

DEBUG = env_bool("DJANGO_DEBUG", False)

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    raise ImproperlyConfigured("Set DJANGO_SECRET_KEY in the environment or in .env")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
if DEBUG and HISN_ENV == "local":
    ALLOWED_HOSTS += ["plain-http.localhost", "paypal-login.localhost", "najd-tradlng.localhost"]
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")
USE_X_FORWARDED_HOST = env_bool("DJANGO_USE_X_FORWARDED_HOST", False)

ADMIN_URL = os.getenv("DJANGO_ADMIN_URL", "admin/")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "core",
    "accounts",
    "organizations",
    "domains",
    "findings",
    "pentest",
    "integrations",
    "reviews",
    "reports",
    "notifications",
    "billing",
    "django_otp",
    "staff",
    "consultants",
    "tickets",
    "moderation",
    "mailguard",
    "brandwatch",
    "breaches",
    "awareness",
    "extension",
    "axes",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "core.middleware.DefaultLanguageMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "staff.middleware.StaffSecurityMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "organizations.middleware.WorkspaceMiddleware",
    "axes.middleware.AxesMiddleware",
]

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "accounts.backends.EmailOrUsernameBackend",
    # Kept so sessions started with ModelBackend (demo sign-in, older sessions) stay valid.
    "django.contrib.auth.backends.ModelBackend",
]

AXES_FAILURE_LIMIT = int(os.getenv("AXES_FAILURE_LIMIT", "5"))
AXES_COOLOFF_TIME = 0.25
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_TEMPLATE = "registration/locked_out.html"
AXES_SENSITIVE_PARAMETERS = ["password"]
HISN_TRUSTED_PROXY_IPS = env_list("HISN_TRUSTED_PROXY_IPS")
HISN_TRUSTED_PROXY_HEADER = os.getenv("HISN_TRUSTED_PROXY_HEADER", "X-Real-IP").strip()
AXES_CLIENT_IP_CALLABLE = "accounts.ratelimit.trusted_proxy_client_ip"

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.i18n",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.site",
                "core.context_processors.workspace",
                "staff.context_processors.console",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

if os.getenv("DATABASE_URL"):
    from psycopg.conninfo import conninfo_to_dict

    database_options = conninfo_to_dict(os.environ["DATABASE_URL"])
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": database_options.pop("dbname", ""),
            "USER": database_options.pop("user", ""),
            "PASSWORD": database_options.pop("password", ""),
            "HOST": database_options.pop("host", ""),
            "PORT": database_options.pop("port", "5432"),
            "CONN_MAX_AGE": int(os.getenv("POSTGRES_CONN_MAX_AGE", "60")),
            "CONN_HEALTH_CHECKS": True,
            "OPTIONS": database_options,
        }
    }
elif os.getenv("POSTGRES_DB"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("POSTGRES_DB"),
            "USER": os.getenv("POSTGRES_USER", ""),
            "PASSWORD": os.getenv("POSTGRES_PASSWORD", ""),
            "HOST": os.getenv("POSTGRES_HOST", "localhost"),
            "PORT": os.getenv("POSTGRES_PORT", "5432"),
            "CONN_MAX_AGE": int(os.getenv("POSTGRES_CONN_MAX_AGE", "60")),
            "CONN_HEALTH_CHECKS": True,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.getenv("SQLITE_PATH") or BASE_DIR / "db.sqlite3",
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "accounts:after_login"
LOGOUT_REDIRECT_URL = "core:home"

LANGUAGE_CODE = "ar"
LANGUAGES = [
    ("ar", _("Arabic")),
    ("en", _("English")),
]
LOCALE_PATHS = [BASE_DIR / "locale"]
LANGUAGE_COOKIE_AGE = 60 * 60 * 24 * 365
LANGUAGE_COOKIE_SAMESITE = "Lax"
TIME_ZONE = "Asia/Riyadh"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

PUBLIC_ASSETS_URL = os.getenv("PUBLIC_ASSETS_URL", "").rstrip("/")

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": (
            "whitenoise.storage.CompressedManifestStaticFilesStorage"
            if HISN_ENV in {"staging", "production"}
            else "django.contrib.staticfiles.storage.StaticFilesStorage"
        ),
    },
}

EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = os.getenv("EMAIL_HOST", "localhost")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "25"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", False)
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", False)
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "HISN <no-reply@example.com>")

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

# Content Security Policy (Django 6 built-in). Scripts and styles: this site and the pinned jsDelivr
# files (with SRI). Forms may post to this site; paid checkout then redirects to Moyasar, which
# browsers check against form-action. Set HISN_CSP_REPORT_ONLY=1 to observe before enforcing.
_CDN = "https://cdn.jsdelivr.net"
_CSP = {
    "default-src": [CSP.SELF],
    "script-src": [CSP.SELF, _CDN],
    "style-src": [CSP.SELF, _CDN],
    "img-src": [CSP.SELF, "data:"],
    "font-src": [CSP.SELF],
    "connect-src": [CSP.SELF],
    "form-action": [CSP.SELF, "https://checkout.moyasar.com", "https://*.moyasar.com"],
    "frame-ancestors": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "object-src": [CSP.NONE],
}
if env_bool("HISN_CSP_REPORT_ONLY", False):
    SECURE_CSP_REPORT_ONLY = _CSP
else:
    SECURE_CSP = _CSP


if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", True)
    # Load balancers often probe over plain HTTP inside the network.
    SECURE_REDIRECT_EXEMPT = [r"^healthz/$"]
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.getenv("DJANGO_HSTS_SECONDS", "0"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("DJANGO_HSTS_INCLUDE_SUBDOMAINS", False)
    SECURE_HSTS_PRELOAD = False

# One line per event on stdout, with time, level and source, for the container's log collector.
# Secrets never reach the logs: audit data goes through organizations.tenancy.scrub().
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "line": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "line"},
    },
    "root": {
        "handlers": ["console"],
        "level": os.getenv("DJANGO_LOG_LEVEL", "INFO"),
    },
    "loggers": {
        # Bad Host headers, CSRF failures and suspicious operations.
        "django.security": {"level": "WARNING", "propagate": True},
        # 4xx noise from scanners stays out; 5xx errors are still logged.
        "django.request": {"level": "ERROR", "propagate": True},
    },
}

DEMO_MODE_ENABLED = env_bool("HISN_DEMO_MODE", HISN_ENV == "local")
if DEMO_MODE_ENABLED and HISN_ENV == "production":
    raise ImproperlyConfigured("HISN_DEMO_MODE must be off in production")

CREDENTIALS_ENCRYPTION_KEY = os.getenv("CREDENTIALS_ENCRYPTION_KEY", "")

# Contact for /.well-known/security.txt (RFC 9116), e.g. mailto:security@example.com. Empty: not served.
SECURITY_CONTACT = os.getenv("HISN_SECURITY_CONTACT", "")
CONTACT_INBOX = os.getenv("HISN_CONTACT_INBOX", "team@hisn.example")

MOYASAR_ENVIRONMENT = os.getenv("MOYASAR_ENVIRONMENT", "test")
MOYASAR_PUBLISHABLE_KEY = os.getenv("MOYASAR_PUBLISHABLE_KEY", "")
MOYASAR_SECRET_KEY = os.getenv("MOYASAR_SECRET_KEY", "")
MOYASAR_WEBHOOK_SECRET = os.getenv("MOYASAR_WEBHOOK_SECRET", "")
MOYASAR_PLAN_ESSENTIAL_ID = os.getenv("MOYASAR_PLAN_ESSENTIAL_ID", "")
MOYASAR_PLAN_BUSINESS_ID = os.getenv("MOYASAR_PLAN_BUSINESS_ID", "")
# Automatic consultant payouts (Moyasar Payouts). The source is HISN's bank payout account at Moyasar;
# leave it empty to pay consultants by hand from the staff Payouts page.
MOYASAR_PAYOUT_SOURCE_ID = os.getenv("MOYASAR_PAYOUT_SOURCE_ID", "")
MOYASAR_PAYOUT_PURPOSE = os.getenv("MOYASAR_PAYOUT_PURPOSE", "expenses_services")

# Browser extension store listings. Once set, the extension page shows a one-click "Add to Chrome/Edge" button.
EXTENSION_CHROME_STORE_URL = os.getenv("EXTENSION_CHROME_STORE_URL", "")
EXTENSION_EDGE_STORE_URL = os.getenv("EXTENSION_EDGE_STORE_URL", "")
EXTENSION_LOCAL_PATH = os.getenv("EXTENSION_LOCAL_PATH", "")

MICROSOFT_CLIENT_ID = os.getenv("MICROSOFT_CLIENT_ID", "")
MICROSOFT_CLIENT_SECRET = os.getenv("MICROSOFT_CLIENT_SECRET", "")
MICROSOFT_REDIRECT_URI = os.getenv("MICROSOFT_REDIRECT_URI", "")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")

DEEPSEEK_ENABLED = env_bool("DEEPSEEK_ENABLED", False)
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BUDGET_USD = os.getenv("DEEPSEEK_BUDGET_USD", "5.00")
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")
DEEPSEEK_PRICING = {
    "deepseek-flash": {
        "input_cache_miss_per_million": "0.30",
        "output_per_million": "1.20",
        "verified_on": "2026-12-14",
    },
}
DEEPSEEK_MAX_INPUT_TOKENS = 1200
# Scan and pentest reports can use up to 1500 tokens. A lower cap may truncate the JSON and trigger fallback.
DEEPSEEK_MAX_OUTPUT_TOKENS = int(os.getenv("DEEPSEEK_MAX_OUTPUT_TOKENS", "1500"))
DEEPSEEK_SAFETY_MARGIN = "1.5"
DEEPSEEK_USER_DAILY_LIMIT = int(os.getenv("DEEPSEEK_USER_DAILY_LIMIT", "10"))
DEEPSEEK_TIMEOUT_SECONDS = 20

MOYASAR_API_BASE = "https://api.moyasar.com/v1"
MOYASAR_MERCHANT_NAME = os.getenv("MOYASAR_MERCHANT_NAME", "")
MOYASAR_TERMS_VERSION = os.getenv("MOYASAR_TERMS_VERSION", "2026-12-draft")
MOYASAR_TAX_NOTE = os.getenv("MOYASAR_TAX_NOTE", "")

SITE_URL = os.getenv("HISN_SITE_URL", "http://localhost:8000").rstrip("/")
HOSTED_DEMO_URL = os.getenv("HISN_HOSTED_DEMO_URL", "").strip()

# Platform staff sessions are shorter than customer sessions (phase-0 A-0-3).
STAFF_SESSION_IDLE_SECONDS = int(os.getenv("HISN_STAFF_SESSION_IDLE_SECONDS", str(30 * 60)))
STAFF_SESSION_MAX_SECONDS = int(os.getenv("HISN_STAFF_SESSION_MAX_SECONDS", str(8 * 60 * 60)))
OTP_ADMIN_HIDE_SENSITIVE_DATA = True

HISN_FLAGS_ON = env_list("HISN_FLAGS_ON")
HISN_FLAGS_OFF = env_list("HISN_FLAGS_OFF")

JOBS_RUN_INLINE = env_bool("HISN_JOBS_RUN_INLINE", False)
MANUAL_RECHECK_COOLDOWN_SECONDS = int(os.getenv("HISN_RECHECK_COOLDOWN_SECONDS", "120"))
QUICK_SCAN_EVERY_HOURS = 24  # window for the per-plan quick-scan limit (billing.entitlements)
DOMAIN_CHALLENGE_TTL_DAYS = 7
DOMAIN_REVALIDATE_DAYS = 7
PROVIDER_STALE_HOURS = 48

DEMO_PASSWORD = os.getenv("HISN_DEMO_PASSWORD", "")

MESSAGE_REVIEW_MAX_BYTES = 256 * 1024

# Rate limits (sign-up, staff 2FA) and the AI cache need one store shared by every gunicorn worker.
# "database" uses the main database (run `python manage.py createcachetable` once per deploy);
# "locmem" counts per process and is only for local work and tests.
HISN_CACHE = os.getenv("HISN_CACHE", "database" if HISN_ENV == "production" else "locmem")
if HISN_CACHE == "database":
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.db.DatabaseCache",
            "LOCATION": "hisn_cache",
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        }
    }

# Email protection (F2). Two Entra app registrations keep access minimal per mode:
# the read app has Mail.Read only; the write app has Mail.ReadWrite.
MICROSOFT_MAIL_READ_CLIENT_ID = os.getenv("MICROSOFT_MAIL_READ_CLIENT_ID", "")
MICROSOFT_MAIL_READ_CLIENT_SECRET = os.getenv("MICROSOFT_MAIL_READ_CLIENT_SECRET", "")
MICROSOFT_MAIL_WRITE_CLIENT_ID = os.getenv("MICROSOFT_MAIL_WRITE_CLIENT_ID", "")
MICROSOFT_MAIL_WRITE_CLIENT_SECRET = os.getenv("MICROSOFT_MAIL_WRITE_CLIENT_SECRET", "")
MICROSOFT_MAIL_REDIRECT_URI = os.getenv("MICROSOFT_MAIL_REDIRECT_URI", "")
# Google Workspace domain-wide delegation: one service account per access level.
GOOGLE_MAIL_READ_SERVICE_ACCOUNT_FILE = os.getenv("GOOGLE_MAIL_READ_SERVICE_ACCOUNT_FILE", "")
GOOGLE_MAIL_WRITE_SERVICE_ACCOUNT_FILE = os.getenv("GOOGLE_MAIL_WRITE_SERVICE_ACCOUNT_FILE", "")
MAILGUARD_POLL_MINUTES = int(os.getenv("MAILGUARD_POLL_MINUTES", "5"))
# Report-phish (F2c): employees forward to report+<token>@MAILGUARD_REPORT_DOMAIN; the mail
# relay posts the raw message to /hooks/report-phish/ with this shared secret.
MAILGUARD_REPORT_DOMAIN = os.getenv("MAILGUARD_REPORT_DOMAIN", "report.hisn.local")
MAILGUARD_INBOUND_SECRET = os.getenv("MAILGUARD_INBOUND_SECRET", "")
# Lookalike watch (F2b): Certificate Transparency search through crt.sh, off until enabled.
BRANDWATCH_CT_ENABLED = os.getenv("BRANDWATCH_CT_ENABLED", "false").lower() == "true"
# Breached-address alerts (F2d, decision D9): "mock" or "hibp" (Have I Been Pwned domain search).
BREACH_PROVIDER = os.getenv("BREACH_PROVIDER", "mock")
HIBP_API_KEY = os.getenv("HIBP_API_KEY", "")
HIBP_USER_AGENT = os.getenv("HIBP_USER_AGENT", "HISN-breach-check")
# Pentest engine (F1b, decision D3): "mock" or "zap" (OWASP ZAP container, reached only through its API).
PENTEST_ENGINE = os.getenv("PENTEST_ENGINE", "mock")
ZAP_API_URL = os.getenv("ZAP_API_URL", "http://zap:8080")
ZAP_API_KEY = os.getenv("ZAP_API_KEY", "")
ZAP_MAX_MINUTES = int(os.getenv("ZAP_MAX_MINUTES", "30"))
if PENTEST_ENGINE not in ("mock", "zap"):
    raise ImproperlyConfigured("PENTEST_ENGINE must be 'mock' or 'zap'.")
if PENTEST_ENGINE == "zap" and not ZAP_API_KEY:
    raise ImproperlyConfigured("ZAP_API_KEY is required when PENTEST_ENGINE is 'zap'.")
# The scope gate (scopegate/gate.py) is ZAP's only way to the internet; real scans refuse to start without it.
PENTEST_GATE_URL = os.getenv("PENTEST_GATE_URL", "http://scopegate:8081")
PENTEST_GATE_KEY = os.getenv("PENTEST_GATE_KEY", "")
if PENTEST_ENGINE == "zap" and len(PENTEST_GATE_KEY) < 16:
    raise ImproperlyConfigured("PENTEST_GATE_KEY (16+ characters) is required when PENTEST_ENGINE is 'zap'.")
