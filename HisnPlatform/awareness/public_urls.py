from django.urls import re_path

from . import public_views

app_name = "awareness_public"

urlpatterns = [
    re_path(r"^(?P<token>[A-Za-z0-9_-]{32})/$", public_views.landing, name="landing"),
    re_path(r"^(?P<token>[A-Za-z0-9_-]{32})/o\.gif$", public_views.pixel, name="pixel"),
]
