from datetime import datetime

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from app.core.http import DomainError
from app.tracking.models import DailyLog
from app.tracking.services.clock import validate_task_summary

REMARKS_MIN = 5


def is_editable(log):
    """BR-10: rejected logs or auto-closed logs still pending review."""
    return log.status == DailyLog.Status.REJECTED or (
        log.status == DailyLog.Status.PENDING and log.auto_closed
    )


def student_edit_summary(log, student, summary):
    """Resubmit a rejected/auto-closed log by editing its summary (BR-10)."""
    with transaction.atomic():
        locked = (
            DailyLog.objects.select_for_update().filter(pk=log.pk).first()
        )
        if locked is None or locked.student_id != student.pk:
            raise DomainError("not_found", "Log not found.", 404)
        if not is_editable(locked):
            raise DomainError(
                "invalid_transition",
                "This log can no longer be edited.",
                409,
            )
        locked.task_summary = validate_task_summary(summary)
        locked.status = DailyLog.Status.PENDING
        locked.save(update_fields=["task_summary", "status", "updated_at"])
    return locked


def _lock_own_log(log, supervisor):
    locked = (
        DailyLog.objects.select_for_update()
        .select_related("student")
        .filter(pk=log.pk)
        .first()
    )
    if locked is None or locked.student.supervisor_id != supervisor.pk:
        raise DomainError("not_found", "Log not found.", 404)
    return locked


def _clean_remarks(raw, *, required):
    if raw is None:
        raw = ""
    if not isinstance(raw, str):
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"remarks": ["Enter remarks as text."]},
        )
    remarks = raw.strip()
    if required and len(remarks) < REMARKS_MIN:
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"remarks": [f"Enter at least {REMARKS_MIN} characters."]},
        )
    return remarks


def _parse_confirmed_clock_out(raw, log):
    if isinstance(raw, datetime):
        value = raw
    else:
        if not isinstance(raw, str) or not raw.strip():
            raise DomainError(
                "validation_error",
                "Please fix the highlighted fields.",
                422,
                {
                    "clock_out": [
                        "A confirmed clock-out is required for auto-closed logs."
                    ]
                },
            )
        value = parse_datetime(raw.strip())
        if value is None:
            raise DomainError(
                "validation_error",
                "Please fix the highlighted fields.",
                422,
                {"clock_out": ["Enter a valid date and time."]},
            )

    if timezone.is_naive(value):
        value = timezone.make_aware(value, timezone.get_current_timezone())
    value = timezone.localtime(value)

    if value.date() != log.log_date:
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"clock_out": ["The clock-out must be on the log's date."]},
        )
    if value < log.clock_in:
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"clock_out": ["The clock-out cannot be before clock-in."]},
        )
    return value


def approve(log, supervisor, remarks=None, confirmed_clock_out=None):
    """PENDING -> APPROVED with BR-08/09 guards."""
    with transaction.atomic():
        locked = _lock_own_log(log, supervisor)
        if locked.status != DailyLog.Status.PENDING:
            raise DomainError(
                "invalid_transition",
                "Only pending logs can be approved.",
                409,
            )

        clean_remarks = _clean_remarks(remarks, required=False)
        fields = {}
        if not locked.task_summary.strip():
            fields["task_summary"] = [
                "A task summary is required before approval."
            ]

        confirmed = None
        if locked.auto_closed:
            try:
                confirmed = _parse_confirmed_clock_out(
                    confirmed_clock_out, locked
                )
            except DomainError as exc:
                fields.update(exc.fields or {})

        if fields:
            raise DomainError(
                "validation_error",
                "Please fix the highlighted fields.",
                422,
                fields,
            )

        if confirmed is not None:
            locked.clock_out = confirmed
        locked.status = DailyLog.Status.APPROVED
        locked.reviewed_by = supervisor
        locked.reviewed_at = timezone.now()
        locked.remarks = clean_remarks
        locked.save(
            update_fields=[
                "clock_out",
                "status",
                "reviewed_by",
                "reviewed_at",
                "remarks",
                "updated_at",
            ]
        )
    return locked


def reject(log, supervisor, remarks):
    """PENDING -> REJECTED; remarks of at least 5 characters are required."""
    with transaction.atomic():
        locked = _lock_own_log(log, supervisor)
        if locked.status != DailyLog.Status.PENDING:
            raise DomainError(
                "invalid_transition",
                "Only pending logs can be rejected.",
                409,
            )
        clean_remarks = _clean_remarks(remarks, required=True)
        locked.status = DailyLog.Status.REJECTED
        locked.reviewed_by = supervisor
        locked.reviewed_at = timezone.now()
        locked.remarks = clean_remarks
        locked.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "remarks",
                "updated_at",
            ]
        )
    return locked
