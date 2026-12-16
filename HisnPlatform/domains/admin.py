from django.contrib import admin, messages
from django.utils import timezone

from .models import Domain, RunReport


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


@admin.register(RunReport)
class RunReportAdmin(admin.ModelAdmin):
    list_display = ("run", "organization", "language", "headline", "created_at")
    list_filter = ("language", "created_at")
    search_fields = ("run__domain__name", "organization__name", "headline")
    list_select_related = ("run__domain", "organization")
    readonly_fields = ("run", "organization", "language", "headline", "summary", "priorities", "explanations",
                       "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
