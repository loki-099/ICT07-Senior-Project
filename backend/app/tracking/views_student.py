from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render

from app.accounts.models import StudentProfile
from app.reports.services import all_weeks_summary
from app.tracking.services import clock
from app.tracking.services.autoclose import close_stale_logs
from app.tracking.services.risk import RISK_LABELS, progress_with_risk


def _student(request):
    return get_object_or_404(StudentProfile, user=request.user)


@login_required
def student_dashboard(request):
    student = _student(request)
    close_stale_logs(student, clock.server_now())
    progress, risk = progress_with_risk(student)
    return render(
        request,
        "student/dashboard.html",
        {
            "student": student,
            "dashboard_charts": True,
            "progress": progress,
            "risk": risk,
            "risk_label": RISK_LABELS[risk.status],
            "recent_logs": list(student.daily_logs.order_by("-log_date", "-pk")[:5]),
            "report_weeks": all_weeks_summary(student),
        },
    )


@login_required
def logs(request):
    student = _student(request)
    close_stale_logs(student, clock.server_now())
    return render(request, "student/logs.html")


@login_required
def pending(request):
    return render(request, "student/pending.html")
