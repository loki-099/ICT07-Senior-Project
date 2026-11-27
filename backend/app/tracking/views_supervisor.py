from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render

from app.accounts.models import StudentProfile, SupervisorProfile


@login_required
def supervisor_dashboard(request):
    supervisor = get_object_or_404(SupervisorProfile, user=request.user)
    pending_enrollments = StudentProfile.objects.filter(
        supervisor=supervisor,
        enrollment_status=StudentProfile.EnrollmentStatus.PENDING,
    ).count()
    return render(
        request,
        "supervisor/dashboard.html",
        {"pending_enrollments": pending_enrollments},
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
