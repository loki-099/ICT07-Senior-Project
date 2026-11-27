from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from app.audit.models import AuditLog
from app.core.tests.factories import create_active_student


class RateLimitTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        clock = patch("app.core.middleware.ratelimit.time", return_value=120.5)
        self.now = clock.start()
        self.addCleanup(clock.stop)

    def test_sixth_login_is_throttled_and_logged_once(self):
        url = reverse("login")
        for _ in range(5):
            self.assertEqual(self.client.post(url, REMOTE_ADDR="192.0.2.1").status_code, 200)
        for _ in range(2):
            response = self.client.post(url, REMOTE_ADDR="192.0.2.1")
            self.assertContains(response, "Too many requests", status_code=429)
            self.assertEqual(response["Retry-After"], "60")
        audit = AuditLog.objects.get(action=AuditLog.Action.RATE_LIMITED)
        self.assertEqual(audit.ip_address, "192.0.2.1")
        self.assertEqual(audit.details, {"scope": "auth", "path": url})
        self.assertEqual(self.client.post(url, REMOTE_ADDR="192.0.2.2").status_code, 200)
        self.now.return_value = 180
        self.assertEqual(self.client.post(url, REMOTE_ADDR="192.0.2.1").status_code, 200)

    @override_settings(RATE_LIMITS={"auth": (5, 60), "api": (1, 60)})
    def test_api_uses_user_across_ips_and_anonymous_ip(self):
        url = reverse("api_student_progress")
        self.assertEqual(self.client.get(url, REMOTE_ADDR="192.0.2.1").status_code, 401)
        self.assertEqual(self.client.get(url, REMOTE_ADDR="192.0.2.2").status_code, 401)
        response = self.client.get(url, REMOTE_ADDR="192.0.2.1")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json()["error"]["code"], "rate_limited")
        student = create_active_student()
        self.client.force_login(student.user)
        self.assertEqual(self.client.get(url, REMOTE_ADDR="192.0.2.1").status_code, 200)
        self.assertEqual(self.client.get(url, REMOTE_ADDR="192.0.2.2").status_code, 429)
        audit = AuditLog.objects.get(action=AuditLog.Action.RATE_LIMITED, actor=student.user)
        self.assertEqual(audit.ip_address, "192.0.2.2")
