import logging

import segno
from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _lazy
from django.views.decorators.http import require_POST

from core.forms import BootstrapFormMixin
from notifications.email import send_templated_email

from . import ratelimit, routing, two_factor

logger = logging.getLogger(__name__)


class CodeForm(BootstrapFormMixin, forms.Form):
    code = forms.CharField(
        label=_lazy("Code"), max_length=40,
        help_text=_lazy("The 6-digit code from your authenticator app, or one of your recovery codes."),
        widget=forms.TextInput(attrs={"autocomplete": "one-time-code", "inputmode": "numeric", "autofocus": True,
                                      "dir": "ltr"}),
    )


def _tell(user, template):
    """Tell the account owner by email whenever two-step sign-in changes, in case it was not them."""
    try:
        send_templated_email(user.email, template, {"name": user.get_full_name() or user.get_username()})
    except Exception:
        logger.warning("two-factor notice email failed")


def _limited(request, user_pk):
    return ratelimit.hit_key(f"hisn-2fa:{user_pk}", two_factor.VERIFY_LIMIT, two_factor.VERIFY_WINDOW_SECONDS)


def verify(request):
    """Second step of signing in."""
    pending = two_factor.held(request)
    if pending is None:
        messages.info(request, _("Sign in again to continue."))
        return redirect("accounts:login")
    form = CodeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if _limited(request, pending["user"]):
            messages.error(request, _("Too many attempts. Wait 15 minutes and try again."))
            return render(request, "registration/two_factor_verify.html", {"form": form}, status=429)
        user = get_user_model().objects.filter(pk=pending["user"], is_active=True).first()
        how = two_factor.check(user, form.cleaned_data["code"]) if user else ""
        if how == two_factor.BROKEN:
            form.add_error("code", _("Authenticator codes cannot be checked right now. Sign in with one of your "
                                     "recovery codes, or contact HISN support."))
        elif how:
            two_factor.release(request)
            login(request, user, backend=pending["backend"])
            if how == "recovery":
                messages.warning(request, _("You used a recovery code. %(left)s are left; make new ones in Settings if "
                                            "you are running low.") % {"left": two_factor.recovery_left(user)})
            return redirect(routing.destination(user, pending.get("next"), request))
        else:
            form.add_error("code", _("That code did not work. Check the time on your phone and try again."))
    return render(request, "registration/two_factor_verify.html", {"form": form})


@login_required
def setup(request):
    user = request.user
    blocked = two_factor.blocked_for(user)
    if blocked or two_factor.is_on(user):
        return redirect("accounts:profile")
    if not two_factor.available():
        messages.error(request, _("Two-step sign-in is not available on this server yet."))
        return redirect("accounts:profile")
    try:
        device, uri = two_factor.start(user)
    except Exception:
        logger.exception("two-step setup could not start")
        messages.error(request, _("Two-step sign-in is not available on this server yet."))
        return redirect("accounts:profile")
    form = CodeForm(request.POST or None)
    form.fields["code"].help_text = _("The 6-digit code your authenticator app shows for HISN.")
    if request.method == "POST" and form.is_valid():
        if _limited(request, user.pk):
            messages.error(request, _("Too many attempts. Wait 15 minutes and try again."))
        else:
            codes = two_factor.confirm(user, form.cleaned_data["code"])
            if codes:
                _tell(user, "two_factor_on")
                return render(request, "accounts/recovery_codes.html", {"codes": codes, "first_time": True})
            form.add_error("code", _("That code did not work. Check the time on your phone and try again."))
    qr = segno.make(uri, error="m").svg_inline(scale=5, dark="#16241f", light="#ffffff")
    secret = uri.split("secret=")[1].split("&")[0]
    spaced = " ".join(secret[i:i + 4] for i in range(0, len(secret), 4))
    return render(request, "accounts/two_factor_setup.html", {"form": form, "qr": qr, "secret": spaced})


def _confirmed_action(request):
    form = CodeForm(request.POST)
    if not form.is_valid():
        return False
    if _limited(request, request.user.pk):
        messages.error(request, _("Too many attempts. Wait 15 minutes and try again."))
        return False
    how = two_factor.check(request.user, form.cleaned_data["code"])
    if how == two_factor.BROKEN:
        messages.error(request, _("Authenticator codes cannot be checked right now. Use one of your recovery codes."))
        return False
    if not how:
        messages.error(request, _("That code did not work. Nothing was changed."))
        return False
    return True


@login_required
@require_POST
def turn_off(request):
    if two_factor.is_on(request.user) and _confirmed_action(request):
        two_factor.turn_off(request.user)
        _tell(request.user, "two_factor_off")
        messages.success(request, _("Two-step sign-in is off. Your password alone now signs you in."))
    return redirect("accounts:profile")


@login_required
@require_POST
def recovery_codes(request):
    if two_factor.is_on(request.user) and _confirmed_action(request):
        codes = two_factor.new_recovery_codes(request.user)
        return render(request, "accounts/recovery_codes.html", {"codes": codes, "first_time": False})
    return redirect("accounts:profile")
