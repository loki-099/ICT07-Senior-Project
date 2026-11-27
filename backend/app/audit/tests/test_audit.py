from pathlib import Path
import re
from unittest.mock import patch

from django.conf import settings
from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from app.audit.models import AuditLog
from app.audit.recorder import record
from app.core.tests.factories import DEFAULT_PASSWORD, create_active_student, create_daily_log
from app.tracking.models import DailyLog


class AuditTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student = create_active_student()
        cls.supervisor = cls.student.supervisor

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_auth_signals_exclude_passwords(self):
        url = reverse("login")
        self.client.post(url, {"username": "attempted", "password": DEFAULT_PASSWORD}, REMOTE_ADDR="192.0.2.9")
        self.client.post(url, {"username": self.student.user.username, "password": DEFAULT_PASSWORD}, REMOTE_ADDR="192.0.2.9")
        self.client.post(reverse("logout"), REMOTE_ADDR="192.0.2.9")
        failed = AuditLog.objects.get(action=AuditLog.Action.LOGIN_FAILED)
        self.assertEqual(failed.details, {"username": "attempted"})
        self.assertIsNone(failed.actor)
        for action in (AuditLog.Action.LOGIN_SUCCESS, AuditLog.Action.LOGOUT):
            event = AuditLog.objects.get(action=action)
            self.assertEqual(event.actor, self.student.user)
            self.assertEqual(event.ip_address, "192.0.2.9")
            self.assertEqual(event.details, {})

    def test_rbac_denial_and_successful_review_are_recorded(self):
        log = create_daily_log(student=self.student, status=DailyLog.Status.PENDING,
                               task_summary="Documented routine work.")
        route = reverse("api_supervisor_log_approve", args=[log.pk])
        self.client.force_login(self.student.user)
        self.assertEqual(self.client.post(route, "{}", content_type="application/json").status_code, 403)
        event = AuditLog.objects.get(action=AuditLog.Action.ACCESS_DENIED)
        self.assertEqual(event.actor, self.student.user)
        self.assertEqual(event.details["path"], route)
        self.assertFalse(AuditLog.objects.filter(action=AuditLog.Action.LOG_APPROVED).exists())
        self.client.force_login(self.supervisor.user)
        self.assertEqual(self.client.post(route, {"remarks": "Reviewed"}, content_type="application/json",
                                          REMOTE_ADDR="192.0.2.7").status_code, 200)
        event = AuditLog.objects.get(action=AuditLog.Action.LOG_APPROVED)
        self.assertEqual((event.actor, event.target_type, event.target_id), (self.supervisor.user, "daily_log", log.pk))
        self.assertEqual(event.details, {"remarks": "Reviewed"})
        self.assertEqual(event.ip_address, "192.0.2.7")

    def test_recorder_failure_does_not_propagate(self):
        with patch("app.audit.recorder.AuditLog.objects.create", side_effect=RuntimeError("unavailable")):
            with self.assertLogs("app.audit.recorder", level="WARNING"):
                record(None, AuditLog.Action.LOGIN_FAILED)

    def test_password_is_stored_as_pbkdf2(self):
        self.assertTrue(self.student.user.password.startswith("pbkdf2_sha256$"))
        self.assertTrue(self.student.user.check_password(DEFAULT_PASSWORD))

    def test_missing_csrf_header_rejected_and_security_headers_present(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.student.user)
        dashboard = client.get(reverse("student_dashboard"))
        self.assertEqual(dashboard["X-Frame-Options"], "DENY")
        self.assertEqual(dashboard["X-Content-Type-Options"], "nosniff")
        self.assertTrue(client.cookies[settings.CSRF_COOKIE_NAME]["httponly"])
        self.assertTrue(client.cookies[settings.SESSION_COOKIE_NAME]["httponly"])
        response = client.post(reverse("api_student_clock_in"), "{}", content_type="application/json")
        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.student.daily_logs.exists())

    def test_task_summary_is_escaped_in_supervisor_detail(self):
        create_daily_log(student=self.student, log_date=timezone.localdate(),
                         status=DailyLog.Status.PENDING, task_summary="<strong>Literal summary</strong>")
        self.client.force_login(self.supervisor.user)
        response = self.client.get(reverse("supervisor_student_detail", args=[self.student.pk]))
        self.assertContains(response, "&lt;strong&gt;Literal summary&lt;/strong&gt;")
        self.assertNotContains(response, "<strong>Literal summary</strong>")

    def test_application_has_no_raw_sql_apis_or_csrf_exemptions(self):
        forbidden = re.compile(r"\.(?:raw|extra)\s*\(|\bcsrf_exempt\b")
        modules = Path(settings.BASE_DIR, "app").rglob("*.py")
        for path in modules:
            if "tests" not in path.parts and "migrations" not in path.parts:
                with self.subTest(path=path):
                    self.assertNotRegex(path.read_text(encoding="utf-8"), forbidden)
