from datetime import datetime, timedelta
from io import StringIO
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.management import call_command, CommandError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from pypdf import PdfReader

from app.accounts.models import StudentProfile, SupervisorProfile, User
from app.reports.models import WeeklyReport
from app.tracking.models import DailyLog
from app.tracking.services.risk import compute_risk


class DemoSeedTests(TestCase):
    @override_settings(DEBUG=False)
    def test_refuses_when_debug_is_disabled(self):
        with self.assertRaisesMessage(CommandError, "requires DEBUG=True"):
            call_command("seed_demo")
        self.assertFalse(User.objects.exists())

    def test_creates_idempotent_demo_data_and_restores_missing_pdf(self):
        now = timezone.make_aware(datetime(2026, 11, 27, 10))
        with TemporaryDirectory() as media, override_settings(DEBUG=True, PRIVATE_MEDIA_ROOT=media):
            with patch("django.utils.timezone.now", return_value=now):
                call_command("seed_demo", stdout=StringIO())
            self.assertEqual(User.objects.count(), 12)
            self.assertEqual(SupervisorProfile.objects.get(user__username="supervisor1").students.count(), 8)
            self.assertEqual(SupervisorProfile.objects.get(user__username="supervisor2").students.count(), 2)
            for user in User.objects.all():
                self.assertTrue(user.password.startswith("pbkdf2_sha256$"))
            self.assertTrue(User.objects.get(username="student2").check_password("Demo@12345"))
            expected = ["ON_TRACK", "ON_TRACK", "AT_RISK", "CRITICAL", "ON_TRACK"]
            students = StudentProfile.objects.filter(user__username__in=[
                "student1", "student2", "student3", "student4", "student5"
            ]).order_by("student_number")
            self.assertEqual([compute_risk(student, now.date()).status for student in students], expected)
            self.assertEqual(set(WeeklyReport.objects.values_list("status", flat=True)), set(WeeklyReport.Status.values))
            self.assertTrue(DailyLog.objects.filter(auto_closed=True).exists())
            counts = (DailyLog.objects.count(), WeeklyReport.objects.count())

            report = WeeklyReport.objects.first()
            with report.file.open("rb") as file:
                self.assertEqual(len(PdfReader(file).pages), 1)
            report.file.storage.delete(report.file.name)
            self.client.force_login(report.student.user)
            response = self.client.get(reverse("reports_download", args=[report.pk]))
            self.assertContains(response, "PDF file is unavailable", status_code=404)
            with patch("django.utils.timezone.now", return_value=now + timedelta(days=14)):
                call_command("seed_demo", stdout=StringIO())
            self.assertEqual(counts, (DailyLog.objects.count(), WeeklyReport.objects.count()))
            self.assertTrue(report.file.storage.exists(report.file.name))
