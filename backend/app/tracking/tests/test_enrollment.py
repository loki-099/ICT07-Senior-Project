from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse

from app.accounts.models import StudentProfile
from app.audit.models import AuditLog
from app.core.tests.factories import (
    create_active_student,
    create_daily_log,
    create_student,
    create_supervisor,
)


class EnrollStudentTests(TestCase):
    def setUp(self):
        self.supervisor = create_supervisor(username="sup1")
        self.student = create_student(supervisor=self.supervisor, username="stud1")

    def _post(self, student, start, end):
        return self.client.post(
            reverse("api_supervisor_enroll", args=[student.pk]),
            {"start_date": start.isoformat(), "end_date": end.isoformat()},
            content_type="application/json",
        )

    def test_enroll_own_pending_student(self):
        start = date(2026, 1, 5)
        end = start + timedelta(days=27)
        self.client.force_login(self.supervisor.user)

        response = self._post(self.student, start, end)

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["data"]["student"]["enrollment_status"], "ACTIVE")
        self.student.refresh_from_db()
        self.assertEqual(
            self.student.enrollment_status, StudentProfile.EnrollmentStatus.ACTIVE
        )
        self.assertEqual(self.student.start_date, start)
        self.assertEqual(self.student.end_date, end)
        event = AuditLog.objects.get(action=AuditLog.Action.ENROLLMENT_APPROVED, target_id=self.student.pk)
        self.assertEqual(event.details, {"start": start.isoformat(), "end": end.isoformat()})

    def test_enroll_requires_dates(self):
        self.client.force_login(self.supervisor.user)
        response = self.client.post(
            reverse("api_supervisor_enroll", args=[self.student.pk]),
            {},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 422)
        fields = response.json()["error"]["fields"]
        self.assertIn("start_date", fields)
        self.assertIn("end_date", fields)
        self.student.refresh_from_db()
        self.assertEqual(
            self.student.enrollment_status, StudentProfile.EnrollmentStatus.PENDING
        )

    def test_end_must_be_after_start(self):
        start = date(2026, 1, 5)
        self.client.force_login(self.supervisor.user)
        response = self._post(self.student, start, start)
        self.assertEqual(response.status_code, 422)
        self.assertIn("end_date", response.json()["error"]["fields"])

    def test_period_must_be_at_least_seven_days(self):
        start = date(2026, 1, 5)
        self.client.force_login(self.supervisor.user)
        response = self._post(self.student, start, start + timedelta(days=5))
        self.assertEqual(response.status_code, 422)
        self.assertIn("end_date", response.json()["error"]["fields"])

    def test_cross_supervisor_enroll_returns_404(self):
        other = create_supervisor(username="sup2")
        self.client.force_login(other.user)
        response = self._post(
            self.student, date(2026, 1, 5), date(2026, 1, 31)
        )
        self.assertEqual(response.status_code, 404)

    def test_enrolling_active_student_returns_409(self):
        active = create_active_student(
            supervisor=self.supervisor, username="active1"
        )
        self.client.force_login(self.supervisor.user)
        response = self._post(active, date(2026, 2, 2), date(2026, 3, 2))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "already_active")

    def test_invalid_date_format_returns_422(self):
        self.client.force_login(self.supervisor.user)
        response = self.client.post(
            reverse("api_supervisor_enroll", args=[self.student.pk]),
            {"start_date": "not-a-date", "end_date": "2026-02-01"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 422)
        self.assertIn("start_date", response.json()["error"]["fields"])


class UpdateDatesTests(TestCase):
    def setUp(self):
        self.supervisor = create_supervisor(username="sup1")
        self.start = date(2026, 1, 5)
        self.end = self.start + timedelta(days=27)
        self.student = create_active_student(
            supervisor=self.supervisor,
            username="active1",
            start_date=self.start,
            end_date=self.end,
        )

    def _patch(self, start, end):
        return self.client.patch(
            reverse("api_supervisor_dates", args=[self.student.pk]),
            {"start_date": start.isoformat(), "end_date": end.isoformat()},
            content_type="application/json",
        )

    def test_update_dates_keeping_existing_logs(self):
        create_daily_log(
            student=self.student,
            log_date=self.start + timedelta(days=3),
            status="APPROVED",
        )
        self.client.force_login(self.supervisor.user)
        new_end = self.end + timedelta(days=7)

        response = self._patch(self.start, new_end)

        self.assertEqual(response.status_code, 200)
        self.student.refresh_from_db()
        self.assertEqual(self.student.end_date, new_end)

    def test_update_dates_excluding_a_log_returns_409(self):
        create_daily_log(
            student=self.student,
            log_date=self.start + timedelta(days=10),
            status="APPROVED",
        )
        self.client.force_login(self.supervisor.user)

        response = self._patch(self.start, self.start + timedelta(days=6))

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "dates_conflict")
        self.student.refresh_from_db()
        self.assertEqual(self.student.end_date, self.end)

    def test_update_dates_on_pending_student_returns_409(self):
        pending = create_student(supervisor=self.supervisor, username="stud2")
        self.client.force_login(self.supervisor.user)
        response = self.client.patch(
            reverse("api_supervisor_dates", args=[pending.pk]),
            {
                "start_date": self.start.isoformat(),
                "end_date": self.end.isoformat(),
            },
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "not_active")

    def test_cross_supervisor_dates_returns_404(self):
        other = create_supervisor(username="sup2")
        self.client.force_login(other.user)
        response = self._patch(self.start, self.end)
        self.assertEqual(response.status_code, 404)


class PendingStudentAccessTests(TestCase):
    def setUp(self):
        self.supervisor = create_supervisor(username="sup1")
        self.student = create_student(supervisor=self.supervisor, username="stud1")

    def test_pending_student_redirected_from_dashboard(self):
        self.client.force_login(self.student.user)
        response = self.client.get(reverse("student_dashboard"))
        self.assertRedirects(response, reverse("student_pending"))

    def test_pending_student_clock_in_returns_403(self):
        self.client.force_login(self.student.user)
        response = self.client.post(reverse("api_student_clock_in"))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "not_enrolled")

    def test_pending_student_report_upload_returns_403(self):
        self.client.force_login(self.student.user)
        response = self.client.post(reverse("api_student_reports"))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "not_enrolled")

    def test_anonymous_api_returns_401_json(self):
        response = self.client.post(reverse("api_student_clock_in"))
        self.assertEqual(response.status_code, 401)
        body = response.json()
        self.assertEqual(body["error"]["code"], "unauthenticated")
        self.assertIn("login_url", body)

    def test_supervisor_cannot_use_student_api(self):
        self.client.force_login(self.supervisor.user)
        response = self.client.post(reverse("api_student_clock_in"))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "forbidden")


class ActiveStudentReportAccessTests(TestCase):
    def setUp(self):
        self.supervisor = create_supervisor(username="sup1")
        self.student = create_active_student(
            supervisor=self.supervisor, username="active1"
        )

    def test_active_student_report_upload_requires_file(self):
        self.client.force_login(self.student.user)
        response = self.client.post(reverse("api_student_reports"))
        self.assertEqual(response.status_code, 422)
        self.assertIn("file", response.json()["error"]["fields"])


class SupervisorPagesTests(TestCase):
    def setUp(self):
        self.supervisor = create_supervisor(username="sup1")
        self.own = create_student(supervisor=self.supervisor, username="stud1")
        self.other = create_student(username="stud2")

    def test_dashboard_counts_pending_enrollments(self):
        self.client.force_login(self.supervisor.user)
        response = self.client.get(reverse("supervisor_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["pending_enrollments"], 1)

    def test_students_page_is_scoped_to_supervisor(self):
        self.client.force_login(self.supervisor.user)
        response = self.client.get(reverse("supervisor_students"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.own.student_number)
        self.assertNotContains(response, self.other.student_number)
