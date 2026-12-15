from django.urls import path

from . import views

app_name = "findings"

urlpatterns = [
    path("", views.index, name="index"),
    path("export.csv", views.export, name="export"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/assign/", views.assign, name="assign"),
    path("<int:pk>/fixed/", views.mark_fixed, name="mark_fixed"),
    path("<int:pk>/recheck/", views.recheck, name="recheck"),
    path("<int:pk>/comment/", views.add_comment, name="comment"),
    path("<int:pk>/accept-risk/", views.accept_risk, name="accept_risk"),
    path("<int:pk>/close/", views.close_imported, name="close_imported"),
    path("<int:pk>/explain/", views.explain, name="explain"),
]
