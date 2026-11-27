from app.core.utils import client_ip

from .recorder import record


class AuditLogMiddleware:
    """Record successful view actions after the response (FR-X2)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.client_ip = client_ip(request)
        response = self.get_response(request)
        event = getattr(request, "audit_event", None)
        if response.status_code < 400 and event:
            record(request, **event)
            for extra_event in getattr(request, "additional_audit_events", ()):
                record(request, **extra_event)
        return response
