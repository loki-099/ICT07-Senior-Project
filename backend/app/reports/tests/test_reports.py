"""Tests for Phase 5 — Reports (PRD §10 acceptance criteria #9 and #10).

Acceptance #9:
  - A .exe renamed .pdf → 422 and nothing stored.
  - A 6 MB PDF → 422.
  - A valid 1 MB PDF → accepted, stored under a randomised name outside static/.

Acceptance #10:
  - Student A's report requested by student B → 404.
  - Student A's report requested by an unrelated supervisor → 404.

Additional:
  - Corrupt/encrypted PDF → 422.
  - Re-upload only allowed when REVISE.
  - Week validity: week 0, future week, week that hasn't started → 422.
  - Grading: REVISE without feedback → 422; PASSED → OK.
"""
import io
import tempfile
from datetime import date, timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from pypdf import PdfWriter

from app.accounts.models import StudentProfile, SupervisorProfile
from app.audit.models import AuditLog
from app.reports.models import WeeklyReport
from app.reports.services import total_weeks, week_bounds, week_due_date

User = get_user_model()


# ---------------------------------------------------------------------------
# Minimal test PDF helpers
# ---------------------------------------------------------------------------

def _minimal_pdf(size=None, *, encrypted=False):
    """Return a one-page PDF, optionally padded to the requested byte count."""
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    if size is not None:
        writer.add_attachment("padding.txt", b"x" * (size - 2048))
    if encrypted:
        writer.encrypt("report-password")
    output = io.BytesIO()
    writer.write(output)
    content = output.getvalue()
    return content if size is None else content.ljust(size, b" ")


def _exe_renamed_pdf():
    """Return bytes that look like a Windows PE binary, not a PDF."""
    return b"MZ" + b"\x00" * 100


def _make_upload_file(content, name="report.pdf"):
    from django.core.files.uploadedfile import SimpleUploadedFile
    return SimpleUploadedFile(name, content, content_type="application/pdf")


# ---------------------------------------------------------------------------
# Base test fixture
# ---------------------------------------------------------------------------

class ReportTestBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.supervisor_user = User.objects.create_user(
            username="sv", password="pass", role="SUPERVISOR",
            email="sv@test.com",
        )
        cls.supervisor = SupervisorProfile.objects.create(
            user=cls.supervisor_user, organization="Org", position="Pos",
        )

        cls.supervisor2_user = User.objects.create_user(
            username="sv2", password="pass", role="SUPERVISOR",
            email="sv2@test.com",
        )
        cls.supervisor2 = SupervisorProfile.objects.create(
            user=cls.supervisor2_user, organization="Org2", position="Pos2",
        )

        today = date.today()
        cls.start = today - timedelta(days=20)
        cls.end = today + timedelta(days=180)

        cls.student_user = User.objects.create_user(
            username="stu", password="pass", role="STUDENT",
            email="stu@test.com", first_name="Alice", last_name="Student",
        )
        cls.student = StudentProfile.objects.create(
            user=cls.student_user,
            student_number="2021-00001",
            program="BSCS",
            host_company="ACME",
            supervisor=cls.supervisor,
            enrollment_status="ACTIVE",
            start_date=cls.start,
            end_date=cls.end,
        )

        cls.student2_user = User.objects.create_user(
            username="stu2", password="pass", role="STUDENT",
            email="stu2@test.com",
        )
        cls.student2 = StudentProfile.objects.create(
            user=cls.student2_user,
            student_number="2021-00002",
            program="BSCS",
            host_company="Corp B",
            supervisor=cls.supervisor,
            enrollment_status="ACTIVE",
            start_date=cls.start,
            end_date=cls.end,
        )


# ---------------------------------------------------------------------------
# Validation tests (FR-W2, BR-14)
# ---------------------------------------------------------------------------

@override_settings(PRIVATE_MEDIA_ROOT=tempfile.mkdtemp())
class TestUploadValidation(ReportTestBase):

    def setUp(self):
        self.client.force_login(self.student_user)
        self.url = reverse("api_student_reports")

    def _post(self, file_content, filename="report.pdf", week_number=1):
        f = _make_upload_file(file_content, filename)
        return self.client.post(self.url, {"week_number": week_number, "file": f})

    def test_valid_pdf_accepted(self):
        """A valid 1 MB PDF is accepted and stored (acceptance #9)."""
        content = _minimal_pdf(size=1024 * 1024)
        resp = self._post(content)
        self.assertEqual(resp.status_code, 201, resp.content)
        report = WeeklyReport.objects.get(student=self.student, week_number=1)
        file_path = Path(report.file.path)
        report_dir = Path(settings.PRIVATE_MEDIA_ROOT) / "reports" / str(self.student.pk)
        self.assertEqual(file_path.parent, report_dir)
        self.assertRegex(file_path.name, r"^week-1-[0-9a-f]{32}\.pdf$")
        self.assertEqual(file_path.read_bytes(), content)
        with self.assertRaises(ValueError):
            _ = report.file.url

    def test_exe_renamed_pdf_rejected(self):
        """A .exe renamed to .pdf is rejected with 422 (acceptance #9)."""
        reports_dir = Path(settings.PRIVATE_MEDIA_ROOT) / "reports"
        stored_files = set(reports_dir.rglob("*.pdf"))
        resp = self._post(_exe_renamed_pdf(), filename="malware.pdf")
        self.assertEqual(resp.status_code, 422, resp.content)
        self.assertEqual(WeeklyReport.objects.filter(student=self.student).count(), 0)
        self.assertEqual(set(reports_dir.rglob("*.pdf")), stored_files)

    def test_oversized_pdf_rejected(self):
        """A 6 MB file is rejected with 422 (acceptance #9)."""
        big = _minimal_pdf(size=6 * 1024 * 1024)
        resp = self._post(big)
        self.assertEqual(resp.status_code, 422, resp.content)
        self.assertEqual(resp.json()["error"]["fields"]["file"], ["File exceeds the 5 MB limit."])
        self.assertEqual(WeeklyReport.objects.filter(student=self.student).count(), 0)

    def test_wrong_extension_rejected(self):
        """A file with a non-.pdf extension is rejected with 422."""
        resp = self._post(_minimal_pdf(), filename="report.docx")
        self.assertEqual(resp.status_code, 422, resp.content)

    def test_corrupt_pdf_rejected(self):
        """A file with correct magic bytes but corrupt content is rejected."""
        corrupt = b"%PDF-1.4\n" + b"this is not a real pdf structure at all!!!"
        resp = self._post(corrupt)
        self.assertEqual(resp.status_code, 422, resp.content)

    def test_no_file_rejected(self):
        """POST without a file returns 422."""
        resp = self.client.post(self.url, {"week_number": 1})
        self.assertEqual(resp.status_code, 422, resp.content)

    def test_encrypted_pdf_rejected(self):
        resp = self._post(_minimal_pdf(encrypted=True))
        self.assertEqual(resp.status_code, 422, resp.content)
        self.assertIn("encrypted", resp.json()["error"]["fields"]["file"][0])
        self.assertFalse(WeeklyReport.objects.filter(student=self.student).exists())

    def test_pdf_is_validated_before_week(self):
        resp = self._post(_exe_renamed_pdf(), week_number=0)
        self.assertEqual(resp.status_code, 422, resp.content)
        self.assertEqual(set(resp.json()["error"]["fields"]), {"file"})


# ---------------------------------------------------------------------------
# Week validity tests (BR-11, BR-13)
# ---------------------------------------------------------------------------

@override_settings(PRIVATE_MEDIA_ROOT=tempfile.mkdtemp())
class TestWeekValidity(ReportTestBase):

    def setUp(self):
        self.client.force_login(self.student_user)
        self.url = reverse("api_student_reports_upload")

    def _post(self, week_number, content=None):
        f = _make_upload_file(content or _minimal_pdf())
        return self.client.post(self.url, {"week_number": week_number, "file": f})

    def test_week_zero_rejected(self):
        resp = self._post(0)
        self.assertEqual(resp.status_code, 422, resp.content)

    def test_future_week_rejected(self):
        """Week that hasn't started yet cannot be uploaded."""
        n = total_weeks(self.student)
        # Find first week in the future
        from app.reports.services import week_bounds
        from django.utils import timezone
        today = timezone.localdate()
        future_week = None
        for w in range(1, n + 1):
            ws, _ = week_bounds(self.student, w)
            if ws > today:
                future_week = w
                break
        if future_week is None:
            self.skipTest("No future week in test data")
        resp = self._post(future_week)
        self.assertEqual(resp.status_code, 422, resp.content)

    def test_week_beyond_total_rejected(self):
        n = total_weeks(self.student)
        resp = self._post(n + 1)
        self.assertEqual(resp.status_code, 422, resp.content)

    def test_reupload_blocked_unless_revise(self):
        """Re-upload is 409 if status is SUBMITTED (not REVISE, BR-13)."""
        # First upload succeeds
        resp1 = self._post(1)
        self.assertEqual(resp1.status_code, 201)
        # Second upload is blocked
        resp2 = self._post(1)
        self.assertEqual(resp2.status_code, 409, resp2.content)

    @override_settings(PRIVATE_MEDIA_ROOT=tempfile.mkdtemp())
    def test_reupload_allowed_when_revise(self):
        """Re-upload succeeds when status is REVISE (BR-13)."""
        # First upload
        resp1 = self._post(1)
        self.assertEqual(resp1.status_code, 201)
        # Supervisor grades as REVISE
        report = WeeklyReport.objects.get(student=self.student, week_number=1)
        report.status = WeeklyReport.Status.REVISE
        report.feedback = "Please revise."
        report.save()
        old_path = Path(report.file.path)
        with self.captureOnCommitCallbacks(execute=True):
            resp2 = self._post(1)
            self.assertTrue(old_path.is_file())
        self.assertEqual(resp2.status_code, 201, resp2.content)
        report.refresh_from_db()
        self.assertEqual(report.status, WeeklyReport.Status.SUBMITTED)
        self.assertTrue(Path(report.file.path).is_file())
        self.assertFalse(old_path.exists())


# ---------------------------------------------------------------------------
# Download permission tests (FR-W5, BR-15, acceptance #10)
# ---------------------------------------------------------------------------

@override_settings(PRIVATE_MEDIA_ROOT=tempfile.mkdtemp())
class TestDownloadPermissions(ReportTestBase):

    def setUp(self):
        # Create a report for student 1
        self.client.force_login(self.student_user)
        url = reverse("api_student_reports_upload")
        f = _make_upload_file(_minimal_pdf())
        resp = self.client.post(url, {"week_number": 1, "file": f})
        self.assertEqual(resp.status_code, 201, resp.content)
        self.report = WeeklyReport.objects.get(student=self.student, week_number=1)
        self.download_url = reverse("reports_download", args=[self.report.pk])

    def test_owner_can_download(self):
        self.client.force_login(self.student_user)
        resp = self.client.get(self.download_url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get("Content-Disposition", ""), f'attachment; filename="week-1-{self.student.student_number}.pdf"')

    def test_own_supervisor_can_download(self):
        self.client.force_login(self.supervisor_user)
        resp = self.client.get(self.download_url)
        self.assertEqual(resp.status_code, 200)
        event = AuditLog.objects.get(action=AuditLog.Action.REPORT_DOWNLOADED, target_id=self.report.pk)
        self.assertEqual(event.actor, self.supervisor_user)

    def test_other_student_gets_404(self):
        """Student B cannot download student A's report (acceptance #10)."""
        self.client.force_login(self.student2_user)
        resp = self.client.get(self.download_url)
        self.assertEqual(resp.status_code, 404)

    def test_unrelated_supervisor_gets_404(self):
        """An unrelated supervisor cannot download the report (acceptance #10)."""
        self.client.force_login(self.supervisor2_user)
        resp = self.client.get(self.download_url)
        self.assertEqual(resp.status_code, 404)

    def test_unauthenticated_redirected(self):
        self.client.logout()
        resp = self.client.get(self.download_url)
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/accounts/login/", resp["Location"])


# ---------------------------------------------------------------------------
# Grading tests (BR-16)
# ---------------------------------------------------------------------------

@override_settings(PRIVATE_MEDIA_ROOT=tempfile.mkdtemp())
class TestGrading(ReportTestBase):

    def setUp(self):
        # Upload a report as the student
        self.client.force_login(self.student_user)
        url = reverse("api_student_reports_upload")
        f = _make_upload_file(_minimal_pdf())
        self.client.post(url, {"week_number": 1, "file": f})
        self.report = WeeklyReport.objects.get(student=self.student, week_number=1)
        self.grade_url = reverse("api_supervisor_reports_grade", args=[self.report.pk])

    def _grade(self, verdict, feedback=""):
        self.client.force_login(self.supervisor_user)
        return self.client.post(
            self.grade_url,
            data=f'{{"verdict": "{verdict}", "feedback": "{feedback}"}}',
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.client.cookies.get("csrftoken", "test").value if self.client.cookies.get("csrftoken") else "test",
        )

    def test_grade_passed(self):
        resp = self._grade("PASSED")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, WeeklyReport.Status.PASSED)
        event = AuditLog.objects.get(action=AuditLog.Action.REPORT_GRADED, target_id=self.report.pk)
        self.assertEqual(event.details, {"verdict": "PASSED"})

    def test_grade_revise_requires_feedback(self):
        resp = self._grade("REVISE", "")
        self.assertEqual(resp.status_code, 422, resp.content)

    def test_grade_failed_requires_feedback(self):
        resp = self._grade("FAILED", "")
        self.assertEqual(resp.status_code, 422, resp.content)

    def test_grade_revise_with_feedback(self):
        resp = self._grade("REVISE", "Please add more detail.")
        self.assertEqual(resp.status_code, 200, resp.content)
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, WeeklyReport.Status.REVISE)

    def test_unrelated_supervisor_gets_404(self):
        self.client.force_login(self.supervisor2_user)
        resp = self.client.post(
            self.grade_url,
            data='{"verdict": "PASSED", "feedback": ""}',
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 404, resp.content)


# ---------------------------------------------------------------------------
# Week math unit tests (BR-11, BR-12)
# ---------------------------------------------------------------------------

class TestWeekMath(TestCase):

    def _make_student(self, start, end):
        """Create a minimal StudentProfile-like object (no DB needed)."""
        class FakeStudent:
            start_date = start
            end_date = end
            enrollment_status = "ACTIVE"
        return FakeStudent()

    def test_total_weeks_7_day_period(self):
        today = date.today()
        s = self._make_student(today, today + timedelta(days=6))
        self.assertEqual(total_weeks(s), 1)

    def test_total_weeks_8_day_period(self):
        today = date.today()
        s = self._make_student(today, today + timedelta(days=7))
        self.assertEqual(total_weeks(s), 2)

    def test_week_bounds_week1(self):
        start = date(2026, 1, 1)
        s = self._make_student(start, start + timedelta(days=90))
        ws, we = week_bounds(s, 1)
        self.assertEqual(ws, date(2026, 1, 1))
        self.assertEqual(we, date(2026, 1, 7))

    def test_week_bounds_week2(self):
        start = date(2026, 1, 1)
        s = self._make_student(start, start + timedelta(days=90))
        ws, we = week_bounds(s, 2)
        self.assertEqual(ws, date(2026, 1, 8))
        self.assertEqual(we, date(2026, 1, 14))

    def test_due_date_uses_grace_days(self):
        start = date(2026, 1, 1)
        s = self._make_student(start, start + timedelta(days=90))
        due = week_due_date(s, 1)
        # Week 1 ends Jan 7; due = Jan 7 + REPORT_GRACE_DAYS
        from django.conf import settings
        self.assertEqual(due, date(2026, 1, 7) + timedelta(days=settings.REPORT_GRACE_DAYS))
