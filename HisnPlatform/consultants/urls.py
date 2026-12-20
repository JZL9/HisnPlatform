from django.urls import include, path

from tickets.payout_views import consultant_payouts
from tickets.urls import participant_patterns

from . import views

app_name = "consultants"

urlpatterns = [
    path("", views.home, name="home"),
    path("overview/", views.overview, name="overview"),
    path("directory/", views.directory, name="directory"),
    path("photo/<int:pk>/", views.photo, name="photo"),
    path("workspace/directory/", views.workspace_directory, name="workspace_directory"),
    path("verification/<int:pk>/", views.review, name="review"),
    path("payouts/", consultant_payouts, name="payouts"),
    path("tickets/", include((participant_patterns, "consultant_tickets"))),
]
