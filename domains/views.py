from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from .forms import DomainForm
from .models import Domain


@login_required
def index(request):
    domains = request.user.domains.all()
    return render(request, "domains/index.html", {"domains": domains})


@login_required
def create(request):
    domain = Domain(owner=request.user)
    if request.method == "POST":
        form = DomainForm(request.POST, instance=domain)
        if form.is_valid():
            domain = form.save()
            messages.success(
                request,
                _("%(name)s was added. Prove ownership to start scanning.") % {"name": domain.name},
            )
            return redirect("domains:detail", pk=domain.pk)
    else:
        form = DomainForm(instance=domain)
    return render(request, "domains/form.html", {"form": form, "title": _("Add a domain")})



@login_required
def detail(request, pk):
    domain = get_object_or_404(Domain, pk=pk, owner=request.user)
    return render(request, "domains/detail.html", {"domain": domain})


@login_required
def update(request, pk):
    domain = get_object_or_404(Domain, pk=pk, owner=request.user)
    original_name = domain.name
    if request.method == "POST":
        form = DomainForm(request.POST, instance=domain)
        if form.is_valid():
            domain = form.save(commit=False)
            if domain.name != original_name:
                domain.reset_verification()
                messages.warning(
                    request,
                    _("The domain name changed, so you need to prove ownership again."),
                )
            domain.save()
            messages.success(request, _("%(name)s was updated.") % {"name": domain.name})
            return redirect("domains:detail", pk=domain.pk)
    else:
        form = DomainForm(instance=domain)
    return render(request, "domains/form.html", {"form": form, "title": _("Edit domain")})


@login_required
def delete(request, pk):
    domain = get_object_or_404(Domain, pk=pk, owner=request.user)
    if request.method == "POST":
        name = domain.name
        domain.delete()
        messages.success(request, _("%(name)s was deleted.") % {"name": name})
        return redirect("domains:index")
    return render(request, "domains/confirm_delete.html", {"domain": domain})