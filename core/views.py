from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from billing.plans import PLANS


def home(request):
    return render(request, "core/home.html")


def how_it_works(request):
    return render(request, "core/how_it_works.html")


def pricing(request):
    return render(request, "core/pricing.html", {"plans": PLANS})


def privacy(request):
    return render(request, "core/privacy.html")


def terms(request):
    return render(request, "core/terms.html")


def demo(request):
    return render(request, "core/demo.html")


@login_required
def overview(request):
    return render(request, "core/overview.html")
