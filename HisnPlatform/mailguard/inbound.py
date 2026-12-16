"""Inbound webhook for forwarded reports. The mail relay posts the raw message here."""
import hmac

from django.conf import settings
from django.http import Http404, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from core.flags import flag_enabled

from .reporting import MAX_BYTES, ReportRejected, handle_inbound


@csrf_exempt  # machine-to-machine; authenticated by the shared secret below instead
@require_POST
def report_phish(request):
    secret = settings.MAILGUARD_INBOUND_SECRET
    if not flag_enabled("mailguard") or not secret:
        raise Http404
    given = request.headers.get("X-HISN-Inbound-Secret", "")
    if not hmac.compare_digest(given.encode(), secret.encode()):
        return HttpResponse(status=401)
    if int(request.headers.get("Content-Length") or 0) > MAX_BYTES:
        return HttpResponse(status=413)
    try:
        handle_inbound(request.headers.get("X-HISN-Recipient", ""), request.body)
    except ReportRejected as rejection:
        # 202 for rejections the sender cannot fix, so relays do not retry forever.
        return HttpResponse(rejection.code, status=413 if rejection.code == "too_large" else 202,
                            content_type="text/plain")
    return HttpResponse("ok", status=202, content_type="text/plain")
