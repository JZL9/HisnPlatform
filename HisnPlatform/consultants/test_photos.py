import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import AccountType
from core.testing import make_user, make_workspace
from staff.tests.helpers import TEST_KEY, make_staff, sign_in

from .models import ConsultantProfile
from .tests import PROFILE_DATA


def image_file(fmt="JPEG", size=(800, 600), name="me.jpg", exif=False):
    buffer = io.BytesIO()
    image = Image.new("RGB", size, (30, 120, 90))
    kwargs = {}
    if exif:
        data = Image.Exif()
        data[0x010F] = "SecretCamera"  # Make
        kwargs["exif"] = data.tobytes()
    image.save(buffer, format=fmt, **kwargs)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type=f"image/{fmt.lower()}")


@override_settings(HISN_FLAGS_ON={"marketplace", "staff_console"}, HISN_FLAGS_OFF=set(), LANGUAGE_CODE="en")
class ConsultantPhotoTests(TestCase):
    def setUp(self):
        self.consultant = make_user("noura")
        self.consultant.account_type = AccountType.CONSULTANT
        self.consultant.save(update_fields=["account_type"])
        self.organization, self.owner = make_workspace()

    def save_profile(self, **files):
        self.client.force_login(self.consultant)
        return self.client.post(reverse("consultants:home"), {**PROFILE_DATA, "action": "save", **files})

    def profile(self):
        return ConsultantProfile.objects.only("photo", "photo_updated_at").get(user=self.consultant)

    def test_upload_is_cropped_to_a_square_webp_without_metadata(self):
        self.save_profile(photo_upload=image_file(exif=True))
        stored = bytes(self.profile().photo)
        with Image.open(io.BytesIO(stored)) as image:
            self.assertEqual((image.format, image.size), ("WEBP", (320, 320)))
            self.assertFalse(image.getexif())
        self.assertNotIn(b"SecretCamera", stored)

    def test_png_and_webp_are_accepted(self):
        for fmt, name in (("PNG", "me.png"), ("WEBP", "me.webp")):
            self.save_profile(photo_upload=image_file(fmt, name=name))
            self.assertTrue(self.profile().has_photo, fmt)

    def test_files_that_are_not_photos_are_refused(self):
        for upload in (SimpleUploadedFile("x.jpg", b"<script>alert(1)</script>", content_type="image/jpeg"),
                       image_file("GIF", name="x.gif")):
            response = self.save_profile(photo_upload=upload)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.context["form"].errors["photo_upload"])
        self.assertFalse(ConsultantProfile.objects.filter(user=self.consultant).exists())

    def test_oversized_files_are_refused(self):
        upload = SimpleUploadedFile("big.jpg", b"0" * (5 * 1024 * 1024 + 1), content_type="image/jpeg")
        response = self.save_profile(photo_upload=upload)
        self.assertIn("5 MB", str(response.context["form"].errors["photo_upload"]))

    def test_photo_can_be_removed(self):
        self.save_profile(photo_upload=image_file())
        self.save_profile(remove_photo="on")
        profile = self.profile()
        self.assertIsNone(profile.photo)
        self.assertFalse(profile.has_photo)

    def test_without_a_photo_the_anonymous_person_is_shown(self):
        ConsultantProfile.objects.create(user=self.consultant, status=ConsultantProfile.Status.VERIFIED, **PROFILE_DATA)
        self.client.force_login(self.owner)
        response = self.client.get(reverse("consultants:directory"))
        self.assertContains(response, "avatar-empty")
        self.assertNotContains(response, reverse("consultants:photo", args=[1]).rsplit("/", 2)[0] + "/")

    def test_verified_photo_shows_in_the_directory_and_is_served(self):
        self.save_profile(photo_upload=image_file())
        profile = ConsultantProfile.objects.get(user=self.consultant)
        profile.status = ConsultantProfile.Status.VERIFIED
        profile.save()
        self.client.force_login(self.owner)
        url = reverse("consultants:photo", args=[profile.pk])
        self.assertContains(self.client.get(reverse("consultants:directory")), url)
        response = self.client.get(url)
        self.assertEqual(response["Content-Type"], "image/webp")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")

    @override_settings(CREDENTIALS_ENCRYPTION_KEY=TEST_KEY)
    def test_unverified_photo_is_private_to_the_consultant_and_reviewers(self):
        self.save_profile(photo_upload=image_file())
        url = reverse("consultants:photo", args=[ConsultantProfile.objects.get(user=self.consultant).pk])
        self.assertEqual(self.client.get(url).status_code, 200)  # the consultant
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(url).status_code, 404)
        reviewer = make_staff("verifier", {"consultant_verification": "agent"})
        sign_in(self.client, reviewer)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_a_new_photo_sends_a_verified_profile_back_to_review(self):
        ConsultantProfile.objects.create(user=self.consultant, status=ConsultantProfile.Status.VERIFIED, **PROFILE_DATA)
        self.save_profile(photo_upload=image_file())
        self.assertEqual(ConsultantProfile.objects.get(user=self.consultant).status, ConsultantProfile.Status.DRAFT)

    def test_listing_pages_do_not_load_photo_bytes(self):
        ConsultantProfile.objects.create(user=self.consultant, **PROFILE_DATA)
        self.assertIn("photo", ConsultantProfile.objects.get(user=self.consultant).get_deferred_fields())


@override_settings(HISN_FLAGS_ON={"marketplace", "staff_console"}, HISN_FLAGS_OFF=set(), LANGUAGE_CODE="en")
class BrokenPhotoTests(TestCase):
    def test_damaged_images_are_a_form_error_not_a_server_error(self):
        from django.core.exceptions import ValidationError

        from . import photos

        good = image_file().read()
        damaged = good[:200]  # a JPEG cut off mid-stream
        for data in (damaged, b"\x89PNG\r\n\x1a\n" + b"\x00" * 64):
            with self.subTest(size=len(data)), self.assertRaises(ValidationError):
                photos.process(SimpleUploadedFile("x.jpg", data))

    def test_any_decoder_error_becomes_a_form_error(self):
        from unittest import mock

        from django.core.exceptions import ValidationError

        from . import photos

        for error in (IndexError, ZeroDivisionError, MemoryError):
            with self.subTest(error=error.__name__), mock.patch.object(photos.ImageOps, "fit", side_effect=error):
                with self.assertRaises(ValidationError):
                    photos.process(image_file())
