from django.conf import settings
from django.db.models import DurationField, ExpressionWrapper, F, Q, Sum
from django.db.models.functions import TruncWeek
from django.utils import timezone

from app.tracking.models import DailyLog

def log_duration(prefix=""):
    return ExpressionWrapper(
        F(f"{prefix}clock_out") - F(f"{prefix}clock_in"), output_field=DurationField()
    )


DURATION = log_duration()


def _to_hours(value):
    if not value:
        return 0.0
    return round(value.total_seconds() / 3600, 2)


def _as_date(value):
    return value.date() if hasattr(value, "date") else value


def hours_summary(student):
    """BR-02: only APPROVED logs count toward progress; pending is informational."""
    agg = DailyLog.objects.filter(
        student=student, clock_out__isnull=False
    ).aggregate(
        approved=Sum(
            DURATION, filter=Q(status=DailyLog.Status.APPROVED)
        ),
        pending=Sum(
            DURATION, filter=Q(status=DailyLog.Status.PENDING)
        ),
    )
    return summarize_hours(_to_hours(agg["approved"]), _to_hours(agg["pending"]))


def summarize_hours(approved, pending):
    required = settings.OJT_REQUIRED_HOURS
    return {
        "approved_hours": approved,
        "pending_hours": pending,
        "remaining_hours": max(0.0, round(required - approved, 2)),
        "required_hours": required,
        "percent": min(100.0, round(approved / required * 100, 1)),
    }


def days_left(student, today=None):
    """Inclusive calendar days until the OJT end date, never negative."""
    if student.end_date is None:
        return 0
    today = today or timezone.localdate()
    return max(0, (student.end_date - today).days + 1)


def progress_summary(student, today=None):
    data = hours_summary(student)
    data["days_left"] = days_left(student, today)
    return data


def weekly_hours(student, weeks=8):
    """Weekly approved/pending hours grouped by Monday-start week (BR-02)."""
    try:
        weeks = int(weeks)
    except (TypeError, ValueError):
        weeks = 8
    weeks = max(1, min(weeks, 52))

    queryset = (
        DailyLog.objects.filter(
            student=student,
            clock_out__isnull=False,
            status__in=[
                DailyLog.Status.APPROVED,
                DailyLog.Status.PENDING,
            ],
        )
        .annotate(week=TruncWeek("log_date"))
        .values("week")
        .annotate(
            approved=Sum(
                DURATION, filter=Q(status=DailyLog.Status.APPROVED)
            ),
            pending=Sum(
                DURATION, filter=Q(status=DailyLog.Status.PENDING)
            ),
        )
        .order_by("week")
    )
    rows = list(queryset)[-weeks:]
    return [
        {
            "week_start": _as_date(row["week"]),
            "approved_hours": _to_hours(row["approved"]),
            "pending_hours": _to_hours(row["pending"]),
        }
        for row in rows
    ]


def hours_chart(student, weeks=8):
    rows = weekly_hours(student, weeks)
    return {
        "labels": [f'{row["week_start"]:%b} {row["week_start"].day}' for row in rows],
        "approved": [row["approved_hours"] for row in rows],
        "pending": [row["pending_hours"] for row in rows],
    }
