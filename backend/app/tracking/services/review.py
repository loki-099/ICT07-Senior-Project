from django.db import transaction

from app.core.http import DomainError
from app.tracking.models import DailyLog
from app.tracking.services.clock import validate_task_summary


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
