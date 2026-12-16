from django.urls import path

from . import views

app_name = "mailguard"

urlpatterns = [
    path("", views.index, name="index"),
    path("connect/", views.connect, name="connect"),
    path("consent/", views.consent, name="consent"),
    path("callback/", views.callback, name="callback"),
    path("settings/", views.settings_view, name="settings"),
    path("settings/rules/<int:pk>/delete/", views.delete_rule, name="delete_rule"),
    path("disconnect/", views.disconnect, name="disconnect"),
    path("check-now/", views.check_now, name="check_now"),
    path("detections/<int:pk>/", views.detection, name="detection"),
    path("detections/<int:pk>/release/", views.release_view, name="release"),
    path("reports/", views.reports, name="reports"),
    path("reports/<int:pk>/", views.report_detail, name="report"),
    path("reports/<int:pk>/decide/", views.report_decide, name="report_decide"),
]
