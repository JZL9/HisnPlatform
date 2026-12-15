from django.urls import path

from . import views

app_name = "integrations"

urlpatterns = [
    path("", views.index, name="index"),
    path("sample/<str:provider>/", views.connect_sample, name="connect_sample"),
    path("cloudflare/connect/", views.connect_cloudflare, name="connect_cloudflare"),
    path("microsoft/connect/", views.connect_microsoft, name="connect_microsoft"),
    path("microsoft/callback/", views.microsoft_callback, name="microsoft_callback"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/sync/", views.sync_now, name="sync"),
    path("<int:pk>/permissions/", views.check_permissions, name="check_permissions"),
    path("<int:pk>/disconnect/", views.revoke, name="revoke"),
    path("<int:pk>/sample/", views.set_fixture, name="set_fixture"),
]
