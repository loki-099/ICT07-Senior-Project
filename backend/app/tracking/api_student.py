from dataclasses import asdict

from django.utils import timezone
from django.views.decorators.http import (
    require_GET,
    require_POST,
    require_http_methods,
)

from app.accounts.models import StudentProfile
from app.core.decorators import require_active_enrollment
from app.core.http import (
    DomainError,
    handle_domain_errors,
    json_error,
    json_ok,
    paginate,
    parse_json,
)
from app.tracking.models import DailyLog
from app.tracking.services import clock as clock_service
from app.tracking.services import hours as hours_service
from app.tracking.services.autoclose import close_stale_logs
from app.tracking.services.review import is_editable, student_edit_summary
from app.tracking.services.risk import progress_with_risk


def _student(request):
    return request.user.student_profile


def _iso(value):
    return timezone.localtime(value).isoformat() if value else None


def _duration_minutes(log):
    if log.clock_out is None:
        return None
    return int(round((log.clock_out - log.clock_in).total_seconds() / 60))


def _log_payload(log):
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
        "can_edit": is_editable(log),
    }


def _json_object(request):
    payload = parse_json(request)
    if not isinstance(payload, dict):
        raise DomainError(
            "malformed_json", "JSON body must be an object.", 400
        )
    return payload


@require_GET
@require_active_enrollment
@handle_domain_errors
def clock_status(request):
    student = _student(request)
    state, log = clock_service.clock_state(student)
    return json_ok(
        {
            "state": state,
            "log": _log_payload(log) if log else None,
            "server_time": clock_service.server_now().isoformat(),
        }
    )


@require_GET
@require_active_enrollment
@handle_domain_errors
def progress(request):
    student = _student(request)
    close_stale_logs(student, clock_service.server_now())
    data, risk = progress_with_risk(student)
    return json_ok({**data, "risk": asdict(risk)})


@require_GET
@require_active_enrollment
@handle_domain_errors
def hours_chart(request):
    student = _student(request)
    close_stale_logs(student, clock_service.server_now())
    return json_ok(hours_service.hours_chart(student, request.GET.get("weeks")))


@require_POST
@require_active_enrollment
@handle_domain_errors
def clock_in(request):
    log = clock_service.clock_in(_student(request))
    return json_ok({"log": _log_payload(log)}, status=201)


@require_POST
@require_active_enrollment
@handle_domain_errors
def clock_out(request):
    payload = _json_object(request)
    log = clock_service.clock_out(
        _student(request), payload.get("task_summary")
    )
    return json_ok({"log": _log_payload(log)})


@require_GET
@require_active_enrollment
@handle_domain_errors
def logs(request):
    student = _student(request)
    close_stale_logs(student, clock_service.server_now())

    queryset = DailyLog.objects.filter(student=student).order_by(
        "-log_date", "-clock_in"
    )

    status_filter = (request.GET.get("status") or "").strip().upper()
    if status_filter:
        if status_filter not in DailyLog.Status.values:
            raise DomainError(
                "validation_error",
                "Please fix the highlighted fields.",
                422,
                {"status": ["Unknown status filter."]},
            )
        queryset = queryset.filter(status=status_filter)

    items, meta = paginate(queryset, request)
    return json_ok(
        {"logs": [_log_payload(log) for log in items]}, meta=meta
    )


@require_http_methods(["PATCH"])
@require_active_enrollment
@handle_domain_errors
def edit_log(request, pk):
    student = _student(request)
    log = DailyLog.objects.filter(pk=pk, student=student).first()
    if log is None:
        raise DomainError("not_found", "Log not found.", 404)
    payload = _json_object(request)
    log = student_edit_summary(
        log, student, payload.get("task_summary")
    )
    return json_ok({"log": _log_payload(log)})


@require_POST
@require_active_enrollment
def upload_report(request):
    """Temporary Phase 2 stub; real upload lands in Phase 5 (FR-D1)."""
    return json_error("not_implemented", "Report upload arrives in Phase 5.", 501)
