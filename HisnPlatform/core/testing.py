from django.contrib.auth import get_user_model
from django.utils import timezone

from domains.models import Domain
from organizations.models import Membership, Organization, Role

PASSWORD = "Najdi-Fort-2026!"


def make_user(username, verified=True):
    user = get_user_model().objects.create_user(
        username=username, email=f"{username}@example.com", password=PASSWORD
    )
    if verified:
        user.email_verified_at = timezone.now()
        user.save(update_fields=["email_verified_at"])
    return user


def make_workspace(name="Acme", owner=None, plan="free", is_demo=False):
    owner = owner or make_user(f"owner-{name.lower().replace(' ', '-')}")
    organization = Organization.objects.create(name=name, plan_code=plan, is_demo=is_demo, created_by=owner)
    Membership.objects.create(organization=organization, user=owner, role=Role.OWNER)
    return organization, owner


def add_member(organization, username, role):
    user = make_user(username)
    Membership.objects.create(organization=organization, user=user, role=role)
    return user


def make_domain(organization, name="acme.example", verified=True, owner=None):
    domain = Domain.objects.create(organization=organization, name=name, owner=owner)
    if verified:
        domain.mark_verified()
        domain.save()
    return domain


def use_workspace(client, user, organization):
    client.force_login(user)
    session = client.session
    session["active_organization_id"] = organization.pk
    session.save()
