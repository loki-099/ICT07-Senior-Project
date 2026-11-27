from urllib.parse import quote

from django.conf import settings
from django.shortcuts import redirect, render

from app.audit.models import AuditLog
from app.audit.recorder import record
from app.core.http import json_error

ROLE_PREFIXES = {
    "/student/": "STUDENT",
    "/api/student/": "STUDENT",
    "/supervisor/": "SUPERVISOR",
    "/api/supervisor/": "SUPERVISOR",
}
PUBLIC_PREFIXES = (
    "/accounts/login/",
    "/accounts/register/",
    "/static/",
    "/admin/",
)


class RoleAccessMiddleware:
    """Route-level RBAC: redirect anonymous pages, 401 API, 403 wrong role (FR-A5)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        if self._is_public(path):
            return self.get_response(request)

        required_role = self._required_role(path)
        if not request.user.is_authenticated:
            return self._unauthenticated(request)
        if required_role and request.user.role != required_role:
            return self._forbidden(request)
        if (
            required_role == "STUDENT"
            and path.startswith("/student/")
            and not path.startswith("/student/pending/")
        ):
            profile = getattr(request.user, "student_profile", None)
            if (
                profile is not None
                and profile.enrollment_status == "PENDING"
            ):
                return redirect("student_pending")
        return self.get_response(request)

    @staticmethod
    def _is_public(path):
        return any(path.startswith(prefix) for prefix in PUBLIC_PREFIXES)

    @staticmethod
    def _required_role(path):
        for prefix, role in ROLE_PREFIXES.items():
            if path.startswith(prefix):
                return role
        return None

    @staticmethod
    def _unauthenticated(request):
        login_url = f"{settings.LOGIN_URL}?next={quote(request.get_full_path())}"
        if request.path_info.startswith("/api/"):
            return json_error(
                "unauthenticated",
                "Authentication required.",
                401,
                login_url=login_url,
            )
        return redirect(login_url)

    @staticmethod
    def _forbidden(request):
        record(request, AuditLog.Action.ACCESS_DENIED, details={
            "path": request.path_info, "role": request.user.role,
        })
        if request.path_info.startswith("/api/"):
            return json_error(
                "forbidden", "You do not have access to this resource.", 403
            )
        return render(request, "errors/403.html", status=403)
