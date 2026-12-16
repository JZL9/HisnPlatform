from django.urls import path

from . import api

app_name = "extension_api"

urlpatterns = [
    path("activate/", api.activate, name="activate"),
    path("status/", api.status, name="status"),
    path("check/", api.check, name="check"),
]
