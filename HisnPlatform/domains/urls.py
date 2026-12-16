from django.urls import path

from . import views

app_name = "domains"

urlpatterns = [
    path("", views.index, name="index"),
    path("add/", views.create, name="create"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/edit/", views.update, name="update"),
    path("<int:pk>/delete/", views.delete, name="delete"),
    path("<int:pk>/verify/", views.verify, name="verify"),
    path("<int:pk>/scan/", views.scan, name="scan"),
]
