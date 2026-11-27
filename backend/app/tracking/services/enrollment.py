from django.db import transaction

from app.accounts.models import StudentProfile
from app.core.http import DomainError
from app.tracking.models import DailyLog


def _ensure_owner(student, supervisor):
    if student.supervisor_id != supervisor.id:
        raise DomainError("not_found", "Student not found.", 404)


def _validate_range(start, end):
    errors = {}
    if start is None:
        errors["start_date"] = ["This field is required."]
    if end is None:
        errors["end_date"] = ["This field is required."]
    if errors:
        raise DomainError(
            "validation_error", "Please fix the highlighted fields.", 422, errors
        )
    if end <= start:
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"end_date": ["End date must be after start date."]},
        )
    if (end - start).days + 1 < 7:
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"end_date": ["The OJT period must be at least 7 days."]},
        )


def enroll(student, supervisor, start, end):
    """Activate a PENDING student and set the OJT date range (FR-E2, PRD §3.1)."""
    _ensure_owner(student, supervisor)
    if student.enrollment_status == StudentProfile.EnrollmentStatus.ACTIVE:
        raise DomainError("already_active", "Student is already enrolled.", 409)
    _validate_range(start, end)
    with transaction.atomic():
        student.start_date = start
        student.end_date = end
        student.enrollment_status = StudentProfile.EnrollmentStatus.ACTIVE
        student.save(
            update_fields=["start_date", "end_date", "enrollment_status"]
        )
    return student


def update_dates(student, supervisor, start, end):
    """Change an ACTIVE student's dates without excluding existing logs (BR-18)."""
    _ensure_owner(student, supervisor)
    if student.enrollment_status != StudentProfile.EnrollmentStatus.ACTIVE:
        raise DomainError("not_active", "Student is not active yet.", 409)
    _validate_range(start, end)
    has_outside_logs = (
        DailyLog.objects.filter(student=student)
        .exclude(log_date__range=(start, end))
        .exists()
    )
    if has_outside_logs:
        raise DomainError(
            "dates_conflict",
            "Existing logs fall outside the new date range.",
            409,
        )
    with transaction.atomic():
        student.start_date = start
        student.end_date = end
        student.save(update_fields=["start_date", "end_date"])
    return student
