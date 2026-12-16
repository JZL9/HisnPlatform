import io
import zipfile
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST, require_safe

from core.flags import flag_required
from integrations.crypto import CredentialsUnavailable
from organizations.tenancy import owner_required, workspace_required

from . import services
from .models import ExtensionDevice

CLIENT = Path(__file__).resolve().parent / "client"
TEXT_FILES = {".js", ".json", ".html", ".css"}


def _local_extension_path(request):
    if not settings.DEBUG or request.META.get("REMOTE_ADDR") not in {"127.0.0.1", "::1"}:
        return None
    if not settings.EXTENSION_LOCAL_PATH:
        return None
    path = (settings.BASE_DIR / settings.EXTENSION_LOCAL_PATH).resolve()
    return path if (path / "manifest.json").is_file() else None


@flag_required("extension")
@workspace_required()
@require_safe
def index(request):
    organization = request.organization
    seats = services.seats_for(organization)
    key = None
    if seats:
        try:
            key = services.ensure_key(organization, request.user).plain()
        except CredentialsUnavailable:
            key = None
    edge = "Edg/" in request.headers.get("User-Agent", "")
    store = settings.EXTENSION_EDGE_STORE_URL if edge else settings.EXTENSION_CHROME_STORE_URL
    return render(request, "extension/index.html", {
        "store_url": store, "store_name": "Edge" if edge else "Chrome",
        "local_extension_path": _local_extension_path(request),
        "browser_extensions_page": "edge://extensions" if edge else "chrome://extensions",
        "seats": seats, "key": key, "devices": services.active_devices(organization),
        "until": services.entitled_until(organization), "is_owner": request.membership.is_owner,
    })


@flag_required("extension")
@owner_required
@require_POST
def rotate(request):
    services.rotate_key(request.organization, request.user)
    messages.success(request, _("New key created. Browsers already activated keep working."))
    return redirect("extension:index")


@flag_required("extension")
@owner_required
@require_POST
def remove(request, pk):
    device = get_object_or_404(ExtensionDevice, pk=pk, organization=request.organization)
    services.revoke(device, request.user)
    messages.success(request, _("Device removed. Its seat is free again."))
    return redirect("extension:index")


def package(origin):
    """The extension as zip bytes, pointed at one HISN address."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(CLIENT.rglob("*")):
            if not path.is_file():
                continue
            name = path.relative_to(CLIENT).as_posix()
            if path.suffix in TEXT_FILES:
                archive.writestr(name, path.read_text(encoding="utf-8").replace("__HISN_ORIGIN__", origin))
            else:
                archive.write(path, name)
    return buffer.getvalue()


@flag_required("extension")
@workspace_required()
@require_safe
def download(request):
    """For browsers without a store listing yet: load it unpacked."""
    response = HttpResponse(package(f"{request.scheme}://{request.get_host()}"), content_type="application/zip")
    response["Content-Disposition"] = 'attachment; filename="hisn-site-guard.zip"'
    return response
