from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from .plans import DEFAULT_PLAN_CODE, PLANS, PLANS_BY_CODE


@login_required
def index(request):
    context = {
        "current_plan": PLANS_BY_CODE[DEFAULT_PLAN_CODE],
        "plans": PLANS,
    }
    return render(request, "billing/index.html", context)
