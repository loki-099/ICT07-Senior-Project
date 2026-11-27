from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render

from app.accounts.models import StudentProfile, SupervisorProfile
from app.reports.services import all_weeks_summary
from app.tracking.models import DailyLog
from app.tracking.services import clock
from app.tracking.services.autoclose import close_stale_logs


@login_required
def supervisor_dashboard(request):
    supervisor = get_object_or_404(SupervisorProfile, user=request.user)
    close_stale_logs(now=clock.server_now(), supervisor=supervisor)
    pending_enrollments = StudentProfile.objects.filter(
        supervisor=supervisor,
        enrollment_status=StudentProfile.EnrollmentStatus.PENDING,
    ).count()
    pending_reviews = DailyLog.objects.filter(
        student__supervisor=supervisor,
        status=DailyLog.Status.PENDING,
    ).count()
    return render(
        request,
        "supervisor/dashboard.html",
        {
            "pending_enrollments": pending_enrollments,
            "pending_reviews": pending_reviews,
            "dashboard_charts": True,
        },
    )


@login_required
def students(request):
    supervisor = get_object_or_404(SupervisorProfile, user=request.user)
    student_list = (
        StudentProfile.objects.filter(supervisor=supervisor)
        .select_related("user")
        .order_by("user__last_name", "user__first_name", "student_number")
    )
    return render(
        request,
        "supervisor/students.html",
        {
            "students": student_list,
            "pending_count": sum(
                1
                for student in student_list
                if student.enrollment_status
                == StudentProfile.EnrollmentStatus.PENDING
            ),
        },
    )


@login_required
def review(request):
    supervisor = get_object_or_404(SupervisorProfile, user=request.user)
    close_stale_logs(now=clock.server_now())
    student_list = (
        StudentProfile.objects.filter(supervisor=supervisor)
        .select_related("user")
        .order_by("user__last_name", "user__first_name", "student_number")
    )
    pending_reviews = DailyLog.objects.filter(
        student__supervisor=supervisor,
        status=DailyLog.Status.PENDING,
    ).count()
    return render(
        request,
        "supervisor/review.html",
        {
            "students": student_list,
            "pending_reviews": pending_reviews,
        },
    )


@login_required
def student_detail(request, pk):
    student = get_object_or_404(
        StudentProfile.objects.select_related("user"), pk=pk, supervisor__user=request.user
    )
    close_stale_logs(student, clock.server_now())
    return render(request, "supervisor/student_detail.html", {
        "student": student,
        "dashboard_charts": True,
        "recent_logs": list(student.daily_logs.order_by("-log_date", "-pk")[:10]),
        "report_weeks": all_weeks_summary(student),
    })
