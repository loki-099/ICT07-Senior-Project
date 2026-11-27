"""Domain services for the reports app.

Week numbering (BR-11):
  Week N covers [start + 7(N-1), start + 7N - 1].
  Total weeks = ceil(((end - start).days + 1) / 7).

A report for week N may be uploaded once the week has started (i.e. today >= week_start).

Due date (BR-12):
  Week N ends on start + 7N - 1.
  Due = week_end + REPORT_GRACE_DAYS.
  A report is overdue if due_date < today and no report row exists.

Re-upload (BR-13):
  Allowed only when report status == REVISE.
  Old file is deleted after the new row is committed.
"""
import math
import os
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from app.core.http import DomainError
from app.reports.models import WeeklyReport
from app.reports.validators import validate_report_pdf


# ---------------------------------------------------------------------------
# Week helpers
# ---------------------------------------------------------------------------

def total_weeks(student):
    """Total number of OJT weeks (BR-11)."""
    if not student.start_date or not student.end_date:
        return 0
    return math.ceil(((student.end_date - student.start_date).days + 1) / 7)


def week_bounds(student, week_number):
    """Return (week_start, week_end) for week N (1-indexed, BR-11)."""
    n = week_number
    start = student.start_date + timedelta(days=7 * (n - 1))
    end = student.start_date + timedelta(days=7 * n - 1)
    return start, end


def week_due_date(student, week_number):
    """Due date for week N = week_end + REPORT_GRACE_DAYS (BR-12)."""
    _, week_end = week_bounds(student, week_number)
    return week_end + timedelta(days=settings.REPORT_GRACE_DAYS)


def all_weeks_summary(student, existing_reports=None):
    """Return a list of week-slot dicts for the student's report page.

    If existing_reports is a dict {week_number: WeeklyReport}, it is used
    directly (avoids a second query when the caller already fetched them).
    """
    today = timezone.localdate()
    n_weeks = total_weeks(student)
    if existing_reports is None:
        reports_by_week = {
            r.week_number: r
            for r in WeeklyReport.objects.filter(student=student)
        }
    else:
        reports_by_week = existing_reports

    slots = []
    for n in range(1, n_weeks + 1):
        w_start, w_end = week_bounds(student, n)
        due = w_due = week_due_date(student, n)
        report = reports_by_week.get(n)
        has_started = today >= w_start

        if report:
            status = report.status
            feedback = report.feedback
            uploaded_at = report.uploaded_at
            report_id = report.pk
            can_upload = status == WeeklyReport.Status.REVISE and has_started
        else:
            status = "OVERDUE" if due < today and has_started else ("NOT_SUBMITTED" if has_started else "UPCOMING")
            feedback = ""
            uploaded_at = None
            report_id = None
            can_upload = has_started

        slots.append({
            "week_number": n,
            "week_start": w_start.isoformat(),
            "week_end": w_end.isoformat(),
            "due_date": w_due.isoformat(),
            "status": status,
            "feedback": feedback,
            "uploaded_at": uploaded_at.isoformat() if uploaded_at else None,
            "report_id": report_id,
            "is_overdue": (not report) and due < today and has_started,
            "can_upload": can_upload,
        })
    return slots


# ---------------------------------------------------------------------------
# Upload service
# ---------------------------------------------------------------------------

def upload_report(student, week_number_raw, uploaded_file):
    """Validate and store a weekly report PDF.

    Returns the saved WeeklyReport instance.
    Raises DomainError for business-rule violations (FR-W2, BR-11, BR-13).
    """
    # Validate the PDF before checking week validity (FR-W2, BR-14).
    if uploaded_file is None:
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"file": ["No file was uploaded."]},
        )
    try:
        validate_report_pdf(uploaded_file)
    except ValidationError as exc:
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"file": list(exc.messages)},
        ) from exc

    # Parse week number
    try:
        week_number = int(week_number_raw)
    except (TypeError, ValueError):
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"week_number": ["Enter a valid week number."]},
        )

    if week_number < 1:
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"week_number": ["Week number must be at least 1."]},
        )

    n_weeks = total_weeks(student)
    if n_weeks == 0:
        raise DomainError(
            "not_enrolled",
            "Your OJT period has not been set.",
            403,
        )

    # Week must exist within the OJT period (BR-11)
    if week_number > n_weeks:
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"week_number": [f"Week {week_number} does not exist in your OJT period."]},
        )

    # Week must have started (BR-11)
    w_start, _ = week_bounds(student, week_number)
    if timezone.localdate() < w_start:
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"week_number": ["This week has not started yet."]},
        )

    original_name = os.path.basename(uploaded_file.name)

    with transaction.atomic():
        # Serialize submissions even when the report row does not exist yet.
        type(student).objects.select_for_update().get(pk=student.pk)
        existing = WeeklyReport.objects.select_for_update().filter(
            student=student, week_number=week_number
        ).first()
        # Re-upload only allowed when REVISE (BR-13)
        if existing and existing.status != WeeklyReport.Status.REVISE:
            raise DomainError(
                "already_submitted",
                "A report for this week has already been submitted. Re-upload is only allowed when status is REVISE.",
                409,
            )

        old_file_name = existing.file.name if existing else None

        if existing:
            # Update in-place; file field will be replaced
            existing.file = uploaded_file
            existing.original_filename = original_name
            existing.status = WeeklyReport.Status.SUBMITTED
            existing.feedback = ""
            existing.graded_by = None
            existing.graded_at = None
            existing.save()
            report = existing
        else:
            report = WeeklyReport.objects.create(
                student=student,
                week_number=week_number,
                file=uploaded_file,
                original_filename=original_name,
                status=WeeklyReport.Status.SUBMITTED,
            )

        # Delete the old file after the new row is committed (BR-13)
        if old_file_name:
            def _delete_old():
                try:
                    report.file.storage.delete(old_file_name)
                except Exception:
                    pass  # best-effort; never break the user action

            transaction.on_commit(_delete_old)

    return report


# ---------------------------------------------------------------------------
# Grade service
# ---------------------------------------------------------------------------

def grade_report(report, supervisor, verdict, feedback):
    """Grade a weekly report (BR-16).

    verdict: 'PASSED' | 'REVISE' | 'FAILED'
    feedback is required (≥ 5 chars) for REVISE and FAILED; optional for PASSED.
    A supervisor may re-grade at any time.
    """
    valid_verdicts = {
        WeeklyReport.Status.PASSED,
        WeeklyReport.Status.REVISE,
        WeeklyReport.Status.FAILED,
    }
    if verdict not in valid_verdicts:
        raise DomainError(
            "validation_error",
            "Please fix the highlighted fields.",
            422,
            {"verdict": [f"Invalid verdict. Choose from: {', '.join(valid_verdicts)}"]},
        )

    # BR-16: feedback required for REVISE and FAILED
    feedback = (feedback or "").strip()
    if verdict in (WeeklyReport.Status.REVISE, WeeklyReport.Status.FAILED):
        if len(feedback) < 5:
            raise DomainError(
                "validation_error",
                "Please fix the highlighted fields.",
                422,
                {"feedback": ["Feedback is required (at least 5 characters) for Revise and Failed verdicts."]},
            )

    report.status = verdict
    report.feedback = feedback
    report.graded_by = supervisor
    report.graded_at = timezone.now()
    report.save(update_fields=["status", "feedback", "graded_by", "graded_at"])
    return report
