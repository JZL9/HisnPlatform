from django.contrib import admin, messages
from django.db import transaction

from organizations.tenancy import audit

from .models import Domain
from .verification import VerificationError, has_proof


@admin.register(Domain)
class DomainAdmin(admin.ModelAdmin):
    list_display = ("name", "label", "owner", "status", "last_scanned_at", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("name", "label", "owner__username", "owner__email")
    readonly_fields = ("status", "verification_method", "verification_token", "verification_expires_at", "verification_checked_at",
                       "verified_at", "last_scanned_at", "created_at", "updated_at")
    list_select_related = ("owner",)
    date_hierarchy = "created_at"
    actions = ("recheck_ownership",)

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        return (*fields, "name", "organization") if obj else fields

    @admin.action(permissions=["change"], description="Re-check ownership now")
    def recheck_ownership(self, request, queryset):
        """Ask DNS for each domain's TXT token. Admin can never mark a domain verified without the proof,
        because a verified domain may be scanned and pentested."""
        verified, missing, skipped = 0, 0, 0
        for domain in queryset.select_related("organization"):
            if domain.organization.is_demo or domain.challenge_expired:
                skipped += 1
                continue
            try:
                # A verified domain keeps the proof it was verified with (DNS or the file);
                # admin verifies a new domain only from DNS.
                found = has_proof(domain, domain.verification_method if domain.is_verified else Domain.Method.DNS)
            except VerificationError:
                skipped += 1
                continue
            if not found and not domain.is_verified:
                missing += 1
                continue
            matching = Domain.objects.filter(pk=domain.pk, name=domain.name, organization_id=domain.organization_id,
                                             verification_token=domain.verification_token, status=domain.status,
                                             verification_method=domain.verification_method)
            if found:
                domain.mark_verified(domain.verification_method if domain.is_verified else Domain.Method.DNS)
                event = "domain.verified"
            else:
                domain.mark_lapsed()
                event = "domain.verification_lapsed"
            with transaction.atomic():
                if not matching.update(status=domain.status, verified_at=domain.verified_at,
                                       verification_checked_at=domain.verification_checked_at,
                                       verification_method=domain.verification_method):
                    skipped += 1
                    continue
                audit(domain.organization, request.user, event, domain.name, via="admin")
            verified += int(found)
            missing += int(not found)
        self.message_user(request, f"{verified} verified. {missing} without their proof. "
                                   f"{skipped} skipped or could not be checked.",
                          messages.SUCCESS if verified else messages.WARNING)
