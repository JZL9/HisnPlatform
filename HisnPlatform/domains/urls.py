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
    path("<int:pk>/verify/hisn-verify.txt", views.verification_file, name="verification_file"),
    path("<int:pk>/challenge/", views.regenerate_challenge, name="regenerate_challenge"),
    path("<int:pk>/check/", views.run_check, name="run_check"),
    path("<int:pk>/runs/", views.runs, name="runs"),
    path("<int:pk>/runs/<int:run_pk>/", views.run_detail, name="run_detail"),
    path("<int:pk>/runs/<int:run_pk>/status/", views.run_status, name="run_status"),
    path("<int:pk>/runs/<int:run_pk>/report/", views.run_report, name="run_report"),
    path("<int:pk>/monitoring/", views.toggle_monitoring, name="toggle_monitoring"),
    path("<int:pk>/sample/", views.set_fixture, name="set_fixture"),
    path("<int:pk>/import/", views.import_view, name="import"),
]
