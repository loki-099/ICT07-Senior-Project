from django.db import IntegrityError, transaction
from django.utils import timezone

from app.accounts.models import StudentProfile
from app.core.http import DomainError
from app.tracking.models import DailyLog
from app.tracking.services.autoclose import close_stale_logs

SUMMARY_MIN = 10
SUMMARY_MAX = 2000

STATUS_IDLE = "IDLE"
STATUS_CLOCKED_IN = "CLOCKED_IN"
STATUS_PENDING_REVIEW = "PENDING_REVIEW"


def server_now():
    return timezone.localtime()


def _resolve_now(now=None):
    return server_now() if now is None else timezone.localtime(now)


def validate_task_summary(raw):
    """BR-06: task summary must be 10–2000 characters."""
    if not isinstance(raw, str):
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"task_summary": ["Enter your task summary as text."]},
        )
    summary = raw.strip()
    if len(summary) < SUMMARY_MIN:
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"task_summary": ["Enter at least 10 characters."]},
        )
    if len(summary) > SUMMARY_MAX:
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"task_summary": ["Keep the summary to 2000 characters or fewer."]},
        )
    return summary


def clock_in(student, now=None):
    """Create today's OPEN log (BR-03, BR-04, BR-05)."""
    current = _resolve_now(now)
    today = current.date()
    close_stale_logs(student, current)
    try:
        with transaction.atomic():
            if (
                student.enrollment_status
                != StudentProfile.EnrollmentStatus.ACTIVE
            ):
                raise DomainError(
                    "not_enrolled", "Your enrollment is not active yet.", 403
                )
            if (
                student.start_date is None
                or student.end_date is None
                or today < student.start_date
                or today > student.end_date
            ):
                raise DomainError(
                    "outside_ojt_period",
                    "Today is outside your OJT period.",
                    403,
                )
            if DailyLog.objects.filter(
                student=student, log_date=today
            ).exists():
                raise DomainError(
                    "already_logged_today",
                    "You already have a log for today.",
                    409,
                )
            return DailyLog.objects.create(
                student=student,
                log_date=today,
                clock_in=current,
                status=DailyLog.Status.OPEN,
            )
    except IntegrityError as exc:
        # UniqueConstraint(student, log_date) is the final race guard (BR-04).
        raise DomainError(
            "already_logged_today", "You already have a log for today.", 409
        ) from exc


def clock_out(student, summary, now=None):
    """Close today's OPEN log and submit it for review (BR-03, BR-06, BR-07)."""
    current = _resolve_now(now)
    today = current.date()
    close_stale_logs(student, current)
    with transaction.atomic():
        log = (
            DailyLog.objects.select_for_update()
            .filter(
                student=student,
                log_date=today,
                status=DailyLog.Status.OPEN,
            )
            .first()
        )
        if log is None:
            raise DomainError(
                "not_clocked_in", "You are not clocked in.", 409
            )
        log.task_summary = validate_task_summary(summary)
        log.clock_out = current
        log.status = DailyLog.Status.PENDING
        log.save(
            update_fields=[
                "task_summary",
                "clock_out",
                "status",
                "updated_at",
            ]
        )
    return log


def clock_state(student, now=None):
    """Return the current widget state and today's log, after auto-close."""
    current = _resolve_now(now)
    close_stale_logs(student, current)
    log = DailyLog.objects.filter(
        student=student, log_date=current.date()
    ).first()
    if log is None:
        return STATUS_IDLE, None
    if log.status == DailyLog.Status.OPEN:
        return STATUS_CLOCKED_IN, log
    if log.status == DailyLog.Status.PENDING:
        return STATUS_PENDING_REVIEW, log
    return STATUS_IDLE, log
