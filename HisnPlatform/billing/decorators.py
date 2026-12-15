from functools import wraps

from django.shortcuts import render

from .entitlements import check_feature_name, has_feature


def feature_required(feature):
    """Refuse a view on the server when the workspace's plan lacks ``feature``.

    Use it inside ``workspace_required`` so ``request.organization`` is set. Full
    pages get a 403 page; HTMX requests get the inline locked hint.
    """
    check_feature_name(feature)

    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            organization = getattr(request, "organization", None)
            if organization is not None and has_feature(organization, feature):
                return view(request, *args, **kwargs)
            context = {"feature": feature}
            if request.headers.get("HX-Request"):
                return render(request, "partials/_locked.html", context, status=403)
            return render(request, "billing/locked.html", context, status=403)

        return wrapped

    return decorator
