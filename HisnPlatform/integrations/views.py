from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from billing.entitlements import has_feature
from core.jobs import enqueue
from domains.controls import CONTROLS, REASONS
from findings.models import Finding
from organizations.tenancy import audit, owner_required, worker_required, workspace_required

from . import crypto, services
from .connectors import ConnectorError
from .connectors import microsoft as microsoft_connector
from .connectors.cloudflare import CloudflareConnector
from .forms import CloudflareConnectForm
from .models import ProviderConnection

FLOW_SESSION_KEY = "hisn_microsoft_flow"

ERROR_MESSAGES = {
    "token_rejected": gettext_lazy("The provider rejected the stored credentials. They may have been revoked."),
    "token_inactive": gettext_lazy("The token is not active."),
    "forbidden": gettext_lazy("The token or consent does not include the read permission HISN needs."),
    "throttled": gettext_lazy("The provider asked us to slow down. HISN will retry automatically."),
    "unreachable": gettext_lazy("The provider could not be reached. HISN will retry automatically."),
    "provider_error": gettext_lazy("The provider returned an error."),
    "credentials_unavailable": gettext_lazy("Stored credentials are unavailable. Reconnect the service."),
    "no_secure_score": gettext_lazy("Microsoft returned no Secure Score for this tenant. The subscription may not support it."),
    "consent_denied": gettext_lazy("Consent was denied. An administrator of the Microsoft 365 tenant must approve read access."),
    "personal_account": gettext_lazy("Personal Microsoft accounts are not supported. Sign in with a work or school account."),
    "state_mismatch": gettext_lazy("The sign-in response did not match this request. Start again."),
    "sign_in_failed": gettext_lazy("Microsoft sign-in did not complete."),
    "audience_mismatch": gettext_lazy("The sign-in response was not issued for HISN."),
    "issuer_mismatch": gettext_lazy("The sign-in response came from an unexpected issuer."),
    "zone_mismatch": gettext_lazy("This Cloudflare zone does not match the verified domain you chose."),
    "invalid_zone_id": gettext_lazy("The zone ID is not valid."),
}


def error_message(code):
    return ERROR_MESSAGES.get(code, ERROR_MESSAGES["provider_error"])


def _connection(request, pk):
    return get_object_or_404(ProviderConnection, pk=pk, organization=request.organization)


def _active(organization, provider):
    return organization.connections.exclude(status=ProviderConnection.Status.REVOKED).filter(provider=provider).first()


@workspace_required()
def index(request):
    organization = request.organization
    cards = []
    for provider, label in ProviderConnection.Provider.choices:
        feature = "cloudflare_live" if provider == "cloudflare" else "microsoft_live"
        live_ready = microsoft_connector.is_configured() if provider == "microsoft365" else True
        cards.append({
            "provider": provider,
            "label": label,
            "connection": _active(organization, provider),
            "plan_allows_live": has_feature(organization, feature) and not organization.is_demo,
            "live_ready": live_ready and crypto.is_configured(),
        })
    return render(request, "integrations/index.html", {"cards": cards})


@owner_required
@require_POST
def connect_sample(request, provider):
    if provider not in ProviderConnection.Provider.values:
        return redirect("integrations:index")
    organization = request.organization
    if _active(organization, provider):
        messages.info(request, _("This service already has a connection. Disconnect it first."))
        return redirect("integrations:index")
    domain = organization.domains.filter(status="verified").first()
    try:
        with transaction.atomic():
            connection = ProviderConnection.objects.create(
                organization=organization, provider=provider, mode=ProviderConnection.Mode.FIXTURE,
                status=ProviderConnection.Status.CONNECTED, created_by=request.user, domain=domain,
                external_name=_("sample tenant") if provider == "microsoft365" else "najd-trading.example",
                fixture_state="initial",
            )
    except IntegrityError:
        return redirect("integrations:index")
    services.sync(connection)
    audit(organization, request.user, "connection.sample_created", provider)
    messages.success(request, _("Sample connection created. Results are clearly labeled as sample data."))
    return redirect("integrations:detail", pk=connection.pk)


@owner_required
@sensitive_post_parameters("token")
def connect_cloudflare(request):
    organization = request.organization
    if not has_feature(organization, "cloudflare_live") or organization.is_demo:
        messages.error(request, _("Live Cloudflare is available on the Essential plan and above."))
        return redirect("integrations:index")
    if not crypto.is_configured():
        messages.error(request, _("Secure credential storage is not configured on this server yet."))
        return redirect("integrations:index")
    if _active(organization, "cloudflare"):
        messages.info(request, _("This service already has a connection. Disconnect it first."))
        return redirect("integrations:index")
    form = CloudflareConnectForm(request.POST or None, organization=organization)
    if request.method == "POST" and form.is_valid():
        domain = form.cleaned_data["domain"]
        connector = CloudflareConnector(form.cleaned_data["token"], form.cleaned_data["zone_id"])
        try:
            zone = connector.verify()
        except ConnectorError as error:
            form.add_error(None, error_message(error.code))
        else:
            if zone["zone_name"] != domain.name:
                form.add_error(None, error_message("zone_mismatch"))
            else:
                connection = ProviderConnection.objects.create(
                    organization=organization, provider="cloudflare", mode=ProviderConnection.Mode.LIVE,
                    status=ProviderConnection.Status.CONNECTED, domain=domain,
                    external_id=form.cleaned_data["zone_id"], external_name=zone["zone_name"],
                    encrypted_credentials=crypto.encrypt({"token": form.cleaned_data["token"]}),
                    created_by=request.user,
                )
                audit(organization, request.user, "connection.created", "cloudflare", zone=zone["zone_name"])
                enqueue("sync_connection", organization, {"connection": connection.pk}, dedupe_key=f"sync:{connection.pk}")
                messages.success(request, _("Cloudflare connected read-only. The first sync is queued."))
                return redirect("integrations:detail", pk=connection.pk)
    return render(request, "integrations/cloudflare_connect.html", {"form": form})


@owner_required
def connect_microsoft(request):
    organization = request.organization
    if not has_feature(organization, "microsoft_live") or organization.is_demo:
        messages.error(request, _("Live Microsoft 365 is available on the Business plan."))
        return redirect("integrations:index")
    if not microsoft_connector.is_configured() or not crypto.is_configured():
        messages.error(request, _("The Microsoft app registration is not configured on this server yet."))
        return redirect("integrations:index")
    if _active(organization, "microsoft365"):
        messages.info(request, _("This service already has a connection. Disconnect it first."))
        return redirect("integrations:index")
    if request.method != "POST":
        return render(request, "integrations/microsoft_connect.html")
    flow = microsoft_connector.start_flow()
    request.session[FLOW_SESSION_KEY] = {"flow": flow, "organization": organization.pk}
    return redirect(flow["auth_uri"])


@owner_required
def microsoft_callback(request):
    stored = request.session.pop(FLOW_SESSION_KEY, None)
    organization = request.organization
    if not stored or stored.get("organization") != organization.pk:
        messages.error(request, error_message("state_mismatch"))
        return redirect("integrations:index")
    try:
        result = microsoft_connector.finish_flow(stored["flow"], request.GET.dict())
    except ConnectorError as error:
        if error.code == "consent_denied":
            ProviderConnection.objects.filter(organization=organization, provider="microsoft365",
                                              status=ProviderConnection.Status.PENDING).delete()
        audit(organization, request.user, "connection.failed", "microsoft365", code=error.code)
        messages.error(request, error_message(error.code))
        return redirect("integrations:index")
    tenant_id = result.pop("tenant_id")
    try:
        connection = ProviderConnection.objects.create(
            organization=organization, provider="microsoft365", mode=ProviderConnection.Mode.LIVE,
            status=ProviderConnection.Status.CONNECTED, external_id=tenant_id, external_name=tenant_id[:8],
            encrypted_credentials=crypto.encrypt(result), created_by=request.user,
        )
    except IntegrityError:
        messages.info(request, _("This service already has a connection. Disconnect it first."))
        return redirect("integrations:index")
    audit(organization, request.user, "connection.created", "microsoft365", tenant=tenant_id)
    enqueue("sync_connection", organization, {"connection": connection.pk}, dedupe_key=f"sync:{connection.pk}")
    messages.success(request, _("Microsoft 365 connected read-only. The first sync is queued."))
    return redirect("integrations:detail", pk=connection.pk)


@workspace_required()
def detail(request, pk):
    connection = _connection(request, pk)
    snapshot = connection.latest_snapshot
    findings = Finding.objects.filter(organization=request.organization, connection=connection).order_by("status")
    observations = connection.observations.filter(checked_at=snapshot.fetched_at) if snapshot else []
    return render(request, "integrations/detail.html", {
        "connection": connection,
        "snapshot": snapshot,
        "observations": observations,
        "findings": findings[:50],
        "controls": CONTROLS,
        "reasons": REASONS,
        "error_text": error_message(connection.last_error_code) if connection.last_error_code else "",
    })


@worker_required
@require_POST
def sync_now(request, pk):
    connection = _connection(request, pk)
    if connection.status == ProviderConnection.Status.REVOKED:
        messages.error(request, _("This connection was disconnected."))
        return redirect("integrations:detail", pk=pk)
    if connection.mode == ProviderConnection.Mode.FIXTURE:
        services.sync(connection)
        messages.success(request, _("Sample data synced."))
    else:
        enqueue("sync_connection", request.organization, {"connection": connection.pk}, dedupe_key=f"sync:{connection.pk}")
        messages.success(request, _("Sync queued."))
    return redirect("integrations:detail", pk=pk)


@owner_required
@require_POST
def check_permissions(request, pk):
    connection = _connection(request, pk)
    _result, error = services.check_permissions(connection)
    if error:
        messages.error(request, error_message(error))
    else:
        messages.success(request, _("Permissions look correct. HISN can read the supported settings."))
    return redirect("integrations:detail", pk=pk)


@owner_required
def revoke(request, pk):
    connection = _connection(request, pk)
    if request.method == "POST":
        services.revoke(connection)
        audit(request.organization, request.user, "connection.revoked", connection.provider)
        messages.success(request, _("Disconnected. Stored credentials were deleted and syncing stopped."))
        return redirect("integrations:index")
    return render(request, "integrations/revoke.html", {"connection": connection})


@worker_required
@require_POST
def set_fixture(request, pk):
    connection = _connection(request, pk)
    state = request.POST.get("state")
    if connection.mode != ProviderConnection.Mode.FIXTURE or state not in {"initial", "corrected", "stale"}:
        messages.error(request, _("Sample data can only be changed on sample connections."))
        return redirect("integrations:detail", pk=pk)
    if state == "stale":
        from datetime import timedelta

        from django.utils import timezone

        connection.last_success_at = timezone.now() - timedelta(days=3)
        connection.save(update_fields=["last_success_at"])
        messages.info(request, _("The sample connection now looks stale. Sync to recover it."))
    else:
        connection.fixture_state = state
        connection.save(update_fields=["fixture_state"])
        messages.success(request, _("Sample settings changed. Sync to verify the change."))
    return redirect("integrations:detail", pk=pk)
