from django.contrib import admin

from .models import StaffAuditEvent


@admin.register(StaffAuditEvent)
class StaffAuditEventAdmin(admin.ModelAdmin):
    """Read-only for superusers; the audit log is append-only."""

    list_display = ("created_at", "actor", "action", "target_type", "target_id", "organization")
    list_filter = ("action",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
