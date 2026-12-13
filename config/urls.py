from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("", include("core.urls")),
    path("accounts/", include("accounts.urls")),
    path("app/domains/", include("domains.urls")),
    path("app/findings/", include("findings.urls")),
    path("app/services/", include("integrations.urls")),
    path("app/reviews/", include("reviews.urls")),
    path("app/reports/", include("reports.urls")),
    path("app/notifications/", include("notifications.urls")),
    path("app/team/", include("organizations.urls")),
    path("app/billing/", include("billing.urls")),
    path("i18n/", include("django.conf.urls.i18n")),
    path(settings.ADMIN_URL, admin.site.urls),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
