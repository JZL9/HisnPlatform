from django.urls import path

from . import views

app_name = "notifications"

urlpatterns = [
    path("", views.index, name="index"),
    path("<int:pk>/open/", views.open_notification, name="open"),
    path("read-all/", views.mark_all_read, name="mark_all_read"),
    path("settings/", views.preferences, name="preferences"),
    path("settings/telegram/start/", views.telegram_start, name="telegram_start"),
    path("settings/telegram/confirm/", views.telegram_confirm, name="telegram_confirm"),
    path("settings/telegram/disconnect/", views.telegram_disconnect, name="telegram_disconnect"),
    path("settings/test/", views.send_test, name="send_test"),
    path("settings/weekly/", views.weekly_preview, name="weekly_preview"),
]
