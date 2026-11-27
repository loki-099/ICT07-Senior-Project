"""Download view for private report files (FR-W5, ARCHITECTURE §10.3).

Access rules (BR-15):
  - The owning student may download their own report.
  - The student's supervisor may download any of their students' reports.
  - Any other combination returns 404 (not 403, to avoid leaking existence).
"""
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from app.reports.models import WeeklyReport
from app.tracking.services.autoclose import close_stale_logs


@login_required
def download_report(request, pk):
    """Serve a private PDF file (GET /reports/<pk>/download/).

    Permission-checked; audit event set for supervisor downloads.
    """
    report = get_object_or_404(
        WeeklyReport.objects.select_related(
            "student__user", "student__supervisor__user"
        ),
        pk=pk,
    )

    student_profile = getattr(request.user, "student_profile", None)
    supervisor_profile = getattr(request.user, "supervisor_profile", None)

    # BR-15: only the owning student or their direct supervisor
    is_owner = student_profile and report.student_id == student_profile.id
    is_supervisor = (
        supervisor_profile
        and report.student.supervisor_id == supervisor_profile.id
    )

    if not (is_owner or is_supervisor):
        raise Http404  # intentionally 404, not 403 (BR-15)

    # Set audit event for supervisor downloads (Phase 7 will record it)
    if is_supervisor:
        request.audit_event = {
            "action": "REPORT_DOWNLOADED",
            "target_type": "WeeklyReport",
            "target_id": report.pk,
            "details": {
                "student_id": report.student_id,
                "week_number": report.week_number,
            },
        }

    filename = (
        f"week-{report.week_number}-{report.student.student_number}.pdf"
    )
    response = FileResponse(
        report.file.open("rb"),
        as_attachment=True,
        filename=filename,
        content_type="application/pdf",
    )
    response["X-Content-Type-Options"] = "nosniff"
    return response


@login_required
def student_reports_page(request):
    """Server-rendered shell for the student's reports page (FR-W1)."""
    from app.tracking.services import clock
    close_stale_logs(request.user.student_profile, clock.server_now())
    student = request.user.student_profile
    return render(
        request,
        "student/reports.html",
        {
            "student": student,
            "api_reports_url": "/api/student/reports/",
            "api_upload_url": "/api/student/reports/",
        },
    )


@login_required
def supervisor_reports_page(request):
    """Server-rendered shell for the supervisor's reports grading page (FR-W4)."""
    from app.accounts.models import StudentProfile, SupervisorProfile
    from django.shortcuts import get_object_or_404 as goo

    supervisor = goo(SupervisorProfile, user=request.user)
    students = (
        StudentProfile.objects.filter(supervisor=supervisor)
        .select_related("user")
        .order_by("user__last_name", "user__first_name")
    )
    return render(
        request,
        "supervisor/reports.html",
        {
            "supervisor": supervisor,
            "students": students,
        },
    )
