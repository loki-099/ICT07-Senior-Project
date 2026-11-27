"""Student-facing JSON API for weekly reports.

Endpoints:
  GET  /api/student/reports/   → list of all week slots with status (FR-W1)
  POST /api/student/reports/   → upload PDF for a week (FR-W2, FR-W3, BR-11–14)
"""
import os

from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from app.accounts.models import StudentProfile
from app.core.decorators import require_active_enrollment
from app.core.http import DomainError, handle_domain_errors, json_ok
from app.reports.models import WeeklyReport
from app.reports.services import all_weeks_summary, upload_report


def _student(request):
    return request.user.student_profile


@require_http_methods(["GET", "POST"])
def reports(request):
    if request.method == "POST":
        return upload(request)
    return list_reports(request)


def _report_payload(report, request):
    """Minimal report row for the student's grid."""
    download_url = request.build_absolute_uri(
        reverse("reports_download", args=[report.pk])
    ) if report else None
    return {
        "id": report.pk,
        "week_number": report.week_number,
        "status": report.status,
        "feedback": report.feedback,
        "uploaded_at": report.uploaded_at.isoformat(),
        "original_filename": report.original_filename,
        "download_url": download_url,
    }


@require_GET
@require_active_enrollment
@handle_domain_errors
def list_reports(request):
    student = _student(request)
    slots = all_weeks_summary(student)
    # Attach download_url for submitted slots
    for slot in slots:
        if slot["report_id"]:
            slot["download_url"] = request.build_absolute_uri(
                reverse("reports_download", args=[slot["report_id"]])
            )
        else:
            slot["download_url"] = None
    return json_ok({"reports": slots})


@require_POST
@require_active_enrollment
@handle_domain_errors
def upload(request):
    student = _student(request)
    week_number = request.POST.get("week_number")
    uploaded_file = request.FILES.get("file")
    report = upload_report(student, week_number, uploaded_file)
    # Build a fresh slot dict for the updated row
    slot = all_weeks_summary(student, existing_reports={report.week_number: report})
    slot_data = next(
        (s for s in slot if s["week_number"] == report.week_number), None
    )
    if slot_data:
        slot_data["download_url"] = request.build_absolute_uri(
            reverse("reports_download", args=[report.pk])
        )
    return json_ok({"report": slot_data}, status=201)
