from django.urls import path

from . import views

app_name = "extension"

urlpatterns = [
    path("", views.index, name="index"),
    path("key/", views.rotate, name="rotate"),
    path("warning/", views.customize, name="customize"),
    path("devices/<int:pk>/remove/", views.remove, name="remove"),
    path("download/", views.download, name="download"),
    path("test-site/", views.test_site, name="test_site"),
]
