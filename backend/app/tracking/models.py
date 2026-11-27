from django.db import models

from app.accounts.models import StudentProfile, SupervisorProfile


class DailyLog(models.Model):
    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    student = models.ForeignKey(
        StudentProfile, on_delete=models.CASCADE, related_name="daily_logs"
    )
    log_date = models.DateField()
    clock_in = models.DateTimeField()
    clock_out = models.DateTimeField(null=True, blank=True)
    task_summary = models.TextField(blank=True)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.OPEN
    )
    auto_closed = models.BooleanField(default=False)
    reviewed_by = models.ForeignKey(
        SupervisorProfile,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_logs",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    remarks = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["student", "log_date"], name="uniq_dailylog_student_date"
            ),
            models.CheckConstraint(
                check=(
                    models.Q(clock_out__isnull=True)
                    | models.Q(clock_out__gte=models.F("clock_in"))
                ),
                name="dailylog_clockout_after_clockin",
            ),
            models.CheckConstraint(
                check=(
                    models.Q(status="OPEN")
                    | models.Q(clock_out__isnull=False)
                ),
                name="dailylog_nonopen_requires_clockout",
            ),
        ]
        indexes = [
            models.Index(fields=["student", "status"]),
            models.Index(fields=["status", "log_date"]),
            models.Index(fields=["log_date"]),
        ]

    def __str__(self):
        return f"{self.student.student_number} — {self.log_date} ({self.status})"
