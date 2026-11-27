from math import ceil
from time import time

from django.conf import settings
from django.core.cache import cache
from django.shortcuts import render

from app.audit.models import AuditLog
from app.audit.recorder import record
from app.core.http import json_error
from app.core.utils import client_ip

AUTH_PATHS = {"/accounts/login/", "/accounts/register/"}


class RateLimitMiddleware:
    """FR-X2: fixed-window limits for account submissions and API traffic."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        if path.startswith("/api/"):
            scope = "api"
            ident = (
                f"user:{request.user.pk}" if request.user.is_authenticated
                else f"ip:{client_ip(request) or 'unknown'}"
            )
        elif request.method == "POST" and path in AUTH_PATHS:
            scope = "auth"
            ident = client_ip(request) or "unknown"
        else:
            return self.get_response(request)

        limit, window = settings.RATE_LIMITS[scope]
        now = time()
        bucket = int(now // window)
        key = f"rl:{scope}:{ident}:{bucket}"
        cache.add(key, 0, timeout=window + 1)
        count = cache.incr(key)
        if count <= limit:
            return self.get_response(request)

        retry_after = ceil((bucket + 1) * window - now)
        if count == limit + 1:
            record(request, AuditLog.Action.RATE_LIMITED, details={"scope": scope, "path": path})
        if scope == "api":
            response = json_error("rate_limited", "Too many requests. Please try again later.", 429)
        else:
            response = render(request, "errors/429.html", {"retry_after": retry_after}, status=429)
        response["Retry-After"] = str(retry_after)
        return response
