from django.urls import path

from tickets.payout_views import staff_payouts, staff_payouts_export

from . import views

app_name = "staff"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("join/<str:token>/", views.accept_invitation, name="accept"),
    path("2fa/setup/", views.totp_setup, name="totp_setup"),
    path("2fa/verify/", views.totp_verify, name="totp_verify"),
    path("queues/<str:queue>/", views.queue_list, name="queue_list"),
    path("queues/<str:queue>/<int:pk>/", views.queue_item, name="queue_item"),
    path("queues/<str:queue>/<int:pk>/claim/", views.claim, name="claim"),
    path("queues/<str:queue>/<int:pk>/assign/", views.assign, name="assign"),
    path("queues/<str:queue>/<int:pk>/note/", views.add_note, name="note"),
    path("admin/staff/", views.admin_staff, name="admin_staff"),
    path("admin/staff/<int:pk>/membership/", views.admin_membership, name="admin_membership"),
    path("admin/staff/<int:pk>/deactivate/", views.admin_deactivate, name="admin_deactivate"),
    path("admin/invitations/<int:pk>/revoke/", views.admin_revoke_invitation, name="admin_revoke_invitation"),
    path("admin/settings/", views.admin_settings, name="admin_settings"),
    path("admin/audit/", views.admin_audit, name="admin_audit"),
    path("admin/payouts/", staff_payouts, name="payouts"),
    path("admin/payouts/export/", staff_payouts_export, name="payouts_export"),
]
