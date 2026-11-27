from functools import wraps

from app.core.http import json_error


def require_active_enrollment(view_func):
    """API guard: only ACTIVE students may clock in or upload reports (FR-E3)."""

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        profile = getattr(request.user, "student_profile", None)
        if profile is None or profile.enrollment_status != "ACTIVE":
            return json_error(
                "not_enrolled", "Your enrollment is not active yet.", 403
            )
        return view_func(request, *args, **kwargs)

    return wrapper
