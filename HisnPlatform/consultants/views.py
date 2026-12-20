from functools import partial

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Avg, Case, Count, F, FloatField, Prefetch, Q, Sum, Value, When
from django.db.models.functions import Cast
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods, require_safe

from core.demo_extras import DEMO_CONSULTANT
from core.flags import flag_enabled, flag_required
from organizations.models import Role
from organizations.tenancy import workspace_required
from staff import permissions, services
from staff.decorators import staff_required
from staff.models import QueueItem, StaffGroup
from tickets.models import Payout, Rating, RatingReply, Ticket

from .decorators import consultant_required
from .forms import DecisionForm, DirectoryForm, ProfileForm
from .models import ConsultantProfile


VERIFICATION_KIND = "consultant_application"


@flag_required("marketplace")
@consultant_required
@require_safe
def overview(request):
    """The consultant's landing page: what is waiting, what is solved and what is earned."""
    from tickets.views import STATUS_GROUPS, group_counts, waiting_on_me

    profile = ConsultantProfile.objects.filter(user=request.user).first()
    if profile is None or profile.status != ConsultantProfile.Status.VERIFIED:
        return redirect("consultants:home")
    tickets = Ticket.objects.filter(consultant__user=request.user)
    counts = group_counts(tickets)
    open_count = counts["new"] + counts["quoted"] + counts["active"] + counts["review"] + counts["support"]
    payouts = Payout.objects.filter(ticket__consultant__user=request.user).aggregate(
        owed=Sum("net_halalas", filter=~Q(status=Payout.Status.PAID), default=0),
        paid=Sum("net_halalas", filter=Q(status=Payout.Status.PAID), default=0),
    )
    # The stored rating fields on the profile are not kept up to date; count the public ratings, as the directory does.
    rating = Rating.objects.filter(ticket__consultant=profile, visibility=Rating.Visibility.PUBLIC).aggregate(
        count=Count("pk"), average=Avg("stars"))
    labels = {key: label for key, label, _statuses in STATUS_GROUPS}
    return render(request, "consultants/overview.html", {
        "profile": profile, "counts": counts, "labels": labels, "rating": rating,
        "solved": tickets.filter(status=Ticket.Status.CLOSED).count(), "open_count": open_count,
        "payouts": payouts,
        "needs_reply": tickets.filter(waiting_on_me(True)).select_related("organization").order_by("waiting_since")[:6],
        "recent": tickets.select_related("organization").order_by("-updated_at")[:5],
    })


@consultant_required
@require_http_methods(["GET", "POST"])
def home(request):
    if not flag_enabled("marketplace"):
        if request.method == "POST":
            raise Http404
        return render(request, "consultants/home.html")
    demo_profile = settings.DEMO_MODE_ENABLED and request.user.get_username() == DEMO_CONSULTANT
    if request.method == "POST":
        with transaction.atomic():
            get_user_model().objects.select_for_update().get(pk=request.user.pk)
            profile = ConsultantProfile.objects.select_for_update().filter(user=request.user).first()
            if not demo_profile and profile and profile.status == ConsultantProfile.Status.PENDING:
                return HttpResponse(_("Your profile is already in review."), status=409)
            action = request.POST.get("action")
            if action not in {"save", "submit"}:
                return HttpResponseBadRequest(_("Choose how to save your profile."))
            form = ProfileForm(request.POST, request.FILES, instance=profile, demo_profile=demo_profile)
            if form.is_valid():
                profile = form.save(commit=False)
                profile.user = request.user
                profile.status = ConsultantProfile.Status.DRAFT
                profile.decision_reason = ""
                if demo_profile:
                    profile.status = ConsultantProfile.Status.VERIFIED
                elif action == "submit":
                    profile.status = ConsultantProfile.Status.PENDING
                profile.save()
                if demo_profile:
                    messages.success(request, _("Sample profile saved. It is visible in the demo directory."))
                elif action == "submit":
                    services.create_item(VERIFICATION_KIND, profile.display_name, subject=profile)
                return redirect("consultants:home")
    else:
        profile = ConsultantProfile.objects.filter(user=request.user).first()
        form = ProfileForm(instance=profile, demo_profile=demo_profile)
    return render(request, "consultants/profile.html", {"profile": profile, "form": form, "demo_profile": demo_profile})


def _directory(request, workspace=False):
    form = DirectoryForm(request.GET or None)
    public = Q(ticket__rating__visibility=Rating.Visibility.PUBLIC)
    profiles = ConsultantProfile.public().annotate(
        public_rating_count=Count("ticket__rating", filter=public),
        public_rating_average=Avg("ticket__rating__stars", filter=public),
    ).annotate(
        weighted_rating=Case(
            When(public_rating_count=0, then=Value(None)),
            default=(Cast("public_rating_average", FloatField()) * F("public_rating_count") + Value(30.0))
            / (F("public_rating_count") + Value(10.0)),
            output_field=FloatField(),
        ),
    ).prefetch_related(
        Prefetch("ticket_set", queryset=_recent_rated_tickets(), to_attr="recent_reviews"),
    )
    order = F("weighted_rating").desc(nulls_last=True)
    if form.is_valid():
        filters = form.cleaned_data
        if filters["specialty"]:
            profiles = profiles.filter(specialties__icontains=filters["specialty"])
        if filters["language"]:
            profiles = profiles.filter(languages__icontains=filters["language"])
        if filters["min_rating"] is not None:
            profiles = profiles.filter(weighted_rating__gte=filters["min_rating"])
        if filters["sort"] == "experience":
            order = F("years_experience").desc()
    page = Paginator(profiles.order_by(order, "-public_rating_count", "display_name", "pk"), 20).get_page(request.GET.get("page"))
    can_open = workspace and request.membership.role in {Role.OWNER, Role.ANALYST}
    return render(request, "consultants/directory.html", {
        "form": form, "page": page, "in_workspace": workspace, "can_open": can_open,
        "shell": "app_base.html" if workspace else "base.html",
    })


def _recent_rated_tickets():
    return Ticket.objects.filter(rating__visibility=Rating.Visibility.PUBLIC).select_related("rating").prefetch_related(
        Prefetch("rating__reply", queryset=RatingReply.objects.filter(visibility=Rating.Visibility.PUBLIC),
                 to_attr="public_reply"),
    ).order_by("-rating__created_at", "-pk")[:5]


@flag_required("marketplace")
@require_safe
def directory(request):
    return _directory(request)


@flag_required("marketplace")
@workspace_required()
@require_safe
def workspace_directory(request):
    return _directory(request, workspace=True)


@flag_required("marketplace")
@staff_required()
@require_http_methods(["GET", "POST"])
def review(request, pk):
    queue = StaffGroup.CONSULTANT_VERIFICATION
    if not permissions.can_view_queue(request.user, queue):
        raise PermissionDenied
    item = get_object_or_404(QueueItem, pk=pk, queue=queue, kind=VERIFICATION_KIND)
    profile = get_object_or_404(ConsultantProfile, pk=item.object_id)
    if request.method == "GET":
        services.audit_staff(request.user, "staff.view_customer_data", item, request=request)
    form = DecisionForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            profile = ConsultantProfile.objects.select_for_update().get(pk=profile.pk)
            item = QueueItem.objects.select_for_update().get(pk=item.pk)
            if not (permissions.is_lead(request.user, queue) or item.assignee_id == request.user.pk):
                raise PermissionDenied
            if item.status not in QueueItem.ACTIVE or profile.status != ConsultantProfile.Status.PENDING:
                return HttpResponse(_("This application has already been reviewed."), status=409)
            reason = form.cleaned_data["reason"]
            before = profile.status
            profile.status = form.cleaned_data["decision"]
            profile.decision_reason = reason
            profile.save(update_fields=["status", "decision_reason"])
            services.close_item(request.user, item, profile.status, reason, request=request)
            services.audit_staff(
                request.user, "consultant.verification_decided", profile,
                before={"status": before}, after={"status": profile.status}, reason=reason, request=request,
            )
            subject = _("HISN consultant profile decision")
            body = _("%(status)s\n\n%(reason)s") % {"status": profile.get_status_display(), "reason": reason}
            transaction.on_commit(partial(send_mail, subject, body, settings.DEFAULT_FROM_EMAIL, [profile.user.email]), robust=True)
        return redirect("staff:queue_item", queue=queue, pk=item.pk)
    can_decide = (
        item.status in QueueItem.ACTIVE and profile.status == ConsultantProfile.Status.PENDING
        and (permissions.is_lead(request.user, queue) or item.assignee_id == request.user.pk)
    )
    return render(request, "consultants/review.html", {
        "profile": profile, "item": item, "form": form, "can_decide": can_decide,
    }, status=400 if form.errors else 200)


@login_required
@require_safe
def photo(request, pk):
    """A consultant's photo. Public once verified; before that only the consultant and reviewing staff."""
    profile = get_object_or_404(ConsultantProfile.objects.only("pk", "user_id", "status", "photo", "photo_updated_at"), pk=pk)
    visible = (
        ConsultantProfile.public().filter(pk=pk).exists()
        or profile.user_id == request.user.pk
        or permissions.can_view_queue(request.user, StaffGroup.CONSULTANT_VERIFICATION)
    )
    if not visible or not profile.photo:
        raise Http404
    response = HttpResponse(bytes(profile.photo), content_type="image/webp")
    response["Cache-Control"] = "private, max-age=86400"
    response["Content-Disposition"] = 'inline; filename="photo.webp"'
    response["X-Content-Type-Options"] = "nosniff"
    return response
