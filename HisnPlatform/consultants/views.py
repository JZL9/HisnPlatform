from django.shortcuts import render

from .decorators import consultant_required


@consultant_required
def home(request):
    """Phase 0.5 shell. The profile wizard and tickets arrive in Phase 2."""
    return render(request, "consultants/home.html")
