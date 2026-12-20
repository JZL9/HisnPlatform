from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext
from django.views.decorators.http import require_http_methods, require_POST

from consultants.decorators import consultant_required
from consultants.forms import BootstrapFormMixin
from core.demo_extras import DEMO_CONSULTANT
from core.flags import flag_required
from staff.decorators import staff_required

from . import payout_jobs, payouts
from .models import Payout, PayoutAccount


class PayoutAccountForm(BootstrapFormMixin, forms.Form):
    holder_name = forms.CharField(label=gettext_lazy("Account holder name"), max_length=140)
    bank_name = forms.CharField(label=gettext_lazy("Bank"), max_length=80)
    iban = forms.CharField(label=gettext_lazy("IBAN"), max_length=40,
                           help_text=gettext_lazy("Saudi IBAN, SA followed by 22 digits. Stored encrypted."),
                           widget=forms.TextInput(attrs={"autocomplete": "off", "dir": "ltr", "spellcheck": "false"}))

    mobile = forms.CharField(label=gettext_lazy("Mobile number"), max_length=20,
                             widget=forms.TextInput(attrs={"autocomplete": "tel", "dir": "ltr", "inputmode": "tel"}))
    city = forms.CharField(label=gettext_lazy("City"), max_length=60)

    def clean_iban(self):
        return payouts.normalize_iban(self.cleaned_data["iban"])

    def clean_mobile(self):
        return payouts.normalize_mobile(self.cleaned_data["mobile"])


@flag_required("marketplace")
@consultant_required
@require_http_methods(["GET", "POST"])
def consultant_payouts(request):
    if settings.DEMO_MODE_ENABLED and request.user.get_username() == DEMO_CONSULTANT:
        if request.method == "POST":
            raise PermissionDenied
        rows = Payout.objects.filter(ticket__consultant__user=request.user, ticket__organization__is_demo=True)
        return render(request, "tickets/consultant_payouts.html", {
            "payouts": rows.select_related("ticket").order_by("-created_at"), "demo_payouts": True,
        })
    account = PayoutAccount.objects.filter(user=request.user).first()
    form = PayoutAccountForm(request.POST or None, initial={
        "holder_name": account.holder_name, "bank_name": account.bank_name, "mobile": account.mobile,
        "city": account.city} if account else None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        payouts.save_account(request.user, data["holder_name"], data["bank_name"], data["iban"], data["mobile"],
                             data["city"])
        messages.success(request, _("Bank details saved."))
        return redirect("consultants:payouts")
    rows = Payout.objects.filter(ticket__consultant__user=request.user).select_related("ticket").order_by("-created_at")
    from billing.moyasar import payouts_configured

    return render(request, "tickets/consultant_payouts.html", {"account": account, "form": form, "payouts": rows,
                                                               "automatic": payouts_configured()},
                  status=400 if form.errors else 200)


@flag_required("marketplace")
@staff_required(platform_admin=True)
@require_http_methods(["GET", "POST"])
def staff_payouts(request):
    if request.method == "POST" and "recheck" in request.POST:
        try:
            payout_id = int(request.POST["recheck"])
        except ValueError:
            payout_id = 0
        if payout_jobs.recheck(request.user, payout_id):
            messages.success(request, _("HISN will ask Moyasar about this transfer again."))
        else:
            messages.error(request, _("This transfer is not waiting for a check."))
        return redirect("staff:payouts")
    if request.method == "POST":
        try:
            count = payouts.mark_paid(request.user, int(request.POST.get("consultant", 0)),
                                      request.POST.get("bank_reference", ""))
        except (ValidationError, ValueError) as error:
            messages.error(request, " ".join(getattr(error, "messages", [_("Check the form and try again.")])))
        else:
            messages.success(request, ngettext("%(count)s payout marked as paid.", "%(count)s payouts marked as paid.",
                                              count) % {"count": count})
        return redirect("staff:payouts")
    paid = Payout.objects.filter(status=Payout.Status.PAID).select_related(
        "ticket__consultant", "paid_by").order_by("-paid_at")[:50]
    from billing.moyasar import payouts_configured

    sending = Payout.objects.filter(status=Payout.Status.SENDING).select_related("ticket__consultant")
    return render(request, "tickets/staff_payouts.html", {"owed": payouts.owed_by_consultant(), "paid": paid,
                                                          "sending": sending, "automatic": payouts_configured()})


@flag_required("marketplace")
@staff_required(platform_admin=True)
@require_POST
def staff_payouts_export(request):
    response = HttpResponse(payouts.export_csv(request.user), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="hisn-payouts-{timezone.now():%Y%m%d}.csv"'
    response["Cache-Control"] = "no-store"
    return response
