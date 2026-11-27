from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    class Action(models.TextChoices):
        LOGIN_SUCCESS = "LOGIN_SUCCESS", "Login success"
        LOGIN_FAILED = "LOGIN_FAILED", "Login failed"
        LOGOUT = "LOGOUT", "Logout"
        ENROLLMENT_APPROVED = "ENROLLMENT_APPROVED", "Enrollment approved"
        ENROLLMENT_DATES_CHANGED = "ENROLLMENT_DATES_CHANGED", "Enrollment dates changed"
        LOG_APPROVED = "LOG_APPROVED", "Log approved"
        LOG_REJECTED = "LOG_REJECTED", "Log rejected"
        LOG_TIME_CONFIRMED = "LOG_TIME_CONFIRMED", "Log time confirmed"
        REPORT_GRADED = "REPORT_GRADED", "Report graded"
        REPORT_DOWNLOADED = "REPORT_DOWNLOADED", "Report downloaded"
        EXPORT_CSV = "EXPORT_CSV", "CSV exported"
        EXPORT_PDF = "EXPORT_PDF", "PDF exported"
        ACCESS_DENIED = "ACCESS_DENIED", "Access denied"
        RATE_LIMITED = "RATE_LIMITED", "Rate limited"

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=32, choices=Action.choices, db_index=True)
    target_type = models.CharField(max_length=32, blank=True)
    target_id = models.PositiveBigIntegerField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        indexes = [
            models.Index(fields=["action", "created_at"]),
            models.Index(fields=["actor", "created_at"]),
        ]
