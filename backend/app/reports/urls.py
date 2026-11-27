from django.urls import path

from . import api_student, api_supervisor, views

urlpatterns = [
    path("student/summary.pdf", views.export_student_summary, name="student_summary_pdf"),
    path("supervisor/export/students.csv", views.export_students_csv, name="supervisor_students_csv"),
    path("supervisor/export/students/<int:pk>/logs.csv", views.export_student_logs_csv,
         name="supervisor_student_logs_csv"),
    path("supervisor/students/<int:pk>/summary.pdf", views.export_supervisor_summary,
         name="supervisor_student_summary_pdf"),
    # --- Student pages ---
    path(
        "student/reports/",
        views.student_reports_page,
        name="student_reports",
    ),
    # --- Supervisor pages ---
    path(
        "supervisor/reports/",
        views.supervisor_reports_page,
        name="supervisor_reports",
    ),
    # --- Student API ---
    path(
        "api/student/reports/",
        api_student.reports,
        name="api_student_reports",
    ),
    path(
        "api/student/reports/upload/",
        api_student.upload,
        name="api_student_reports_upload",
    ),
    # --- Supervisor API ---
    path(
        "api/supervisor/reports/",
        api_supervisor.list_reports,
        name="api_supervisor_reports_list",
    ),
    path(
        "api/supervisor/reports/<int:pk>/grade/",
        api_supervisor.grade,
        name="api_supervisor_reports_grade",
    ),
    # --- Shared download view ---
    path(
        "reports/<int:pk>/download/",
        views.download_report,
        name="reports_download",
    ),
]
