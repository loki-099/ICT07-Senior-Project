from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta
from fractions import Fraction

from django.conf import settings
from django.db.models import Q, Sum, Value
from django.db.models.functions import Concat
from django.utils import timezone

from app.accounts.models import StudentProfile
from app.reports.models import WeeklyReport
from app.reports.services import total_weeks, week_due_date
from app.tracking.models import DailyLog
from app.tracking.services.hours import (
    _to_hours, hours_summary, log_duration, progress_summary, summarize_hours,
)

RISK_LABELS = {
    "ON_TRACK": "On Track",
    "AT_RISK": "At Risk",
    "CRITICAL": "Critical",
}


@dataclass
class RiskResult:
    status: str
    behind_pct: float
    missed_days: int
    overdue_reports: int
    reasons: list[str]


def weekdays_between(start, end):
    days = max(0, (end - start).days + 1)
    weeks, remainder = divmod(days, 7)
    return weeks * 5 + sum((start.weekday() + offset) % 7 < 5 for offset in range(remainder))


def compute_risk(student, today=None, *, credited_hours=None, approved_hours=None,
                 logged_dates=None, report_weeks=None):
    """Compute the BR-17 risk from inclusive OJT dates and local calendar days."""
    today = today or timezone.localdate()
    start, end = student.start_date, student.end_date
    required = settings.OJT_REQUIRED_HOURS
    if student.enrollment_status != "ACTIVE" or not start or not end or today < start:
        return RiskResult("ON_TRACK", 0, 0, 0, [])

    if credited_hours is None:
        progress = hours_summary(student)
        credited_hours = round(progress["approved_hours"] + progress["pending_hours"], 2)
        approved_hours = progress["approved_hours"]
    elif approved_hours is None:
        approved_hours = (
            0 if credited_hours < required
            else hours_summary(student)["approved_hours"]
        )
    if approved_hours >= required:
        return RiskResult("ON_TRACK", 0, 0, 0, [])

    yesterday = today - timedelta(days=1)
    window_start = today - timedelta(days=7)
    if logged_dates is None:
        logged_dates = set(student.daily_logs.filter(
            log_date__range=(window_start, yesterday)
        ).values_list("log_date", flat=True))
    if report_weeks is None:
        report_weeks = set(student.weekly_reports.values_list("week_number", flat=True))

    total = weekdays_between(start, end)
    elapsed = weekdays_between(start, min(yesterday, end))
    expected = Fraction(required * elapsed, total) if total else 0
    # Preserve exact pace boundaries until the result is formatted for display.
    credited = Fraction(str(credited_hours))
    behind = max(0, (expected - credited) / expected * 100) if expected else 0
    missed = sum(
        start <= day <= end and day.weekday() < 5 and day not in logged_dates
        for day in (today - timedelta(days=offset) for offset in range(1, 8))
    )
    overdue = sum(
        week_due_date(student, week) < today and week not in report_weeks
        for week in range(1, total_weeks(student) + 1)
    )
    status = "ON_TRACK"
    reasons = []
    for level in ("CRITICAL", "AT_RISK"):
        limits = settings.RISK_THRESHOLDS[level]
        triggers = [
            (behind > limits["behind_pct"], f"{float(behind):.1f}% behind expected pace"),
            (missed >= limits["missed_days"], f"{missed} missed days in last 7"),
            (overdue >= limits["overdue_reports"], f"{overdue} overdue report(s)"),
        ]
        if any(triggered for triggered, _ in triggers) and status == "ON_TRACK":
            status = level
        for triggered, reason in triggers:
            if triggered and reason not in reasons:
                reasons.append(reason)
    return RiskResult(status, round(float(behind), 2), missed, overdue, reasons)


def progress_with_risk(student):
    today = timezone.localdate()
    progress = progress_summary(student, today)
    risk = compute_risk(
        student, today, approved_hours=progress["approved_hours"],
        credited_hours=round(progress["approved_hours"] + progress["pending_hours"], 2),
    )
    return progress, risk


def supervisor_risk_rows(supervisor, today, *, search=None, enrollment=None):
    """Load hours in one annotated query and risk inputs in two bulk queries."""
    students = StudentProfile.objects.filter(supervisor=supervisor)
    if search:
        students = students.alias(
            full_name=Concat("user__first_name", Value(" "), "user__last_name")
        ).filter(
            Q(full_name__icontains=search)
            | Q(user__username__icontains=search)
            | Q(student_number__icontains=search)
        )
    if enrollment:
        students = students.filter(enrollment_status=enrollment)
    students = list(students.select_related("user").annotate(
        approved_duration=Sum(
            log_duration("daily_logs__"), filter=Q(daily_logs__status=DailyLog.Status.APPROVED)
        ),
        pending_duration=Sum(
            log_duration("daily_logs__"), filter=Q(daily_logs__status=DailyLog.Status.PENDING)
        ),
    ))
    if not students:
        return []

    student_ids = [student.pk for student in students]
    dates = defaultdict(set)
    for student_id, day in DailyLog.objects.filter(
        student_id__in=student_ids,
        log_date__range=(today - timedelta(days=7), today - timedelta(days=1)),
    ).values_list("student_id", "log_date"):
        dates[student_id].add(day)
    weeks = defaultdict(set)
    for student_id, week in WeeklyReport.objects.filter(
        student_id__in=student_ids
    ).values_list("student_id", "week_number"):
        weeks[student_id].add(week)

    rows = []
    for student in students:
        approved = _to_hours(student.approved_duration)
        pending = _to_hours(student.pending_duration)
        risk = compute_risk(
            student, today, credited_hours=round(approved + pending, 2), approved_hours=approved,
            logged_dates=dates[student.pk], report_weeks=weeks[student.pk],
        )
        rows.append((student, summarize_hours(approved, pending), risk))
    return rows
