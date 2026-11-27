from django.urls import path

from . import api_student, api_supervisor, views_student, views_supervisor

urlpatterns = [
    path(
        "student/dashboard/",
        views_student.student_dashboard,
        name="student_dashboard",
    ),
    path("student/pending/", views_student.pending, name="student_pending"),
    path("student/logs/", views_student.logs, name="student_logs"),
    path(
        "supervisor/dashboard/",
        views_supervisor.supervisor_dashboard,
        name="supervisor_dashboard",
    ),
    path(
        "supervisor/students/",
        views_supervisor.students,
        name="supervisor_students",
    ),
    path(
        "api/supervisor/students/<int:pk>/enroll/",
        api_supervisor.enroll_student,
        name="api_supervisor_enroll",
    ),
    path(
        "api/supervisor/students/<int:pk>/dates/",
        api_supervisor.update_student_dates,
        name="api_supervisor_dates",
    ),
    path(
        "api/student/clock/status/",
        api_student.clock_status,
        name="api_student_clock_status",
    ),
    path(
        "api/student/clock/in/",
        api_student.clock_in,
        name="api_student_clock_in",
    ),
    path(
        "api/student/clock/out/",
        api_student.clock_out,
        name="api_student_clock_out",
    ),
    path(
        "api/student/logs/",
        api_student.logs,
        name="api_student_logs",
    ),
    path(
        "api/student/logs/<int:pk>/",
        api_student.edit_log,
        name="api_student_log_edit",
    ),
    path(
        "api/student/reports/",
        api_student.upload_report,
        name="api_student_reports",
    ),
]
