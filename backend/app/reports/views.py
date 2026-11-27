"""Download view for private report files (FR-W5, ARCHITECTURE §10.3).

Access rules (BR-15):
  - The owning student may download their own report.
  - The student's supervisor may download any of their students' reports.
  - Any other combination returns 404 (not 403, to avoid leaking existence).
"""
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from app.accounts.models import StudentProfile, SupervisorProfile
from app.audit.models import AuditLog
from app.reports.exports.csv_export import logs_csv, students_csv
from app.reports.exports.pdf_export import summary_pdf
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

    if is_supervisor:
        request.audit_event = {
            "action": AuditLog.Action.REPORT_DOWNLOADED,
            "target_type": "weekly_report",
            "target_id": report.pk,
        }

    filename = (
        f"week-{report.week_number}-{report.student.student_number}.pdf"
    )
    try:
        pdf = report.file.open("rb")
    except FileNotFoundError:
        return render(request, "errors/404.html", {"report_unavailable": True}, status=404)
    response = FileResponse(
        pdf,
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
    supervisor = get_object_or_404(SupervisorProfile, user=request.user)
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


def _export_event(request, action, filename, target_type, target_id):
    request.audit_event = {
        "action": action,
        "target_type": target_type,
        "target_id": target_id,
        "details": {"file": filename},
    }


def _supervised_export_student(request, pk):
    # BR-15: the scoped lookup gives foreign students and unknown IDs the same 404.
    return get_object_or_404(
        StudentProfile.objects.select_related("user", "supervisor__user"),
        pk=pk, supervisor__user=request.user,
    )


@login_required
@require_GET
@never_cache
def export_students_csv(request):
    supervisor = get_object_or_404(SupervisorProfile, user=request.user)
    close_stale_logs(supervisor=supervisor)
    response = students_csv(supervisor)
    _export_event(request, AuditLog.Action.EXPORT_CSV, "students.csv", "students", supervisor.pk)
    return response


@login_required
@require_GET
@never_cache
def export_student_logs_csv(request, pk):
    student = _supervised_export_student(request, pk)
    close_stale_logs(student)
    response = logs_csv(student)
    _export_event(request, AuditLog.Action.EXPORT_CSV, "logs.csv", "student", student.pk)
    return response


def _export_summary(request, student):
    close_stale_logs(student)
    response = summary_pdf(student)
    _export_event(request, AuditLog.Action.EXPORT_PDF, "summary.pdf", "student", student.pk)
    return response


@login_required
@require_GET
@never_cache
def export_supervisor_summary(request, pk):
    return _export_summary(request, _supervised_export_student(request, pk))


@login_required
@require_GET
@never_cache
def export_student_summary(request):
    student = get_object_or_404(
        StudentProfile.objects.select_related("user", "supervisor__user"), user=request.user
    )
    return _export_summary(request, student)
