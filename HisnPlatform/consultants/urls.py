from django.urls import include, path

from tickets.urls import participant_patterns

from . import views

app_name = "consultants"

urlpatterns = [
    path("", views.home, name="home"),
    path("directory/", views.directory, name="directory"),
    path("workspace/directory/", views.workspace_directory, name="workspace_directory"),
    path("verification/<int:pk>/", views.review, name="review"),
    path("tickets/", include((participant_patterns, "consultant_tickets"))),
]
