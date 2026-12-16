from django.db import models


class Breach(models.Model):
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE, related_name="breaches",
    )
    name = models.CharField(max_length=255)
    breach_date = models.DateField()
    first_seen = models.DateTimeField(auto_now_add=True)
    handled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-breach_date", "name"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "name"], name="unique_breach_per_organization"),
        ]

    def __str__(self):
        return self.name


class BreachExposure(models.Model):
    breach = models.ForeignKey(Breach, on_delete=models.CASCADE, related_name="exposures")
    email = models.EmailField()
    data_classes = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["email"]
        constraints = [
            models.UniqueConstraint(fields=["breach", "email"], name="unique_email_per_breach"),
        ]
