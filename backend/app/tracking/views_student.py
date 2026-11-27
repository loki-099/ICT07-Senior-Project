from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render

from app.accounts.models import StudentProfile
from app.tracking.services import clock
from app.tracking.services.autoclose import close_stale_logs


def _student(request):
    return get_object_or_404(StudentProfile, user=request.user)


@login_required
def student_dashboard(request):
    student = _student(request)
    close_stale_logs(student, clock.server_now())
    return render(
        request, "student/dashboard.html", {"student": student}
    )


@login_required
def logs(request):
    student = _student(request)
    close_stale_logs(student, clock.server_now())
    return render(request, "student/logs.html")


@login_required
def pending(request):
    return render(request, "student/pending.html")
