import re

from django import forms
from django.utils.translation import gettext_lazy as _

from core.forms import BootstrapFormMixin

from .models import NotificationPreference


class PreferenceForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = NotificationPreference
        fields = ["email_enabled", "weekly_summary", "expiry_reminder_days", "telegram_enabled"]
        help_texts = {"weekly_summary": _("Sunday morning: your score, what was fixed and the next three things to do.")}

    def clean_expiry_reminder_days(self):
        value = self.cleaned_data["expiry_reminder_days"]
        if not 1 <= value <= 90:
            raise forms.ValidationError(_("Choose between 1 and 90 days."))
        return value


class TelegramChatForm(BootstrapFormMixin, forms.Form):
    chat_id = forms.CharField(label=_("Your Telegram chat ID"), max_length=32,
                              help_text=_("Start a chat with the HISN bot first, then enter your numeric chat ID."))

    def clean_chat_id(self):
        value = self.cleaned_data["chat_id"].strip()
        if not re.fullmatch(r"-?\d{5,20}", value):
            raise forms.ValidationError(_("A chat ID contains digits only."))
        return value


class TelegramCodeForm(BootstrapFormMixin, forms.Form):
    code = forms.CharField(label=_("Code sent by the bot"), max_length=8)
