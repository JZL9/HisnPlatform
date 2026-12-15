from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class EmailOrUsernameBackend(ModelBackend):
    """Sign in with an email address or, for older accounts, a username."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username and "@" in username:
            user_model = get_user_model()
            match = user_model.objects.filter(email__iexact=username.strip()).order_by("pk").first()
            if match is None:
                # Same cost as a real check, so timing does not reveal which emails exist.
                user_model().set_password(password)
                return None
            username = match.get_username()
        return super().authenticate(request, username=username, password=password, **kwargs)
