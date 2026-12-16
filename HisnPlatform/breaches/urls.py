from django.urls import path

from . import views

app_name = "breaches"

urlpatterns = [
    path("", views.index, name="index"),
    path("<int:pk>/handle/", views.mark_handled, name="mark_handled"),
]
