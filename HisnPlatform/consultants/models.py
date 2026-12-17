from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from accounts.models import AccountType


class PhotoDeferredManager(models.Manager):
    """Listing pages never need the photo bytes; the photo view asks for them explicitly."""

    def get_queryset(self):
        return super().get_queryset().defer("photo")


class ConsultantProfile(models.Model):
    objects = PhotoDeferredManager()

    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        PENDING = "pending", _("In review")
        VERIFIED = "verified", _("Verified")
        REJECTED = "rejected", _("Rejected")

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    display_name = models.CharField(_("Display name"), max_length=120)
    bio = models.TextField(_("Bio"), max_length=5000)
    bio_ar = models.TextField(_("Arabic bio"), max_length=5000, blank=True)
    specialties = models.CharField(_("Specialties"), max_length=400)
    languages = models.CharField(_("Languages"), max_length=200)
    years_experience = models.PositiveSmallIntegerField(_("Years of experience"), validators=[MaxValueValidator(80)])
    certifications = models.TextField(_("Certifications"), max_length=5000, blank=True)
    portfolio = models.TextField(_("Portfolio"), max_length=5000, blank=True)
    portfolio_url = models.URLField(_("Portfolio link"), blank=True)
    website_url = models.URLField(_("Website or GitHub link"), blank=True)
    availability = models.CharField(_("Availability"), max_length=200)
    status = models.CharField(_("Verification status"), max_length=10, choices=Status, default=Status.DRAFT, db_index=True)
    decision_reason = models.CharField(_("Verification reason"), max_length=500, blank=True)
    rating_average = models.DecimalField(
        _("Average rating"), max_digits=3, decimal_places=2, default=0,
        validators=[MinValueValidator(0), MaxValueValidator(5)],
    )
    rating_count = models.PositiveIntegerField(_("Rating count"), default=0)
    # A 320 x 320 WebP re-encoded on upload (no EXIF or location data), kept in the database so every
    # environment and backup has it without a media volume. Served by ``consultants:photo``.
    photo = models.BinaryField(_("Photo"), blank=True, null=True, editable=False)
    photo_updated_at = models.DateTimeField(null=True, blank=True, editable=False)

    def __str__(self):
        return self.display_name

    @property
    def has_photo(self):
        return self.photo_updated_at is not None  # set only while a photo is stored; never loads the bytes

    @property
    def photo_version(self):
        return int(self.photo_updated_at.timestamp()) if self.photo_updated_at else 0

    @classmethod
    def public(cls):
        return cls.objects.filter(
            status=cls.Status.VERIFIED, user__is_active=True, user__account_type=AccountType.CONSULTANT,
        )
