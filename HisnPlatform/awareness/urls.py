from django.urls import path

from . import views

app_name = "awareness"

urlpatterns = [
    path("", views.index, name="index"),
    path("create/", views.create, name="create"),
    path("<int:pk>/", views.results, name="results"),
    path("<int:pk>/send/", views.send, name="send"),
    path("<int:pk>/cancel/", views.cancel, name="cancel"),
    path("<int:pk>/targets/<int:target_pk>/report/", views.mark_reported, name="mark_reported"),
]
