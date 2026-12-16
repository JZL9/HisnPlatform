from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from mailguard.inbound import report_phish

def _superusers_only(request):
    # Django admin is break-glass for superusers only; platform staff use /staff/.
    return request.user.is_active and request.user.is_superuser


admin.site.has_permission = _superusers_only

urlpatterns = [
    path("", include("core.urls")),
    path("accounts/", include("accounts.urls")),
    path("app/domains/", include("domains.urls")),
    path("app/findings/", include("findings.urls")),
    path("app/pentest/", include("pentest.urls")),
    path("app/services/", include("integrations.urls")),
    path("app/reviews/", include("reviews.urls")),
    path("app/reports/", include("reports.urls")),
    path("app/notifications/", include("notifications.urls")),
    path("app/team/", include("organizations.urls")),
    path("app/billing/", include("billing.urls")),
    path("staff/", include("staff.urls")),
    path("staff/pentest/", include("pentest.staff_urls")),
    path("consultant/", include("consultants.urls")),
    path("app/tickets/", include("tickets.urls")),
    path("moderation/", include("moderation.urls")),
    path("app/email/", include("mailguard.urls")),
    path("app/brand/", include("brandwatch.urls")),
    path("app/breaches/", include("breaches.urls")),
    path("app/extension/", include("extension.urls")),
    path("api/extension/", include("extension.api_urls")),
    path("app/awareness/", include("awareness.urls")),
    path("t/", include("awareness.public_urls")),
    path("hooks/report-phish/", report_phish, name="report_phish_hook"),
    path("i18n/", include("django.conf.urls.i18n")),
    path(settings.ADMIN_URL, admin.site.urls),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
