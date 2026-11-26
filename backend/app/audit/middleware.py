from app.core.utils import client_ip


class AuditLogMiddleware:
    """Placeholder for the Phase 7 audit middleware."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.client_ip = client_ip(request)
        return self.get_response(request)
