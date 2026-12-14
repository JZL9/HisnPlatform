from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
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
            return redirect("domains:index")
    else:
        form = DomainForm(instance=domain)
    return render(request, "domains/form.html", {"form": form, "title": _("Add a domain")})