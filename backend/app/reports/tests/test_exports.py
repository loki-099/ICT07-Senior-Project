import csv
from codecs import BOM_UTF8
from datetime import datetime, time, timedelta
from io import BytesIO, StringIO
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from pypdf import PdfReader

from app.audit.models import AuditLog
from app.core.tests.factories import create_active_student, create_daily_log, create_student
from app.reports.exports.csv_export import safe_cell
from app.reports.models import WeeklyReport
from app.tracking.models import DailyLog


class ExportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        today = timezone.localdate()
        cls.now = timezone.make_aware(datetime.combine(today, time(18)))
        cls.student = create_active_student(
            username="exported", start_date=today - timedelta(days=28),
            end_date=today + timedelta(days=14),
        )
        cls.supervisor = cls.student.supervisor
        cls.pending = create_student(supervisor=cls.supervisor, username="pending-roster")
        cls.foreign = create_active_student(username="foreign-student")
        cls.student.host_company = "=Placement, Inc."
        cls.student.save(update_fields=["host_company"])
        cls.approved_log = create_daily_log(
            student=cls.student, log_date=today - timedelta(days=3),
            status=DailyLog.Status.APPROVED, task_summary="<strong>Literal summary</strong> & notes",
        )
        cls.pending_log = create_daily_log(
            student=cls.student, log_date=today - timedelta(days=2),
            status=DailyLog.Status.PENDING, task_summary="Pending summary text.",
        )
        cls.open_log = create_daily_log(
            student=cls.student, log_date=today, status=DailyLog.Status.OPEN,
        )
        WeeklyReport.objects.create(
            student=cls.student, week_number=1, file="reports/example.pdf",
            original_filename="example.pdf", status=WeeklyReport.Status.PASSED,
        )

    def setUp(self):
        clock = patch("django.utils.timezone.now", return_value=self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.client.force_login(self.supervisor.user)

    def assert_attachment(self, response, filename, content_type):
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], content_type)
        self.assertEqual(response["Content-Disposition"], f'attachment; filename="{filename}"')
        self.assertIn("no-store", response["Cache-Control"])

    def assert_export_event(self, action, target_type, target_id, filename, actor):
        event = AuditLog.objects.get(action=action, target_type=target_type, target_id=target_id)
        self.assertEqual(event.details, {"file": filename})
        self.assertEqual(event.actor, actor)
        self.assertEqual(event.ip_address, "192.0.2.10")

    def test_roster_csv_is_scoped_and_spreadsheet_safe(self):
        response = self.client.get(reverse("supervisor_students_csv"), REMOTE_ADDR="192.0.2.10")
        self.assert_attachment(response, "students.csv", "text/csv; charset=utf-8")
        self.assertTrue(response.content.startswith(BOM_UTF8))
        rows = {
            row["student_number"]: row
            for row in csv.DictReader(StringIO(response.content.decode("utf-8-sig")))
        }
        self.assertEqual(set(rows), {self.student.student_number, self.pending.student_number})
        row = rows[self.student.student_number]
        self.assertEqual(row["company"], "'=Placement, Inc.")
        self.assertEqual(row["approved_hours"], "9.0")
        self.assertEqual(row["pending_hours"], "9.0")
        self.assertEqual(rows[self.pending.student_number]["start"], "")
        self.assert_export_event(
            AuditLog.Action.EXPORT_CSV, "students", self.supervisor.pk, "students.csv", self.supervisor.user
        )

    def test_logs_csv_preserves_plain_text_and_neutralizes_formula_prefix(self):
        self.approved_log.remarks = "@Note, with commas and\na newline"
        self.approved_log.save(update_fields=["remarks"])
        response = self.client.get(
            reverse("supervisor_student_logs_csv", args=[self.student.pk]), REMOTE_ADDR="192.0.2.10"
        )
        self.assert_attachment(response, "logs.csv", "text/csv; charset=utf-8")
        rows = list(csv.DictReader(StringIO(response.content.decode("utf-8-sig"))))
        approved, pending, latest = rows
        self.assertEqual(approved["task_summary"], self.approved_log.task_summary)
        self.assertEqual(approved["remarks"], "'" + self.approved_log.remarks)
        self.assertEqual(approved["hours"], "9.0")
        self.assertEqual(pending["status"], "PENDING")
        self.assertEqual(latest["status"], "OPEN")
        self.assertEqual((latest["clock_out"], latest["hours"]), ("", ""))
        self.assert_export_event(
            AuditLog.Action.EXPORT_CSV, "student", self.student.pk, "logs.csv", self.supervisor.user
        )

    def test_safe_cell_handles_all_documented_prefixes(self):
        for prefix in "=+-@\t\r":
            with self.subTest(prefix=prefix):
                self.assertEqual(safe_cell(prefix + "text"), "'" + prefix + "text")
        self.assertEqual(safe_cell(None), "")
        self.assertEqual(safe_cell(12.5), "12.5")

    def test_supervisor_pdf_renders_summary_and_audits(self):
        response = self.client.get(
            reverse("supervisor_student_summary_pdf", args=[self.student.pk]), REMOTE_ADDR="192.0.2.10"
        )
        self.assert_attachment(response, "summary.pdf", "application/pdf")
        pdf = b"".join(response.streaming_content)
        self.assertTrue(pdf.startswith(b"%PDF-"))
        text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(pdf)).pages)
        for value in (
            self.student.student_number, self.student.host_company,
            "Approved: 9.00 h", "Risk:", "Approved logs", self.approved_log.task_summary,
            "Weekly reports", "Passed", "Generated at",
        ):
            self.assertIn(value, text)
        self.assertNotIn(self.pending_log.task_summary, text)
        self.assert_export_event(
            AuditLog.Action.EXPORT_PDF, "student", self.student.pk, "summary.pdf", self.supervisor.user
        )

    def test_student_summary_is_own_and_audited(self):
        self.client.force_login(self.student.user)
        response = self.client.get(
            reverse("student_summary_pdf"), {"student": self.foreign.pk}, REMOTE_ADDR="192.0.2.10"
        )
        self.assert_attachment(response, "summary.pdf", "application/pdf")
        pdf = b"".join(response.streaming_content)
        text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(pdf)).pages)
        self.assertIn(self.student.student_number, text)
        self.assertNotIn(self.foreign.student_number, text)
        self.assert_export_event(
            AuditLog.Action.EXPORT_PDF, "student", self.student.pk, "summary.pdf", self.student.user
        )

    def test_pdf_paginates_long_log_tables_and_truncates_summaries(self):
        self.student.start_date = self.now.date() - timedelta(days=48)
        self.student.save(update_fields=["start_date"])
        DailyLog.objects.bulk_create([
            DailyLog(
                student=self.student, log_date=self.now.date() - timedelta(days=offset),
                clock_in=self.now - timedelta(days=offset, hours=9),
                clock_out=self.now - timedelta(days=offset), status=DailyLog.Status.APPROVED,
                task_summary="Long notes " * 70 + "End of unabridged notes",
            )
            for offset in range(4, 49)
        ])
        response = self.client.get(reverse("supervisor_student_summary_pdf", args=[self.student.pk]))
        self.assertEqual(response.status_code, 200)
        pdf = PdfReader(BytesIO(b"".join(response.streaming_content)))
        self.assertGreater(len(pdf.pages), 1)
        text = "\n".join(page.extract_text() for page in pdf.pages)
        self.assertNotIn("End of unabridged notes", text)
        self.assertIn("Page 2", text)

    def test_foreign_students_return_404_and_wrong_roles_return_403(self):
        for route in ("supervisor_student_logs_csv", "supervisor_student_summary_pdf"):
            with self.subTest(route=route):
                self.assertEqual(self.client.get(reverse(route, args=[self.foreign.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("student_summary_pdf")).status_code, 403)
        self.client.force_login(self.student.user)
        self.assertEqual(self.client.get(reverse("supervisor_students_csv")).status_code, 403)
        self.assertFalse(AuditLog.objects.filter(action__in=["EXPORT_CSV", "EXPORT_PDF"]).exists())
