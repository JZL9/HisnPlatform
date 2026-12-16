from django.contrib import admin

from .models import AIVerdict, Appeal, ModerationCase


class VerdictInline(admin.TabularInline):
    model = AIVerdict
    extra = 0
    can_delete = False
    readonly_fields = ("categories", "score", "action", "source", "error_code", "created_at")


@admin.register(ModerationCase)
class ModerationCaseAdmin(admin.ModelAdmin):
    list_display = ("kind", "object_id", "status", "ai_action", "decision", "created_at")
    list_filter = ("status", "kind", "origin")
    readonly_fields = [field.name for field in ModerationCase._meta.fields]
    inlines = [VerdictInline]

    def has_add_permission(self, request):
        return False


@admin.register(Appeal)
class AppealAdmin(admin.ModelAdmin):
    list_display = ("case", "status", "created_at", "decided_at")
    readonly_fields = [field.name for field in Appeal._meta.fields]

    def has_add_permission(self, request):
        return False
