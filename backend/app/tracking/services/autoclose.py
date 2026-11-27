from datetime import datetime

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from app.tracking.models import DailyLog


def close_stale_logs(student=None, now=None, *, supervisor=None):
    """Idempotently auto-close OPEN logs per BR-07.

    Closes logs from previous dates and, after the configured cutoff, today's
    logs as well. ``now`` exists for deterministic tests; production callers
    omit it so the server clock is authoritative (BR-03).
    """
    current = timezone.localtime(now) if now is not None else timezone.localtime()
    today = current.date()
    cutoff_time = settings.OJT_AUTO_CLOSE_TIME

    stale_filter = Q(log_date__lt=today)
    if current.time() >= cutoff_time:
        stale_filter |= Q(log_date=today)

    closed = 0
    with transaction.atomic():
        logs = (
            DailyLog.objects.select_for_update()
            .filter(status=DailyLog.Status.OPEN)
            .filter(stale_filter)
        )
        if student is not None:
            logs = logs.filter(student=student)
        if supervisor is not None:
            logs = logs.filter(student__supervisor=supervisor)
        for log in logs:
            cutoff_dt = timezone.make_aware(
                datetime.combine(log.log_date, cutoff_time),
                timezone.get_current_timezone(),
            )
            log.clock_out = max(cutoff_dt, log.clock_in)
            log.status = DailyLog.Status.PENDING
            log.auto_closed = True
            log.save(
                update_fields=["clock_out", "status", "auto_closed", "updated_at"]
            )
            closed += 1
    return closed
