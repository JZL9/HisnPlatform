import logging

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from organizations.models import Membership, Organization, Role
from organizations.tenancy import SESSION_KEY, audit

from . import onboarding, ratelimit, routing, two_factor, verification
from .forms import CompanySignUpForm, ConsultantSignUpForm, LoginForm, ProfileForm, username_from_email
from .models import AccountType, User

logger = logging.getLogger(__name__)


def _start_session(request, user):
    login(request, user, backend="accounts.backends.EmailOrUsernameBackend")
    try:
        verification.send_verification(request, user)
        messages.success(request, _("Welcome to HISN. We sent a link to confirm your email."))
    except Exception:
        logger.warning("verification email failed")
        messages.warning(request, _("Your account is ready, but the confirmation email could not be sent. Resend it from Settings."))


def _rate_limited(request):
    """Sign-up: 10 attempts per hour per address (F05-5)."""
    if request.method == "POST" and ratelimit.hit("signup", request, limit=10, window_seconds=3600):
        return render(request, "registration/signup_limited.html", status=429)
    return None


def signup(request):
    """Chooser: two paths. ``?path=`` jumps straight to one; ``plan`` and ``domain`` are carried."""
    if request.user.is_authenticated:
        return redirect(routing.home_for(request.user))
    onboarding.remember(request, domain=request.GET.get("domain"), plan=request.GET.get("plan"))
    path = request.GET.get("path")
    if path == "company":
        return redirect("accounts:signup_company")
    if path == "consultant":
        return redirect("accounts:signup_consultant")
    return render(request, "registration/signup_choose.html")


def signup_company(request):
    if request.user.is_authenticated:
        return redirect(routing.home_for(request.user))
    limited = _rate_limited(request)
    if limited:
        return limited
    if request.method == "POST":
        form = CompanySignUpForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            onboarding.remember(request, domain=data["domain"], plan=data["plan"])
            with transaction.atomic():
                user = User.objects.create_user(
                    username=username_from_email(data["email"]), email=data["email"], password=data["password"],
                )
                organization = Organization.objects.create(name=data["company_name"], plan_code="free",
                                                           created_by=user)
                Membership.objects.create(organization=organization, user=user, role=Role.OWNER)
                audit(organization, user, "workspace.created", organization.name)
            _start_session(request, user)
            request.session[SESSION_KEY] = organization.pk
            return redirect("core:overview")
    else:
        form = CompanySignUpForm(initial={
            "plan": request.session.get(onboarding.PENDING_PLAN, ""),
            "domain": onboarding.pending_domain(request) or "",
        })
    return render(request, "registration/signup_company.html", {
        "form": form, "plan": onboarding.pending_plan(request), "domain": onboarding.pending_domain(request),
    })


def signup_consultant(request):
    if request.user.is_authenticated:
        return redirect(routing.home_for(request.user))
    limited = _rate_limited(request)
    if limited:
        return limited
    if request.method == "POST":
        form = ConsultantSignUpForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            first, _sep, last = data["full_name"].partition(" ")
            user = User.objects.create_user(
                username=username_from_email(data["email"]), email=data["email"], password=data["password"],
                first_name=first[:150], last_name=last[:150], account_type=AccountType.CONSULTANT,
            )
            request.session.pop(onboarding.PENDING_PLAN, None)
            request.session.pop(onboarding.PENDING_DOMAIN, None)
            _start_session(request, user)
            return redirect("consultants:home")
    else:
        form = ConsultantSignUpForm()
    return render(request, "registration/signup_consultant.html", {"form": form})


class SignInView(auth_views.LoginView):
    """One sign-in page for every account type; each lands in its own area (UX4)."""

    authentication_form = LoginForm
    redirect_authenticated_user = True

    def get_success_url(self):
        return routing.destination(self.request.user, self.get_redirect_url(), self.request)

    def form_valid(self, form):
        user = form.get_user()
        if not user.is_platform_staff and two_factor.is_on(user):
            # The password was right; the session starts only after the second step.
            two_factor.hold(self.request, user, self.get_redirect_url())
            return redirect("accounts:login_verify")
        return super().form_valid(form)


@login_required
def after_login(request):
    return redirect(routing.destination(request.user, request.GET.get("next"), request))


@login_required
def verify_email(request, token):
    if verification.confirm(request.user, token):
        messages.success(request, _("Your email address is confirmed."))
    else:
        messages.error(request, _("This confirmation link is invalid or has expired."))
    return redirect("accounts:profile")


@login_required
@require_POST
def resend_verification(request):
    if request.user.email_verified_at:
        messages.info(request, _("Your email address is already confirmed."))
    else:
        try:
            verification.send_verification(request, request.user)
            messages.success(request, _("A new confirmation link was sent."))
        except Exception:
            logger.warning("verification email failed")
            messages.error(request, _("The email could not be sent. Try again later."))
    return redirect("accounts:profile")


@login_required
def profile(request):
    if request.method == "POST":
        form = ProfileForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, _("Your profile was saved."))
            return redirect("accounts:profile")
    else:
        form = ProfileForm(instance=request.user)
    from .two_factor_views import CodeForm

    return render(request, "accounts/profile.html", {
        "form": form,
        "two_step_on": two_factor.is_on(request.user),
        "two_step_blocked": two_factor.blocked_for(request.user),
        "recovery_left": two_factor.recovery_left(request.user),
        "code_form": CodeForm(auto_id="twoStep_%s"),
    })
