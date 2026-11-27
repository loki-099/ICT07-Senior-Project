"""Supervisor-facing JSON API for weekly reports.

Endpoints:
  GET  /api/supervisor/reports/            → paginated list of reports for own students (FR-W4)
  POST /api/supervisor/reports/<id>/grade/ → grade a report (BR-16)
"""
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from app.accounts.models import StudentProfile, SupervisorProfile
from app.audit.models import AuditLog
from app.core.http import (
    DomainError,
    handle_domain_errors,
    json_ok,
    paginate,
    parse_json,
)
from app.reports.models import WeeklyReport
from app.reports.services import grade_report


def _supervisor(request):
    return get_object_or_404(SupervisorProfile, user=request.user)


def _report_payload(report, request):
    return {
        "id": report.pk,
        "week_number": report.week_number,
        "status": report.status,
        "feedback": report.feedback,
        "uploaded_at": report.uploaded_at.isoformat(),
        "original_filename": report.original_filename,
        "graded_at": report.graded_at.isoformat() if report.graded_at else None,
        "download_url": request.build_absolute_uri(
            reverse("reports_download", args=[report.pk])
        ),
        "student": {
            "id": report.student_id,
            "name": report.student.user.get_full_name() or report.student.user.username,
            "student_number": report.student.student_number,
            "company": report.student.host_company,
        },
    }


def _parse_status_filter(raw):
    if raw in (None, "", "ALL"):
        return None
    valid = {s.value for s in WeeklyReport.Status}
    s = raw.strip().upper()
    if s not in valid:
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"status": [f"Unknown status. Valid choices: {', '.join(valid)}"]},
        )
    return s


def _parse_student_filter(raw, supervisor):
    if raw in (None, ""):
        return None
    try:
        student_id = int(raw)
    except (TypeError, ValueError):
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"student": ["Enter a valid student id."]},
        )
    if not StudentProfile.objects.filter(pk=student_id, supervisor=supervisor).exists():
        raise DomainError("not_found", "Student not found.", 404)
    return student_id


@require_GET
@handle_domain_errors
def list_reports(request):
    supervisor = _supervisor(request)

    queryset = (
        WeeklyReport.objects.filter(student__supervisor=supervisor)
        .select_related("student__user")
        .order_by("-uploaded_at", "pk")
    )

    status = _parse_status_filter(request.GET.get("status"))
    if status is not None:
        queryset = queryset.filter(status=status)

    student_id = _parse_student_filter(request.GET.get("student"), supervisor)
    if student_id is not None:
        queryset = queryset.filter(student_id=student_id)

    items, meta = paginate(queryset, request)
    return json_ok(
        {"reports": [_report_payload(r, request) for r in items]},
        meta=meta,
    )


@require_POST
@handle_domain_errors
def grade(request, pk):
    supervisor = _supervisor(request)
    # BR-15: cross-supervisor access returns 404
    report = WeeklyReport.objects.filter(
        pk=pk, student__supervisor=supervisor
    ).select_related("student__user").first()
    if report is None:
        raise DomainError("not_found", "Report not found.", 404)

    payload = parse_json(request)
    if not isinstance(payload, dict):
        raise DomainError("malformed_json", "JSON body must be an object.", 400)

    verdict = (payload.get("verdict") or "").strip().upper()
    feedback = (payload.get("feedback") or "").strip()

    report = grade_report(report, supervisor, verdict, feedback)
    request.audit_event = {
        "action": AuditLog.Action.REPORT_GRADED, "target_type": "weekly_report",
        "target_id": report.pk, "details": {"verdict": report.status},
    }
    return json_ok({"report": _report_payload(report, request)})
