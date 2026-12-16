from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class Lookalike(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", _("Watching")
        DISMISSED = "dismissed", _("Dismissed as harmless")
        TAKEDOWN = "takedown", _("Takedown requested")
        GONE = "gone", _("No longer registered")

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="lookalikes")
    source = models.ForeignKey("domains.Domain", on_delete=models.CASCADE, related_name="lookalikes")
    name = models.CharField(max_length=253)
    has_address = models.BooleanField(default=False)
    has_mx = models.BooleanField(default=False)
    seen_in_ct = models.BooleanField(default=False)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    first_seen = models.DateTimeField(auto_now_add=True)
    mx_seen_at = models.DateTimeField(null=True, blank=True)
    last_checked = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")

    class Meta:
        ordering = ["-has_mx", "-first_seen", "name"]
        constraints = [models.UniqueConstraint(fields=["organization", "name"], name="unique_lookalike")]

    @property
    def display_name(self):
        try:
            return self.name.encode("ascii").decode("idna")
        except UnicodeError:
            return self.name

    @property
    def is_punycode(self):
        return any(part.startswith("xn--") for part in self.name.split("."))
