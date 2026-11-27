import uuid

from django.db import models

from app.accounts.models import StudentProfile, SupervisorProfile
from app.reports.storage import PrivateFileSystemStorage, report_upload_path


class WeeklyReport(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "SUBMITTED", "Submitted"
        PASSED = "PASSED", "Passed"
        REVISE = "REVISE", "Revise"
        FAILED = "FAILED", "Failed"

    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name="weekly_reports",
    )
    week_number = models.PositiveSmallIntegerField()
    file = models.FileField(
        upload_to=report_upload_path,
        storage=PrivateFileSystemStorage(),
    )
    original_filename = models.CharField(max_length=255)
    uploaded_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.SUBMITTED,
    )
    feedback = models.TextField(blank=True)
    graded_by = models.ForeignKey(
        SupervisorProfile,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="graded_reports",
    )
    graded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["student", "week_number"],
                name="uniq_weeklyreport_student_week",
            ),
            models.CheckConstraint(
                check=models.Q(week_number__gte=1),
                name="weeklyreport_week_number_positive",
            ),
        ]
        indexes = [
            models.Index(fields=["student", "status"]),
            models.Index(fields=["status", "uploaded_at"]),
        ]

    def __str__(self):
        return (
            f"{self.student.student_number} — Week {self.week_number} ({self.status})"
        )
