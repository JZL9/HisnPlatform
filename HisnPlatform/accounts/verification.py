from django.core import signing
from django.urls import reverse
from django.utils import timezone, translation

from notifications.email import send_templated_email

SALT = "hisn.accounts.verify-email"
MAX_AGE_SECONDS = 3 * 24 * 3600


def make_token(user):
    return signing.dumps({"u": user.pk, "e": user.email.lower()}, salt=SALT)


def read_token(token):
    try:
        return signing.loads(token, salt=SALT, max_age=MAX_AGE_SECONDS)
    except signing.BadSignature:
        return None


def send_verification(request, user):
    link = request.build_absolute_uri(reverse("accounts:verify_email", args=[make_token(user)]))
    send_templated_email(user.email, "verify_email", {"link": link, "username": user.get_username()},
                         translation.get_language())


def confirm(user, token):
    data = read_token(token)
    if not data or data.get("u") != user.pk or data.get("e") != user.email.lower():
        return False
    if not user.email_verified_at:
        user.email_verified_at = timezone.now()
        user.save(update_fields=["email_verified_at"])
    return True
