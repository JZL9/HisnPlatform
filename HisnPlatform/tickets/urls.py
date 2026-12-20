from django.urls import path

from . import views

app_name = "tickets"

participant_patterns = [
    path("", views.index, name="index"),
    path("messages/", views.conversations, name="conversations"),
    path("messages/<int:pk>/", views.conversations, name="conversation"),
    path("<int:pk>/", views.detail, name="detail"),
]

urlpatterns = [
    path("new/<int:consultant_pk>/", views.open_ticket, name="open"),
    path("<int:pk>/payment-return/", views.payment_return, name="payment_return"),
    path("support/<int:pk>/resolution/", views.resolution, name="resolution"),
    *participant_patterns,
]
