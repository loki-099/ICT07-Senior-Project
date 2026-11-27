from collections import Counter
from dataclasses import asdict
from datetime import date

from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from django.views.decorators.http import require_http_methods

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
from app.tracking.models import DailyLog
from app.tracking.services import clock as clock_service
from app.tracking.services.autoclose import close_stale_logs
from app.tracking.services.enrollment import enroll, update_dates
from app.tracking.services.hours import hours_chart as chart_data
from app.tracking.services.review import approve, reject
from app.tracking.services.risk import RISK_LABELS, progress_with_risk, supervisor_risk_rows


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


def _supervisor(request):
    return get_object_or_404(SupervisorProfile, user=request.user)


def _own_student(request, pk):
    supervisor = _supervisor(request)
    student = get_object_or_404(
        StudentProfile.objects.select_related("user"),
        pk=pk,
        supervisor=supervisor,
    )
    return supervisor, student


def _json_object(request):
    payload = parse_json(request)
    if not isinstance(payload, dict):
        raise DomainError(
            "malformed_json", "JSON body must be an object.", 400
        )
    return payload


def _iso(value):
    return timezone.localtime(value).isoformat() if value else None


def _duration_minutes(log):
    if log.clock_out is None:
        return None
    return int(round((log.clock_out - log.clock_in).total_seconds() / 60))


def _review_log_payload(log):
    return {
        "id": log.pk,
        "log_date": log.log_date.isoformat(),
        "clock_in": _iso(log.clock_in),
        "clock_out": _iso(log.clock_out),
        "duration_minutes": _duration_minutes(log),
        "status": log.status,
        "auto_closed": log.auto_closed,
        "task_summary": log.task_summary,
        "remarks": log.remarks,
        "reviewed_at": _iso(log.reviewed_at),
        "student": {
            "id": log.student_id,
            "name": log.student.user.get_full_name()
            or log.student.user.username,
            "student_number": log.student.student_number,
            "company": log.student.host_company,
        },
    }


def _parse_filter_date(raw, field):
    if raw in (None, ""):
        return None
    try:
        return date.fromisoformat(str(raw))
    except (TypeError, ValueError) as exc:
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {field: ["Enter a valid date (YYYY-MM-DD)."]},
        ) from exc


def _parse_student_filter(raw, supervisor):
    if raw in (None, ""):
        return None
    try:
        student_id = int(raw)
    except (TypeError, ValueError) as exc:
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"student": ["Enter a valid student id."]},
        ) from exc
    if not StudentProfile.objects.filter(
        pk=student_id, supervisor=supervisor
    ).exists():
        raise DomainError("not_found", "Student not found.", 404)
    return student_id


def _parse_status_filter(raw):
    status = (raw or DailyLog.Status.PENDING).strip().upper()
    if status == "ALL":
        return None
    if status not in DailyLog.Status.values:
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"status": ["Unknown status filter."]},
        )
    return status


@require_http_methods(["POST"])
@handle_domain_errors
def enroll_student(request, pk):
    supervisor, student = _own_student(request, pk)
    payload = parse_json(request)
    start, end = _parse_dates(payload)
    student = enroll(student, supervisor, start, end)
    request.audit_event = {
        "action": AuditLog.Action.ENROLLMENT_APPROVED, "target_type": "student",
        "target_id": student.pk, "details": {"start": start.isoformat(), "end": end.isoformat()},
    }
    return json_ok({"student": _student_payload(student)})


@require_http_methods(["PATCH"])
@handle_domain_errors
def update_student_dates(request, pk):
    supervisor, student = _own_student(request, pk)
    payload = parse_json(request)
    start, end = _parse_dates(payload)
    student = update_dates(student, supervisor, start, end)
    request.audit_event = {
        "action": AuditLog.Action.ENROLLMENT_DATES_CHANGED, "target_type": "student",
        "target_id": student.pk, "details": {"start": start.isoformat(), "end": end.isoformat()},
    }
    return json_ok({"student": _student_payload(student)})


@require_GET
@handle_domain_errors
def review_logs(request):
    supervisor = _supervisor(request)
    close_stale_logs(now=clock_service.server_now())

    queryset = DailyLog.objects.filter(
        student__supervisor=supervisor
    ).select_related("student__user")

    status = _parse_status_filter(request.GET.get("status"))
    if status is not None:
        queryset = queryset.filter(status=status)

    student_id = _parse_student_filter(
        request.GET.get("student"), supervisor
    )
    if student_id is not None:
        queryset = queryset.filter(student_id=student_id)

    from_date = _parse_filter_date(request.GET.get("from"), "from")
    to_date = _parse_filter_date(request.GET.get("to"), "to")
    if from_date and to_date and from_date > to_date:
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"from": ["The start date must be on or before the end date."]},
        )
    if from_date:
        queryset = queryset.filter(log_date__gte=from_date)
    if to_date:
        queryset = queryset.filter(log_date__lte=to_date)

    queryset = queryset.order_by("log_date", "clock_in", "pk")
    items, meta = paginate(queryset, request)
    return json_ok(
        {"logs": [_review_log_payload(log) for log in items]}, meta=meta
    )


@require_POST
@handle_domain_errors
def approve_log(request, pk):
    supervisor = _supervisor(request)
    payload = _json_object(request)
    log = DailyLog.objects.filter(
        pk=pk, student__supervisor=supervisor
    ).first()
    if log is None:
        raise DomainError("not_found", "Log not found.", 404)
    old_clock_out = log.clock_out
    log = approve(
        log,
        supervisor,
        payload.get("remarks"),
        payload.get("clock_out"),
    )
    log = DailyLog.objects.select_related("student__user").get(pk=log.pk)
    request.audit_event = {
        "action": AuditLog.Action.LOG_APPROVED, "target_type": "daily_log",
        "target_id": log.pk, "details": {"remarks": log.remarks},
    }
    if log.auto_closed:
        request.additional_audit_events = [{
            "action": AuditLog.Action.LOG_TIME_CONFIRMED, "target_type": "daily_log",
            "target_id": log.pk,
            "details": {"old_clock_out": _iso(old_clock_out), "new_clock_out": _iso(log.clock_out)},
        }]
    return json_ok({"log": _review_log_payload(log)})


@require_POST
@handle_domain_errors
def reject_log(request, pk):
    supervisor = _supervisor(request)
    payload = _json_object(request)
    log = DailyLog.objects.filter(
        pk=pk, student__supervisor=supervisor
    ).first()
    if log is None:
        raise DomainError("not_found", "Log not found.", 404)
    log = reject(log, supervisor, payload.get("remarks"))
    log = DailyLog.objects.select_related("student__user").get(pk=log.pk)
    request.audit_event = {
        "action": AuditLog.Action.LOG_REJECTED, "target_type": "daily_log",
        "target_id": log.pk, "details": {"remarks": log.remarks},
    }
    return json_ok({"log": _review_log_payload(log)})


@require_GET
def summary(request):
    supervisor = _supervisor(request)
    close_stale_logs(now=clock_service.server_now(), supervisor=supervisor)
    rows = supervisor_risk_rows(supervisor, timezone.localdate())
    counts = Counter(risk.status for _, _, risk in rows)
    return json_ok({
        "students": len(rows),
        "pending_enrollments": sum(
            student.enrollment_status == StudentProfile.EnrollmentStatus.PENDING
            for student, _, _ in rows
        ),
        "pending_logs": DailyLog.objects.filter(
            student__supervisor=supervisor, status=DailyLog.Status.PENDING
        ).count(),
        "pending_reports": WeeklyReport.objects.filter(
            student__supervisor=supervisor, status=WeeklyReport.Status.SUBMITTED
        ).count(),
        "at_risk": counts["AT_RISK"],
        "critical": counts["CRITICAL"],
    })


@require_GET
def risk_summary(request):
    supervisor = _supervisor(request)
    close_stale_logs(now=clock_service.server_now(), supervisor=supervisor)
    counts = Counter(
        risk.status for _, _, risk in supervisor_risk_rows(supervisor, timezone.localdate())
    )
    return json_ok({
        "labels": list(RISK_LABELS.values()),
        "counts": [counts[status] for status in RISK_LABELS],
    })


@require_GET
@handle_domain_errors
def student_list(request):
    supervisor = _supervisor(request)
    sort = request.GET.get("sort") or "name"
    risk_status = request.GET.get("risk") or None
    enrollment = request.GET.get("enrollment") or None
    for field, value, choices in (
        ("risk", risk_status, RISK_LABELS),
        ("enrollment", enrollment, StudentProfile.EnrollmentStatus.values),
        ("sort", sort, ("name", "-name", "progress", "-progress")),
    ):
        if value is not None and value not in choices:
            raise DomainError(
                "validation_error", "Please fix the highlighted fields.", 422,
                {field: ["Unknown filter value."]},
            )
    close_stale_logs(now=clock_service.server_now(), supervisor=supervisor)
    rows = supervisor_risk_rows(
        supervisor, timezone.localdate(),
        search=" ".join(request.GET.get("q", "").split()), enrollment=enrollment,
    )
    # Computed risk is filtered in Python over this supervisor's students before pagination.
    results = []
    for student, progress, risk in rows:
        if risk_status and risk.status != risk_status:
            continue
        results.append({
            **_student_payload(student),
            "approved_hours": progress["approved_hours"],
            "percent": progress["percent"],
            "missed_days": risk.missed_days,
            "overdue_reports": risk.overdue_reports,
            "risk": asdict(risk),
            "detail_url": reverse("supervisor_student_detail", args=[student.pk]),
        })
    results.sort(key=lambda item: (item["name"].casefold(), item["id"]))
    if sort == "-name":
        results.reverse()
    elif sort in ("progress", "-progress"):
        results.sort(key=lambda item: item["percent"], reverse=sort.startswith("-"))
    items, meta = paginate(results, request)
    return json_ok({"students": list(items)}, meta=meta)


def _dashboard_student(request, pk):
    student = StudentProfile.objects.select_related("user").filter(
        pk=pk, supervisor=_supervisor(request)
    ).first()
    if student is None:
        raise DomainError("not_found", "Student not found.", 404)
    close_stale_logs(student, clock_service.server_now())
    return student


@require_GET
@handle_domain_errors
def student_detail(request, pk):
    student = _dashboard_student(request, pk)
    progress, risk = progress_with_risk(student)
    return json_ok({
        "student": {**_student_payload(student), "program": student.program,
                    "email": student.user.email},
        "progress": progress,
        "risk": asdict(risk),
    })


@require_GET
@handle_domain_errors
def student_hours_chart(request, pk):
    student = _dashboard_student(request, pk)
    return json_ok(chart_data(student, request.GET.get("weeks")))
