import logging

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from billing import entitlements
from notifications.email import send_templated_email

from .forms import DeleteWorkspaceForm, InvitationForm, OrganizationForm, OrganizationSettingsForm, RoleForm
from .models import Invitation, Membership, Organization, Role
from .tenancy import (
    SESSION_KEY,
    audit,
    company_account_required,
    memberships_for,
    owner_required,
    workspace_required,
)

logger = logging.getLogger(__name__)


@company_account_required
def create(request):
    if request.method == "POST":
        form = OrganizationForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                organization = form.save(commit=False)
                organization.created_by = request.user
                organization.plan_code = "free"
                organization.save()
                Membership.objects.create(organization=organization, user=request.user, role=Role.OWNER)
                audit(organization, request.user, "workspace.created", organization.name)
            request.session[SESSION_KEY] = organization.pk
            messages.success(request, _("Your workspace is ready on the Free plan. Add your first domain next."))
            return redirect("core:overview")
    else:
        form = OrganizationForm()
    return render(request, "organizations/create.html", {"form": form})


@company_account_required
@require_POST
def switch(request):
    membership = memberships_for(request.user).filter(organization_id=request.POST.get("organization")).first()
    if membership is None:
        messages.error(request, _("You are not a member of that workspace."))
    else:
        request.session[SESSION_KEY] = membership.organization_id
        messages.info(request, _("Switched to %(name)s.") % {"name": membership.organization.name})
    return redirect("core:overview")


@workspace_required()
def index(request):
    organization = request.organization
    members = organization.memberships.select_related("user").order_by("role", "user__username")
    invitations = organization.invitations.filter(accepted_at__isnull=True, revoked_at__isnull=True)
    form = InvitationForm(organization=organization) if request.membership.is_owner else None
    context = {
        "members": members,
        "invitations": invitations,
        "form": form,
        "seats_used": entitlements.seats_used(organization),
        "seat_limit": entitlements.member_limit(organization),
        "can_invite": entitlements.can_add_member(organization),
        "roles": Role.choices,
    }
    return render(request, "organizations/index.html", context)


@owner_required
@require_POST
def invite(request):
    organization = request.organization
    if not request.user.email_verified_at:
        messages.error(request, _("Verify your email address before inviting colleagues."))
        return redirect("organizations:index")
    form = InvitationForm(request.POST, organization=organization)
    if not entitlements.can_add_member(organization):
        messages.error(request, _("Your plan's member limit is reached. Remove a member or upgrade first."))
        return redirect("organizations:index")
    if not form.is_valid():
        for error in form.errors.values():
            messages.error(request, error[0])
        return redirect("organizations:index")
    with transaction.atomic():
        locked = Organization.objects.select_for_update().get(pk=organization.pk)
        if not entitlements.can_add_member(locked):
            messages.error(request, _("Your plan's member limit is reached. Remove a member or upgrade first."))
            return redirect("organizations:index")
        invitation = form.save(commit=False)
        invitation.organization = organization
        invitation.invited_by = request.user
        invitation.save()
    audit(organization, request.user, "invitation.created", invitation.email, role=invitation.role)
    link = request.build_absolute_uri(reverse("organizations:accept", args=[invitation.token]))
    try:
        send_templated_email(
            invitation.email,
            "invitation",
            {"organization": organization.name, "link": link, "inviter": request.user.get_username()},
            translation.get_language(),
        )
        messages.success(request, _("Invitation sent to %(email)s.") % {"email": invitation.email})
    except Exception:
        logger.warning("invitation email failed", extra={"organization": organization.pk})
        messages.warning(request, _("The invitation was created but the email could not be sent. Share the link from this page."))
    return redirect("organizations:index")


@owner_required
@require_POST
def revoke_invitation(request, pk):
    invitation = get_object_or_404(Invitation, pk=pk, organization=request.organization, accepted_at__isnull=True)
    invitation.revoked_at = timezone.now()
    invitation.save(update_fields=["revoked_at"])
    audit(request.organization, request.user, "invitation.revoked", invitation.email)
    messages.success(request, _("Invitation revoked."))
    return redirect("organizations:index")


@company_account_required
def accept(request, token):
    invitation = Invitation.objects.select_related("organization").filter(token=token).first()
    if invitation is None or not invitation.is_open:
        messages.error(request, _("This invitation is invalid or has expired."))
        return redirect("core:overview")
    if invitation.email.lower() != request.user.email.lower():
        messages.error(request, _("This invitation was sent to a different email address."))
        return redirect("core:overview")
    if request.method == "POST":
        with transaction.atomic():
            membership, created = Membership.objects.get_or_create(
                organization=invitation.organization, user=request.user, defaults={"role": invitation.role}
            )
            invitation.accepted_at = timezone.now()
            invitation.save(update_fields=["accepted_at"])
        audit(invitation.organization, request.user, "invitation.accepted", request.user.email)
        request.session[SESSION_KEY] = invitation.organization_id
        messages.success(request, _("You joined %(name)s.") % {"name": invitation.organization.name})
        return redirect("core:overview")
    return render(request, "organizations/accept.html", {"invitation": invitation})


@owner_required
@require_POST
def change_role(request, pk):
    membership = get_object_or_404(Membership, pk=pk, organization=request.organization)
    form = RoleForm(request.POST)
    if not form.is_valid():
        messages.error(request, _("Choose a valid role."))
        return redirect("organizations:index")
    new_role = form.cleaned_data["role"]
    if membership.role == Role.OWNER and new_role != Role.OWNER and _owner_count(request.organization) <= 1:
        messages.error(request, _("A workspace needs at least one owner."))
        return redirect("organizations:index")
    membership.role = new_role
    membership.save(update_fields=["role"])
    audit(request.organization, request.user, "member.role_changed", membership.user.get_username(), role=new_role)
    messages.success(request, _("Role updated."))
    return redirect("organizations:index")


@owner_required
@require_POST
def remove_member(request, pk):
    membership = get_object_or_404(Membership, pk=pk, organization=request.organization)
    if membership.role == Role.OWNER and _owner_count(request.organization) <= 1:
        messages.error(request, _("A workspace needs at least one owner."))
        return redirect("organizations:index")
    username = membership.user.get_username()
    membership.user.assigned_findings.filter(organization=request.organization).update(assignee=None)
    membership.delete()
    audit(request.organization, request.user, "member.removed", username)
    messages.success(request, _("%(name)s was removed from the workspace.") % {"name": username})
    return redirect("organizations:index")


def _owner_count(organization):
    return organization.memberships.filter(role=Role.OWNER).count()


@owner_required
def settings_view(request):
    organization = request.organization
    if request.method == "POST":
        form = OrganizationSettingsForm(request.POST, instance=organization)
        if form.is_valid():
            form.save()
            audit(organization, request.user, "workspace.settings_changed", organization.name,
                  ai_opt_in=organization.ai_opt_in)
            messages.success(request, _("Workspace settings saved."))
            return redirect("organizations:settings")
    else:
        form = OrganizationSettingsForm(instance=organization)
    return render(request, "organizations/settings.html", {
        "form": form,
        "delete_form": DeleteWorkspaceForm(organization=organization),
    })


@owner_required
def delete_workspace(request):
    organization = request.organization
    if organization.is_demo:
        messages.error(request, _("The demo workspace is reset with the demo command instead."))
        return redirect("organizations:settings")
    form = DeleteWorkspaceForm(request.POST or None, organization=organization)
    if request.method == "POST" and form.is_valid():
        if organization.subscriptions.filter(synthetic=False, status__in=["active", "trialing", "past_due"],
                                             cancel_at_period_end=False).exists():
            messages.error(request, _("Cancel the paid subscription before deleting the workspace."))
            return redirect("billing:index")
        name = organization.name
        audit(None, request.user, "workspace.deleted", name)
        organization.delete()
        request.session.pop(SESSION_KEY, None)
        messages.success(request, _("%(name)s and all of its data were deleted.") % {"name": name})
        return redirect("core:overview")
    return render(request, "organizations/delete.html", {"form": form})


@owner_required
def audit_log(request):
    events = request.organization.audit_events.select_related("actor")
    page = Paginator(events, 25).get_page(request.GET.get("page"))
    return render(request, "organizations/audit.html", {"page": page})
