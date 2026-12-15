from django.urls import path

from . import views

app_name = "consultants"

urlpatterns = [
    path("", views.home, name="home"),
]
