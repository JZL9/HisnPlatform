import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from billing.entitlements import has_feature
from organizations.tenancy import workspace_required

from .forms import PreferenceForm, TelegramChatForm, TelegramCodeForm
from .models import Delivery, Notification
from .services import notify, preference_for, telegram_send


def _mine(request):
    return Notification.objects.filter(recipient=request.user, organization=request.organization)


@workspace_required()
def index(request):
    show = request.GET.get("show", "all")
    notifications = _mine(request).prefetch_related("deliveries")
    if show == "unread":
        notifications = notifications.filter(read_at__isnull=True)
    page = Paginator(notifications, 25).get_page(request.GET.get("page"))
    return render(request, "notifications/index.html", {"page": page, "show": show})


@workspace_required()
@require_POST
def open_notification(request, pk):
    notification = get_object_or_404(_mine(request), pk=pk)
    if notification.read_at is None:
        notification.read_at = timezone.now()
        notification.save(update_fields=["read_at"])
    target = notification.url or "/app/notifications/"
    if not url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        target = "/app/notifications/"
    return redirect(target)


@workspace_required()
@require_POST
def mark_all_read(request):
    _mine(request).filter(read_at__isnull=True).update(read_at=timezone.now())
    messages.success(request, _("All alerts marked as read."))
    return redirect("notifications:index")


@workspace_required()
def preferences(request):
    preference = preference_for(request.membership)
    organization = request.organization
    form = PreferenceForm(request.POST or None, instance=preference)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Alert settings saved."))
        return redirect("notifications:preferences")
    return render(request, "notifications/preferences.html", {
        "form": form,
        "preference": preference,
        "chat_form": TelegramChatForm(),
        "code_form": TelegramCodeForm(),
        "email_allowed": has_feature(organization, "email_alerts"),
        "telegram_allowed": has_feature(organization, "telegram"),
        "telegram_configured": bool(settings.TELEGRAM_BOT_TOKEN),
        "recent_deliveries": Delivery.objects.filter(notification__recipient=request.user,
                                                     notification__organization=organization)[:10],
    })


def _telegram_blocked(request):
    if request.organization.is_demo:
        return _("Demo workspaces cannot send external messages.")
    if not settings.TELEGRAM_BOT_TOKEN:
        return _("Telegram is not configured on this server.")
    if not has_feature(request.organization, "telegram"):
        return _("Telegram alerts are available on the Business plan.")
    return None


@workspace_required()
@require_POST
def telegram_start(request):
    blocked = _telegram_blocked(request)
    if blocked:
        messages.error(request, blocked)
        return redirect("notifications:preferences")
    form = TelegramChatForm(request.POST)
    if not form.is_valid():
        messages.error(request, form.errors["chat_id"][0])
        return redirect("notifications:preferences")
    preference = preference_for(request.membership)
    code = f"{secrets.randbelow(1_000_000):06d}"
    try:
        telegram_send(form.cleaned_data["chat_id"], f"HISN verification code: {code}")
    except Exception:
        messages.error(request, _("The bot could not message that chat. Start a chat with the bot first."))
        return redirect("notifications:preferences")
    preference.telegram_chat_id = form.cleaned_data["chat_id"]
    preference.telegram_code = code
    preference.telegram_code_expires_at = timezone.now() + timedelta(minutes=15)
    preference.telegram_verified_at = None
    preference.save()
    messages.success(request, _("A code was sent to your Telegram chat. Enter it below within 15 minutes."))
    return redirect("notifications:preferences")


@workspace_required()
@require_POST
def telegram_confirm(request):
    preference = preference_for(request.membership)
    form = TelegramCodeForm(request.POST)
    valid = (
        form.is_valid() and preference.telegram_code and preference.telegram_code_expires_at
        and preference.telegram_code_expires_at > timezone.now()
        and secrets.compare_digest(form.cleaned_data["code"].strip(), preference.telegram_code)
    )
    if not valid:
        messages.error(request, _("The code is wrong or expired."))
        return redirect("notifications:preferences")
    preference.telegram_code = ""
    preference.telegram_code_expires_at = None
    preference.telegram_verified_at = timezone.now()
    preference.telegram_enabled = True
    preference.save()
    messages.success(request, _("Telegram alerts are on. Messages contain no customer details, only a link to HISN."))
    return redirect("notifications:preferences")


@workspace_required()
@require_POST
def telegram_disconnect(request):
    preference = preference_for(request.membership)
    preference.telegram_enabled = False
    preference.telegram_chat_id = ""
    preference.telegram_verified_at = None
    preference.telegram_code = ""
    preference.save()
    messages.success(request, _("Telegram alerts turned off."))
    return redirect("notifications:preferences")


@workspace_required()
@require_POST
def send_test(request):
    created = notify(request.organization, "test", {}, "/app/notifications/",
                     f"test:{request.user.pk}:{timezone.now():%Y%m%d%H%M}", recipients=[request.user])
    if not created:
        messages.info(request, _("A test alert was already sent this minute."))
    elif request.organization.is_demo:
        messages.success(request, _("Test alert created in HISN. External delivery is skipped in demo workspaces."))
    else:
        messages.success(request, _("Test alert created and queued on your enabled channels."))
    return redirect("notifications:preferences")


@workspace_required()
def weekly_preview(request):
    """The Sunday email as it would read now, rendered in the app (and the only way to see it in a demo)."""
    from django.template.loader import render_to_string
    from django.urls import reverse

    from . import weekly

    summary = weekly.build(request.organization)
    context = {"summary": summary}
    if summary is not None:
        mail_context = {
            **summary, "site_url": settings.SITE_URL,
            "name": request.user.first_name or request.user.get_full_name() or request.user.get_username(),
            "app_url": settings.SITE_URL + reverse("core:overview"),
            "settings_url": settings.SITE_URL + reverse("notifications:preferences"),
        }
        context["subject"] = " ".join(render_to_string("emails/weekly_summary_subject.txt", mail_context).split())
        context["body"] = render_to_string("emails/weekly_summary.txt", mail_context).strip()
    return render(request, "notifications/weekly_preview.html", context)
