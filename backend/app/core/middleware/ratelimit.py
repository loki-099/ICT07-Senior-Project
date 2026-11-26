class RateLimitMiddleware:
    """Placeholder for the Phase 7 rate-limit middleware."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)
