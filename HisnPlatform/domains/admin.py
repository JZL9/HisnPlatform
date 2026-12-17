from django.contrib import admin, messages

from organizations.tenancy import audit

from .models import Domain
from .verification import VerificationError, has_verification_record


@admin.register(Domain)
class DomainAdmin(admin.ModelAdmin):
    list_display = ("name", "label", "owner", "status", "last_scanned_at", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("name", "label", "owner__username", "owner__email")
    readonly_fields = ("verification_token", "verified_at", "last_scanned_at", "created_at", "updated_at")
    list_select_related = ("owner",)
    date_hierarchy = "created_at"
    actions = ("recheck_ownership",)

    @admin.action(description="Re-check ownership in DNS now")
    def recheck_ownership(self, request, queryset):
        """Ask DNS for each domain's TXT token. Admin can never mark a domain verified without the proof,
        because a verified domain may be scanned and pentested."""
        verified, missing, unreachable = 0, 0, 0
        for domain in queryset.select_related("organization"):
            try:
                found = has_verification_record(domain)
            except VerificationError:
                unreachable += 1
                continue
            if not found:
                missing += 1
                continue
            domain.mark_verified()
            domain.save(update_fields=["status", "verified_at", "verification_checked_at"])
            audit(domain.organization, request.user, "domain.verified", domain.name, via="admin")
            verified += 1
        self.message_user(request, f"{verified} verified from DNS. {missing} without the TXT record. "
                                   f"{unreachable} could not be checked, try again later.",
                          messages.SUCCESS if verified else messages.WARNING)
