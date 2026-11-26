from django.urls import path

from . import views_student, views_supervisor

urlpatterns = [
    path(
        "student/dashboard/",
        views_student.student_dashboard,
        name="student_dashboard",
    ),
    path("student/pending/", views_student.pending, name="student_pending"),
    path(
        "supervisor/dashboard/",
        views_supervisor.supervisor_dashboard,
        name="supervisor_dashboard",
    ),
]
