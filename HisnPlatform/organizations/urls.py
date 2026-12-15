from django.urls import path

from . import views

app_name = "organizations"

urlpatterns = [
    path("", views.index, name="index"),
    path("new/", views.create, name="create"),
    path("switch/", views.switch, name="switch"),
    path("invite/", views.invite, name="invite"),
    path("invite/<int:pk>/revoke/", views.revoke_invitation, name="revoke_invitation"),
    path("join/<str:token>/", views.accept, name="accept"),
    path("members/<int:pk>/role/", views.change_role, name="change_role"),
    path("members/<int:pk>/remove/", views.remove_member, name="remove_member"),
    path("settings/", views.settings_view, name="settings"),
    path("settings/delete/", views.delete_workspace, name="delete"),
    path("activity/", views.audit_log, name="audit"),
]
