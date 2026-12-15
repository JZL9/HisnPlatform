from .tenancy import resolve_membership


class WorkspaceMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.membership = resolve_membership(request) if request.user.is_authenticated else None
        request.organization = request.membership.organization if request.membership else None
        return self.get_response(request)
