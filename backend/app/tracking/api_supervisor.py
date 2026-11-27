from datetime import date

from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_http_methods

from app.accounts.models import StudentProfile, SupervisorProfile
from app.core.http import (
    DomainError,
    handle_domain_errors,
    json_ok,
    parse_json,
)
from app.tracking.services.enrollment import enroll, update_dates


def _parse_dates(payload):
    errors = {}
    parsed = {}
    for field in ("start_date", "end_date"):
        value = payload.get(field)
        if value in (None, ""):
            errors[field] = ["This field is required."]
            continue
        try:
            parsed[field] = date.fromisoformat(str(value))
        except (TypeError, ValueError):
            errors[field] = ["Enter a valid date (YYYY-MM-DD)."]
    if errors:
        raise DomainError(
            "validation_error", "Please fix the highlighted fields.", 422, errors
        )
    return parsed["start_date"], parsed["end_date"]


def _student_payload(student):
    return {
        "id": student.pk,
        "name": student.user.get_full_name() or student.user.username,
        "student_number": student.student_number,
        "company": student.host_company,
        "enrollment_status": student.enrollment_status,
        "start_date": student.start_date.isoformat() if student.start_date else None,
        "end_date": student.end_date.isoformat() if student.end_date else None,
    }


def _own_student(request, pk):
    supervisor = get_object_or_404(SupervisorProfile, user=request.user)
    student = get_object_or_404(
        StudentProfile.objects.select_related("user"),
        pk=pk,
        supervisor=supervisor,
    )
    return supervisor, student


@require_http_methods(["POST"])
@handle_domain_errors
def enroll_student(request, pk):
    supervisor, student = _own_student(request, pk)
    payload = parse_json(request)
    start, end = _parse_dates(payload)
    student = enroll(student, supervisor, start, end)
    return json_ok({"student": _student_payload(student)})


@require_http_methods(["PATCH"])
@handle_domain_errors
def update_student_dates(request, pk):
    supervisor, student = _own_student(request, pk)
    payload = parse_json(request)
    start, end = _parse_dates(payload)
    student = update_dates(student, supervisor, start, end)
    return json_ok({"student": _student_payload(student)})
