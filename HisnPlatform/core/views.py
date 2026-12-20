import logging
from datetime import date, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.core.mail import EmailMessage
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from accounts import onboarding
from accounts.ratelimit import hit
from billing import entitlements
from billing.plans import PLANS, yearly_prices_exist
from core import charts, setup_checklist
from core.forms import ContactForm
from core.flags import flag_enabled
from domains.models import CheckRun
from findings.models import Finding, FindingEvent
from organizations.tenancy import SESSION_KEY, workspace_required

DEMO_USERS = {"owner": "demo-owner", "analyst": "demo-analyst", "viewer": "demo-viewer",
              "consultant": "demo-consultant"}


def _pricing_context():
    return {
        "plans": PLANS,
        "compare_rows": entitlements.compare_table(),
        "show_yearly": yearly_prices_exist(),
    }


def home(request):
    if not flag_enabled("landing_v2"):
        return render(request, "core/home.html")
    return render(request, "core/landing.html", _pricing_context())


def how_it_works(request):
    return render(request, "core/how_it_works.html")


def pricing(request):
    return render(request, "core/pricing.html", _pricing_context())


def styleguide(request):
    """Staff with a verified second factor only; everyone else gets 404 (F05-1)."""
    from staff.permissions import is_active_staff

    if not (is_active_staff(request.user) and getattr(request, "staff_2fa_ok", False)):
        raise Http404
    context = _pricing_context()
    context["swatches"] = ("emerald", "emerald-strong", "sand", "sand-soft", "charcoal", "paper", "surface",
                           "line", "muted", "success", "warning", "danger", "focus")
    context["icon_names"] = ("lock", "check", "shield", "scan", "mail", "user-check", "wrench", "arrow", "building")
    return render(request, "core/styleguide.html", context)


@require_safe
def about(request):
    return render(request, "core/about.html")


CONTACT_LIMIT = 5  # messages per address per hour


@require_http_methods(["GET", "POST"])
def contact(request):
    form = ContactForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if form.cleaned_data.get("website"):
            return redirect("core:contact_sent")  # A bot filled the hidden field: drop it quietly.
        if hit("contact", request, CONTACT_LIMIT, 3600):
            form.add_error(None, _("Too many messages from this connection. Try again in an hour."))
        else:
            sent = form.save()
            _notify_team(sent)
            return redirect("core:contact_sent")
    return render(request, "core/contact.html", {"form": form})


@require_safe
def contact_sent(request):
    return render(request, "core/contact.html", {"sent": True})


def _notify_team(message):
    email = EmailMessage(
        subject=f"[HISN] {message.get_topic_display()}: {message.name}",
        body=f"{message.name} <{message.email}>\n\n{message.message}",
        to=[settings.CONTACT_INBOX],
        reply_to=[message.email],
    )
    try:
        email.send()
    except Exception:  # The message is saved; a mail outage must not lose it or show an error.
        logging.getLogger(__name__).exception("contact email not sent for message %s", message.pk)


def privacy(request):
    return render(request, "core/privacy.html")


def terms(request):
    return render(request, "core/terms.html")


def demo(request):
    if settings.HOSTED_DEMO_URL:
        return redirect(settings.HOSTED_DEMO_URL)
    available = settings.DEMO_MODE_ENABLED and get_user_model().objects.filter(username__in=DEMO_USERS.values()).exists()
    return render(request, "core/demo.html", {"demo_available": available})


@require_POST
def demo_login(request):
    if not settings.DEMO_MODE_ENABLED:
        raise Http404
    username = DEMO_USERS.get(request.POST.get("role", ""))
    user = get_user_model().objects.filter(username=username, is_active=True).first() if username else None
    if user is None:
        messages.error(request, _("The demo data has not been loaded on this server."))
        return redirect("core:demo")
    if user.account_type == "consultant":  # consultants have no workspace
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        messages.info(request, _("You are in the demo as a consultant. Everything here is sample data."))
        from accounts.routing import home_for

        return redirect(home_for(user))
    membership = user.memberships.filter(organization__is_demo=True).select_related("organization").order_by("organization__created_at").first()
    if membership is None:
        messages.error(request, _("The demo data has not been loaded on this server."))
        return redirect("core:demo")
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    request.session[SESSION_KEY] = membership.organization_id
    messages.info(request, _("You are in the demo workspace as %(role)s. Everything here is sample data.")
                  % {"role": membership.get_role_display()})
    return redirect("core:overview")


def _workspace_score(domains):
    """Average of each domain's latest scored check, with the lowest coverage among them."""
    scored = [row["run"] for row in domains if row["run"] and row["run"].score is not None]
    if not scored:
        return None
    return {
        "value": round(sum(run.score for run in scored) / len(scored)),
        "coverage": min(run.coverage or 0 for run in scored),
        "domains": len(scored),
    }


def _next_actions(request, organization, domains, top_findings):
    """The most useful next steps, in priority order. Owner-only steps are left out for other roles."""
    is_owner = request.membership.role == "owner"
    actions = []
    pending_plan = onboarding.pending_plan(request)
    if is_owner and pending_plan and not entitlements.plan_for(organization).is_paid and not organization.is_demo:
        actions.append({"kind": "upgrade", "url": reverse("billing:index"),
                        "text": _("Finish the %(plan)s upgrade") % {"plan": pending_plan.name}})
    if not request.user.email_verified_at and not organization.is_demo:
        actions.append({"kind": "email", "url": reverse("accounts:profile"),
                        "text": _("Confirm your email address")})
    if is_owner and not domains:
        pending = onboarding.pending_domain(request)
        text = (_("Add %(domain)s and prove you own it") % {"domain": pending}) if pending else _("Add your company domain")
        actions.append({"kind": "domain", "url": reverse("domains:create"), "text": text})
    for row in domains:
        if is_owner and not row["domain"].is_verified:
            actions.append({"kind": "verify", "url": reverse("domains:detail", args=[row["domain"].pk]),
                            "text": _("Prove you own %(domain)s") % {"domain": row["domain"].display_name}})
    for finding in top_findings:
        actions.append({"kind": "finding", "url": reverse("findings:detail", args=[finding.pk]),
                        "text": finding.title, "severity": finding.severity})
    return actions


def _phishing_summary(request, organization):
    """Latest phishing-test results for the dashboard. Names are shown only to owners and analysts."""
    from awareness.models import Campaign, Target
    from core.flags import flag_enabled
    from organizations.models import Role

    if not flag_enabled("awareness") or request.membership.role not in (Role.OWNER, Role.ANALYST):
        return None
    campaign = Campaign.objects.filter(organization=organization).exclude(status=Campaign.Status.DRAFT).first()
    if campaign is None:
        return {"campaign": None}
    targets = campaign.targets.all()
    totals = targets.aggregate(total=Count("pk"), clicked=Count("clicked_at"), reported=Count("reported_at"))
    rate = round(100 * totals["clicked"] / totals["total"]) if totals["total"] else 0
    fell = Target.objects.filter(campaign__organization=organization, clicked_at__isnull=False,
                                 reported_at__isnull=True).select_related("campaign").order_by("-clicked_at")[:5]
    return {"campaign": campaign, "totals": totals, "rate": rate, "fell": fell}


@workspace_required()
def overview(request):
    organization = request.organization
    open_findings = Finding.objects.filter(organization=organization, status__in=Finding.OPEN_STATES)
    counts = open_findings.aggregate(
        total=Count("pk"),
        critical=Count("pk", filter=Q(severity="critical")),
        high=Count("pk", filter=Q(severity="high")),
        medium=Count("pk", filter=Q(severity="medium")),
        low=Count("pk", filter=Q(severity__in=["low", "info"])),
        overdue=Count("pk", filter=Q(due_date__lt=timezone.localdate())),
        awaiting=Count("pk", filter=Q(status=Finding.Status.AWAITING)),
        mine=Count("pk", filter=Q(assignee=request.user)),
    )
    domains = []
    for domain in organization.domains.all():
        run = domain.runs.filter(status__in=[CheckRun.Status.COMPLETE, CheckRun.Status.PARTIAL]).first()
        domains.append({"domain": domain, "run": run})
    severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    top = sorted(open_findings.select_related("assignee")[:200], key=lambda f: (severity_order.get(f.severity, 9), f.due_date or date.max))[:5]
    context = {
        "counts": counts,
        "domains": domains,
        "top_findings": top,
        "connections": organization.connections.exclude(status="revoked"),
        "open_reviews": organization.review_cases.exclude(status__in=["closed", "escalated"]).count(),
        "recent_events": FindingEvent.objects.filter(organization=organization).select_related("finding", "actor")[:8],
        "plan": entitlements.plan_for(organization),
        "reviews_remaining": entitlements.reviews_remaining(organization),
    }
    context["phishing"] = _phishing_summary(request, organization)
    context["score"] = _workspace_score(domains)
    context["setup"] = setup_checklist.checklist(request, organization)
    actions = _next_actions(request, organization, domains, top)
    if context["setup"]:
        actions = [action for action in actions if action["kind"] not in setup_checklist.SETUP_KINDS]
    context["next_actions"] = actions[:3]
    context.update(_dashboard_charts(organization, domains, counts, context["score"], context["phishing"]))
    return render(request, "core/overview.html", context)


def _dashboard_charts(organization, domains, counts, score, phishing):
    """Geometry for the overview charts, all from data the page already shows."""
    since = timezone.now() - timedelta(weeks=12)
    runs = {}
    for run in CheckRun.objects.filter(domain__organization=organization, score__isnull=False, created_at__gte=since,
                                       status__in=[CheckRun.Status.COMPLETE, CheckRun.Status.PARTIAL]).only(
            "domain_id", "score", "created_at"):
        runs.setdefault(run.domain_id, []).append(run)
    domain_meters = []
    for row in domains:
        run = row["run"]
        value = run.score if run and run.score is not None else None
        domain_meters.append({**row, "score": value, "width": charts.meter(value or 0), "tone": charts.tone(value)})
    return {
        "score_tone": charts.tone(score["value"]) if score else None,
        "score_width": charts.meter(score["value"]) if score else 0,
        "fortress": charts.fortress(score["value"]) if score else None,
        "trend": charts.score_trend(runs),
        "split": charts.severity_split(counts),
        "domain_meters": domain_meters,
        "phish_width": charts.meter(phishing["rate"]) if phishing and phishing.get("campaign") else 0,
    }


def healthz(request):
    """Liveness and database check for the load balancer. No session, no auth, no cookies."""
    from django.db import connection
    from django.http import JsonResponse

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:  # noqa: BLE001 - any database failure means "not ready"
        return JsonResponse({"status": "error", "database": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})


ROBOTS_TXT = """User-agent: *
Disallow: /app/
Disallow: /accounts/
Disallow: /staff/
Disallow: /consultant/
Disallow: /demo/
Disallow: /healthz/
Disallow: /i18n/
Allow: /
"""


def robots_txt(request):
    from django.http import HttpResponse

    return HttpResponse(ROBOTS_TXT, content_type="text/plain; charset=utf-8")


def security_txt(request):
    """RFC 9116. Only served once HISN_SECURITY_CONTACT is set; Expires rolls forward 180 days."""
    from datetime import timedelta

    from django.conf import settings
    from django.http import Http404, HttpResponse
    from django.utils import timezone

    contact = getattr(settings, "SECURITY_CONTACT", "")
    if not contact:
        raise Http404
    expires = (timezone.now() + timedelta(days=180)).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
    body = (
        f"Contact: {contact}\n"
        f"Expires: {expires}\n"
        "Preferred-Languages: ar, en\n"
        f"Canonical: {request.build_absolute_uri('/.well-known/security.txt')}\n"
    )
    return HttpResponse(body, content_type="text/plain; charset=utf-8")


@workspace_required(roles=("owner",))
@require_POST
def hide_setup(request):
    organization = request.organization
    organization.setup_hidden_at = timezone.now()
    organization.save(update_fields=["setup_hidden_at"])
    messages.info(request, _("The getting-started list is hidden. Everything on it is still in the menu."))
    return redirect("core:overview")
