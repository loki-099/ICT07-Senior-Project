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
    path("supervisor/students/<int:pk>/", views_supervisor.student_detail,
         name="supervisor_student_detail"),
    path("api/supervisor/summary/", api_supervisor.summary, name="api_supervisor_summary"),
    path("api/supervisor/risk-summary/", api_supervisor.risk_summary,
         name="api_supervisor_risk_summary"),
    path("api/supervisor/students/", api_supervisor.student_list, name="api_supervisor_students"),
    path("api/supervisor/students/<int:pk>/", api_supervisor.student_detail,
         name="api_supervisor_student_detail"),
    path("api/supervisor/students/<int:pk>/hours-chart/", api_supervisor.student_hours_chart,
         name="api_supervisor_student_hours_chart"),
    path(
        "supervisor/logs/",
        views_supervisor.review,
        name="supervisor_review",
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
        "api/supervisor/logs/",
        api_supervisor.review_logs,
        name="api_supervisor_logs",
    ),
    path(
        "api/supervisor/logs/<int:pk>/approve/",
        api_supervisor.approve_log,
        name="api_supervisor_log_approve",
    ),
    path(
        "api/supervisor/logs/<int:pk>/reject/",
        api_supervisor.reject_log,
        name="api_supervisor_log_reject",
    ),
    path(
        "api/student/clock/status/",
        api_student.clock_status,
        name="api_student_clock_status",
    ),
    path(
        "api/student/progress/",
        api_student.progress,
        name="api_student_progress",
    ),
    path("api/student/hours-chart/", api_student.hours_chart, name="api_student_hours_chart"),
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
]
