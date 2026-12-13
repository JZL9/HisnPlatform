from django.conf import settings


def site(request):
    return {
        "HISN_ENV": settings.HISN_ENV,
        "PUBLIC_ASSETS_URL": settings.PUBLIC_ASSETS_URL,
        "DEMO_MODE_ENABLED": settings.DEMO_MODE_ENABLED,
    }
