import json
import logging
import uuid

from django.conf import settings
from django.contrib import messages
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from organizations.tenancy import audit, owner_required, workspace_required

from . import entitlements, moyasar, services
from .forms import ConsentForm
from .models import CheckoutOrder, PaymentRecord, Subscription
from .plans import PLANS, PLANS_BY_CODE

logger = logging.getLogger(__name__)
WEBHOOK_MAX_BYTES = 64 * 1024


def _open_subscription(organization):
    return organization.subscriptions.filter(status__in=["initiated", "trialing", "active", "past_due", "paused"]).first()


@workspace_required()
def index(request):
    organization = request.organization
    return render(request, "billing/index.html", {
        "current_plan": entitlements.plan_for(organization),
        "plans": PLANS,
        "subscription": _open_subscription(organization),
        "payments": PaymentRecord.objects.filter(organization=organization)[:10],
        "orders": organization.checkout_orders.all()[:5],
        "billing_ready": moyasar.is_configured(),
        "is_owner": request.membership.is_owner,
        "usage": {
            "domains": entitlements.active_domain_count(organization),
            "members": entitlements.seats_used(organization),
            "reviews": entitlements.reviews_used_this_month(organization),
        },
        "synthetic_transitions": services.SYNTHETIC_TRANSITIONS if organization.is_demo else {},
    })


@owner_required
def checkout(request, plan_code):
    plan = PLANS_BY_CODE.get(plan_code)
    organization = request.organization
    if plan is None or not plan.is_paid:
        raise Http404
    if organization.is_demo:
        messages.info(request, _("Demo workspaces use simulated billing events. No payment is ever taken."))
        return redirect("billing:index")
    current = _open_subscription(organization)
    if current:
        messages.info(request, _("This workspace already has a subscription. Cancel it before choosing another plan."))
        return redirect("billing:index")
    ready = moyasar.is_configured(plan_code)
    form = ConsentForm(request.POST or None)
    if request.method == "POST" and ready and form.is_valid():
        order = CheckoutOrder.objects.create(
            organization=organization, plan_code=plan.code, amount_halalas=plan.amount_halalas,
            terms_version=settings.MOYASAR_TERMS_VERSION, consented_by=request.user, consented_at=timezone.now(),
        )
        base = settings.SITE_URL
        try:
            data = moyasar.create_subscription(
                order, request.user,
                success_url=f"{base}{reverse('billing:return')}?order={order.given_id}",
                back_url=f"{base}{reverse('billing:index')}",
                callback_url=f"{base}{reverse('billing:webhook')}",
            )
            with transaction.atomic():
                subscription = Subscription.objects.create(
                    organization=organization, plan_code=plan.code, provider_id=str(data["id"]),
                    status=data.get("status", "initiated") if data.get("status") in Subscription.Status.values else "initiated",
                    live=settings.MOYASAR_ENVIRONMENT == "live",
                )
                order.subscription = subscription
                order.checkout_url = moyasar.checkout_url_for(data)
                order.status = CheckoutOrder.Status.REDIRECTED
                order.save()
        except (moyasar.MoyasarError, KeyError, IntegrityError) as error:
            order.status = CheckoutOrder.Status.FAILED
            order.error_code = getattr(error, "code", type(error).__name__)[:40]
            order.save(update_fields=["status", "error_code"])
            logger.warning("checkout failed: %s", order.error_code)
            messages.error(request, _("The payment page could not be opened. Nothing was charged. Try again later."))
            return redirect("billing:index")
        audit(organization, request.user, "billing.checkout_started", plan.code, terms=order.terms_version)
        return redirect(order.checkout_url)
    return render(request, "billing/checkout.html", {
        "plan": plan, "form": form, "ready": ready,
        "merchant": settings.MOYASAR_MERCHANT_NAME, "terms_version": settings.MOYASAR_TERMS_VERSION,
        "tax_note": settings.MOYASAR_TAX_NOTE, "test_mode": settings.MOYASAR_ENVIRONMENT != "live",
    })


@workspace_required()
def checkout_return(request):
    order_id = request.GET.get("order", "")
    order = None
    if _valid_uuid(order_id):
        order = CheckoutOrder.objects.filter(organization=request.organization, given_id=order_id).select_related("subscription").first()
    if order is None or order.subscription is None:
        messages.info(request, _("We could not match this payment to an order. Your plan changes only after Moyasar confirms it."))
        return redirect("billing:index")
    try:
        subscription = services.reconcile(order.subscription)
    except moyasar.MoyasarError:
        messages.info(request, _("Moyasar has not confirmed the payment yet. This page updates once it does."))
        return redirect("billing:index")
    if subscription.grants_access:
        messages.success(request, _("Payment confirmed by Moyasar. Your plan is now active."))
    else:
        messages.info(request, _("Moyasar reports the subscription as: %(status)s. Your plan has not changed.")
                      % {"status": subscription.get_status_display()})
    return redirect("billing:index")


def _valid_uuid(value):
    try:
        uuid.UUID(str(value))
    except ValueError:
        return False
    return True


@owner_required
@require_POST
def refresh(request):
    subscription = _open_subscription(request.organization)
    if subscription:
        try:
            services.reconcile(subscription)
            messages.success(request, _("Subscription status refreshed from Moyasar."))
        except moyasar.MoyasarError:
            messages.error(request, _("Moyasar could not be reached. Try again later."))
    return redirect("billing:index")


@owner_required
def cancel(request):
    subscription = _open_subscription(request.organization)
    if subscription is None:
        return redirect("billing:index")
    if request.method == "POST":
        try:
            services.request_cancel(subscription, request.user)
        except moyasar.MoyasarError:
            messages.error(request, _("The cancellation could not be sent to Moyasar. Nothing changed. Try again later."))
            return redirect("billing:index")
        messages.success(request, _("Your plan stays active until the end of the paid period, then moves to Free. Your data is kept."))
        return redirect("billing:index")
    return render(request, "billing/cancel.html", {"subscription": subscription,
                                                   "plan": PLANS_BY_CODE.get(subscription.plan_code)})


@owner_required
@require_POST
def change_plan(request):
    subscription = _open_subscription(request.organization)
    plan_code = request.POST.get("plan", "")
    if subscription is None or plan_code not in PLANS_BY_CODE:
        raise Http404
    plan = PLANS_BY_CODE[plan_code]
    try:
        result = services.change_plan(subscription, plan_code, request.user)
    except services.PlanChangeAfterReactivationError:
        messages.error(request, _("Your subscription is set to renew. Check your billing status before retrying the plan change."))
    except services.PlanChangeError:
        messages.error(request, _("Plan changes are not available on this server yet. Nothing changed."))
    except moyasar.MoyasarError:
        messages.error(request, _("Moyasar did not accept the plan change. Nothing changed. Try again later."))
    else:
        end = subscription.current_period_end
        when = end.strftime("%Y-%m-%d") if end else _("the next renewal")
        text = {
            "queued": _("Your plan changes to %(plan)s on %(date)s. You pay the new price from then; nothing is charged now.") % {"plan": plan.name, "date": when},
            "cleared": _("The pending plan change was cancelled. You stay on %(plan)s.") % {"plan": plan.name},
            "to_free": _("Your plan stays active until the end of the paid period, then moves to Free. Your data is kept."),
            "applied": _("Simulated plan change applied. No money moved."),
        }[result]
        messages.success(request, text)
    return redirect("billing:index")


@owner_required
@require_POST
def simulate(request):
    organization = request.organization
    transition = request.POST.get("transition")
    plan_code = request.POST.get("plan", "business")
    if not organization.is_demo or transition not in services.SYNTHETIC_TRANSITIONS or plan_code not in ("essential", "business"):
        raise Http404
    services.simulate(organization, plan_code, transition, request.user)
    messages.success(request, _("Simulated billing event applied. No money moved."))
    return redirect("billing:index")


@csrf_exempt
@require_POST
def webhook(request):
    if len(request.body) > WEBHOOK_MAX_BYTES:
        return HttpResponseBadRequest()
    try:
        event = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        return HttpResponseBadRequest()
    if not isinstance(event, dict) or not event.get("id"):
        return HttpResponseBadRequest()
    if not services.verify_webhook_secret(event.get("secret_token")):
        logger.warning("webhook rejected: bad secret")
        return HttpResponse(status=401)
    services.handle_webhook(event)
    return HttpResponse(status=200)
