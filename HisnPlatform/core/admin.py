from django.contrib import admin

from .models import ContactMessage


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ("name", "email", "topic", "created_at", "handled")
    list_filter = ("handled", "topic")
    search_fields = ("name", "email", "message")
    readonly_fields = ("topic", "name", "email", "message", "created_at")
    fields = ("topic", "name", "email", "message", "created_at", "handled")

    def has_add_permission(self, request):
        return False
