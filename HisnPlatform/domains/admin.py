from django.contrib import admin, messages
from django.utils import timezone

from .models import CheckResult, Domain, Scan


@admin.register(Domain)
class DomainAdmin(admin.ModelAdmin):
    list_display = ("name", "label", "owner", "status", "last_scanned_at", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("name", "label", "owner__username", "owner__email")
    readonly_fields = ("verification_token", "verified_at", "last_scanned_at", "created_at", "updated_at")
    list_select_related = ("owner",)
    date_hierarchy = "created_at"
    actions = ("mark_as_verified",)

    @admin.action(description="Mark selected domains as verified")
    def mark_as_verified(self, request, queryset):
        updated = queryset.filter(status=Domain.Status.PENDING).update(
            status=Domain.Status.VERIFIED,
            verified_at=timezone.now(),
        )
        self.message_user(request, f"{updated} domain(s) marked as verified.", messages.SUCCESS)



class CheckResultInline(admin.TabularInline):
    model = CheckResult
    extra = 0
    can_delete = False
    fields = ("code", "title", "outcome", "severity", "detail")
    readonly_fields = fields
    
    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Scan)
class ScanAdmin(admin.ModelAdmin):
    list_display = ("domain", "status", "score", "started_at", "finished_at")
    list_filter = ("status", "started_at")
    search_fields = ("domain__name", "domain__owner__username")
    list_select_related = ("domain",)
    readonly_fields = ("domain", "status", "score", "error_message", "started_at", "finished_at")
    inlines = (CheckResultInline,)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False