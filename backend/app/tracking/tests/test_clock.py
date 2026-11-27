from datetime import date, datetime, time, timedelta
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from app.core.tests.factories import (
    create_active_student,
    create_daily_log,
    create_student,
    create_supervisor,
)
from app.tracking.models import DailyLog

DAY = date(2026, 3, 10)
YESTERDAY = DAY - timedelta(days=1)


def at(day, hour, minute=0):
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


class StudentClockTestBase(TestCase):
    def setUp(self):
        self.supervisor = create_supervisor(username="sup1")
        self.student = create_active_student(
            supervisor=self.supervisor,
            username="stud1",
            start_date=date(2026, 3, 1),
            end_date=date(2026, 3, 31),
        )
        self.now = at(DAY, 8)
        self.patcher = patch(
            "app.tracking.services.clock.server_now",
            side_effect=lambda: self.now,
        )
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.client.force_login(self.student.user)

    def _post_json(self, url, payload=None):
        return self.client.post(
            url, payload or {}, content_type="application/json"
        )

    def _patch_json(self, url, payload):
        return self.client.patch(
            url, payload, content_type="application/json"
        )


class ClockInApiTests(StudentClockTestBase):
    def test_clock_in_creates_open_log(self):
        response = self.client.post(reverse("api_student_clock_in"))

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["data"]["log"]["status"], "OPEN")
        self.assertEqual(body["data"]["log"]["log_date"], DAY.isoformat())
        log = DailyLog.objects.get(student=self.student, log_date=DAY)
        self.assertEqual(log.clock_in, self.now)
        self.assertIsNone(log.clock_out)

    def test_clock_in_ignores_client_timestamps(self):
        response = self._post_json(
            reverse("api_student_clock_in"),
            {
                "clock_in": "2000-01-01T00:00:00Z",
                "log_date": "2000-01-01",
            },
        )

        self.assertEqual(response.status_code, 201)
        log = DailyLog.objects.get(student=self.student)
        self.assertEqual(log.clock_in, self.now)
        self.assertEqual(log.log_date, DAY)

    def test_clock_in_twice_returns_conflict(self):
        first = self.client.post(reverse("api_student_clock_in"))
        second = self.client.post(reverse("api_student_clock_in"))

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 409)
        self.assertEqual(
            second.json()["error"]["code"], "already_logged_today"
        )

    def test_clock_in_outside_ojt_period_returns_403(self):
        outside = create_active_student(
            supervisor=self.supervisor,
            username="outside",
            start_date=date(2026, 4, 1),
            end_date=date(2026, 4, 30),
        )
        self.client.force_login(outside.user)

        response = self.client.post(reverse("api_student_clock_in"))

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            response.json()["error"]["code"], "outside_ojt_period"
        )


class ClockOutApiTests(StudentClockTestBase):
    def test_clock_out_without_clock_in_returns_conflict(self):
        response = self._post_json(
            reverse("api_student_clock_out"),
            {"task_summary": "A valid summary."},
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "not_clocked_in")

    def test_clock_out_requires_summary(self):
        self.client.post(reverse("api_student_clock_in"))

        response = self._post_json(reverse("api_student_clock_out"), {})

        self.assertEqual(response.status_code, 422)
        self.assertIn("task_summary", response.json()["error"]["fields"])
        log = DailyLog.objects.get(student=self.student, log_date=DAY)
        self.assertEqual(log.status, DailyLog.Status.OPEN)

    def test_clock_out_rejects_short_summary(self):
        self.client.post(reverse("api_student_clock_in"))

        response = self._post_json(
            reverse("api_student_clock_out"), {"task_summary": "short"}
        )

        self.assertEqual(response.status_code, 422)
        log = DailyLog.objects.get(student=self.student, log_date=DAY)
        self.assertEqual(log.status, DailyLog.Status.OPEN)
        self.assertEqual(log.task_summary, "")

    def test_clock_out_submits_trimmed_summary_and_server_time(self):
        self.client.post(reverse("api_student_clock_in"))
        self.now = at(DAY, 12, 30)

        response = self._post_json(
            reverse("api_student_clock_out"),
            {
                "task_summary": "  Built the report module.  ",
                "clock_out": "2000-01-01T00:00:00Z",
            },
        )

        self.assertEqual(response.status_code, 200)
        log_payload = response.json()["data"]["log"]
        self.assertEqual(log_payload["status"], "PENDING")
        self.assertEqual(
            log_payload["task_summary"], "Built the report module."
        )
        self.assertEqual(log_payload["duration_minutes"], 270)
        log = DailyLog.objects.get(student=self.student, log_date=DAY)
        self.assertEqual(log.clock_out, self.now)
        self.assertFalse(log.auto_closed)

    def test_clock_out_after_cutoff_returns_conflict_and_auto_closes(self):
        self.client.post(reverse("api_student_clock_in"))
        self.now = at(DAY, 21)

        response = self._post_json(
            reverse("api_student_clock_out"),
            {"task_summary": "Late submission text."},
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["error"]["code"], "not_clocked_in")
        log = DailyLog.objects.get(student=self.student, log_date=DAY)
        self.assertEqual(log.status, DailyLog.Status.PENDING)
        self.assertTrue(log.auto_closed)
        self.assertEqual(log.clock_out, at(DAY, 20))

    def test_clock_out_twice_returns_conflict(self):
        self.client.post(reverse("api_student_clock_in"))
        first = self._post_json(
            reverse("api_student_clock_out"),
            {"task_summary": "First submission."},
        )
        second = self._post_json(
            reverse("api_student_clock_out"),
            {"task_summary": "Second submission."},
        )

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 409)


class ClockStatusApiTests(StudentClockTestBase):
    def test_status_idle_without_log(self):
        response = self.client.get(reverse("api_student_clock_status"))

        self.assertEqual(response.status_code, 200)
        data = response.json()["data"]
        self.assertEqual(data["state"], "IDLE")
        self.assertIsNone(data["log"])

    def test_status_clocked_in(self):
        self.client.post(reverse("api_student_clock_in"))
        clocked_in = self.now
        self.now = at(DAY, 9)

        response = self.client.get(reverse("api_student_clock_status"))

        data = response.json()["data"]
        self.assertEqual(data["state"], "CLOCKED_IN")
        self.assertEqual(data["log"]["clock_in"], clocked_in.isoformat())
        self.assertFalse(data["log"]["can_edit"])

    def test_status_pending_review(self):
        create_daily_log(
            student=self.student,
            log_date=DAY,
            status=DailyLog.Status.PENDING,
            clock_in=at(DAY, 8),
            clock_out=at(DAY, 17),
            task_summary="A submitted summary.",
        )

        response = self.client.get(reverse("api_student_clock_status"))

        data = response.json()["data"]
        self.assertEqual(data["state"], "PENDING_REVIEW")
        self.assertFalse(data["log"]["auto_closed"])
        self.assertFalse(data["log"]["can_edit"])

    def test_status_lazily_auto_closes_after_cutoff(self):
        self.client.post(reverse("api_student_clock_in"))
        self.now = at(DAY, 21)

        response = self.client.get(reverse("api_student_clock_status"))

        data = response.json()["data"]
        self.assertEqual(data["state"], "PENDING_REVIEW")
        self.assertTrue(data["log"]["auto_closed"])
        self.assertTrue(data["log"]["can_edit"])
        self.assertEqual(data["log"]["clock_out"], at(DAY, 20).isoformat())

    def test_status_approved_is_idle_with_log(self):
        create_daily_log(
            student=self.student,
            log_date=DAY,
            status=DailyLog.Status.APPROVED,
            clock_in=at(DAY, 8),
            clock_out=at(DAY, 17),
            task_summary="Approved summary.",
        )

        response = self.client.get(reverse("api_student_clock_status"))

        data = response.json()["data"]
        self.assertEqual(data["state"], "IDLE")
        self.assertEqual(data["log"]["status"], "APPROVED")
        self.assertFalse(data["log"]["can_edit"])

    def test_status_rejected_is_idle_and_editable(self):
        create_daily_log(
            student=self.student,
            log_date=DAY,
            status=DailyLog.Status.REJECTED,
            clock_in=at(DAY, 8),
            clock_out=at(DAY, 17),
            task_summary="Rejected summary.",
        )

        response = self.client.get(reverse("api_student_clock_status"))

        data = response.json()["data"]
        self.assertEqual(data["state"], "IDLE")
        self.assertEqual(data["log"]["status"], "REJECTED")
        self.assertTrue(data["log"]["can_edit"])

    def test_status_ignores_previous_day_log(self):
        create_daily_log(
            student=self.student,
            log_date=YESTERDAY,
            status=DailyLog.Status.APPROVED,
            clock_in=at(YESTERDAY, 8),
            clock_out=at(YESTERDAY, 17),
            task_summary="Previous day summary.",
        )

        response = self.client.get(reverse("api_student_clock_status"))

        self.assertIsNone(response.json()["data"]["log"])


class LogsApiTests(StudentClockTestBase):
    def test_logs_returns_paginated_payload(self):
        create_daily_log(
            student=self.student,
            log_date=YESTERDAY,
            status=DailyLog.Status.PENDING,
            clock_in=at(YESTERDAY, 8),
            clock_out=at(YESTERDAY, 12),
            task_summary="Yesterday work.",
        )
        create_daily_log(
            student=self.student,
            log_date=DAY,
            status=DailyLog.Status.PENDING,
            clock_in=at(DAY, 8),
            clock_out=at(DAY, 12),
            task_summary="Today work.",
        )

        response = self.client.get(reverse("api_student_logs"))

        self.assertEqual(response.status_code, 200)
        body = response.json()
        logs = body["data"]["logs"]
        self.assertEqual(len(logs), 2)
        self.assertEqual(logs[0]["log_date"], DAY.isoformat())
        self.assertEqual(logs[1]["log_date"], YESTERDAY.isoformat())
        self.assertEqual(logs[0]["duration_minutes"], 240)
        self.assertEqual(body["meta"]["total"], 2)
        self.assertEqual(body["meta"]["page"], 1)
        self.assertEqual(body["meta"]["page_size"], 10)
        self.assertEqual(body["meta"]["total_pages"], 1)

    def test_logs_filters_by_status(self):
        create_daily_log(
            student=self.student,
            log_date=YESTERDAY,
            status=DailyLog.Status.APPROVED,
            clock_in=at(YESTERDAY, 8),
            clock_out=at(YESTERDAY, 17),
            task_summary="Approved work.",
        )
        create_daily_log(
            student=self.student,
            log_date=DAY,
            status=DailyLog.Status.PENDING,
            clock_in=at(DAY, 8),
            clock_out=at(DAY, 17),
            task_summary="Pending work.",
        )

        response = self.client.get(
            reverse("api_student_logs"), {"status": "APPROVED"}
        )

        logs = response.json()["data"]["logs"]
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["status"], "APPROVED")

    def test_logs_rejects_unknown_status(self):
        response = self.client.get(
            reverse("api_student_logs"), {"status": "BOGUS"}
        )

        self.assertEqual(response.status_code, 422)
        self.assertIn("status", response.json()["error"]["fields"])

    def test_logs_only_returns_own_logs(self):
        other = create_student(username="other")
        own = create_daily_log(
            student=self.student,
            log_date=DAY,
            status=DailyLog.Status.PENDING,
            clock_in=at(DAY, 8),
            clock_out=at(DAY, 17),
            task_summary="Own work.",
        )
        create_daily_log(
            student=other,
            log_date=DAY,
            status=DailyLog.Status.PENDING,
            clock_in=at(DAY, 8),
            clock_out=at(DAY, 17),
            task_summary="Other work.",
        )

        response = self.client.get(reverse("api_student_logs"))

        logs = response.json()["data"]["logs"]
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["id"], own.pk)

    def test_logs_marks_auto_closed_pending_editable(self):
        log = create_daily_log(
            student=self.student,
            log_date=DAY,
            status=DailyLog.Status.PENDING,
            clock_in=at(DAY, 8),
            clock_out=at(DAY, 20),
            task_summary="Auto-closed work.",
        )
        log.auto_closed = True
        log.save(update_fields=["auto_closed"])

        response = self.client.get(reverse("api_student_logs"))

        payload = response.json()["data"]["logs"][0]
        self.assertTrue(payload["auto_closed"])
        self.assertTrue(payload["can_edit"])

    def test_logs_paginates(self):
        for offset in range(1, 13):
            log_date = DAY - timedelta(days=offset)
            create_daily_log(
                student=self.student,
                log_date=log_date,
                status=DailyLog.Status.PENDING,
                clock_in=at(log_date, 8),
                clock_out=at(log_date, 17),
                task_summary=f"Work for day {offset}.",
            )

        response = self.client.get(
            reverse("api_student_logs"), {"page": 2}
        )

        body = response.json()
        self.assertEqual(len(body["data"]["logs"]), 2)
        self.assertEqual(body["meta"]["page"], 2)
        self.assertEqual(body["meta"]["total"], 12)
        self.assertEqual(body["meta"]["total_pages"], 2)

    def test_logs_rejects_invalid_pagination(self):
        response = self.client.get(
            reverse("api_student_logs"), {"page": "abc"}
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json()["error"]["code"], "invalid_pagination"
        )


class EditLogApiTests(StudentClockTestBase):
    def _make_rejected(self):
        log = create_daily_log(
            student=self.student,
            log_date=DAY,
            status=DailyLog.Status.REJECTED,
            clock_in=at(DAY, 8),
            clock_out=at(DAY, 17),
            task_summary="Original summary.",
        )
        log.remarks = "Please add detail."
        log.reviewed_by = self.supervisor
        log.reviewed_at = at(DAY, 17, 30)
        log.save(
            update_fields=["remarks", "reviewed_by", "reviewed_at"]
        )
        return log

    def test_edit_rejected_resubmits_and_preserves_review_metadata(self):
        log = self._make_rejected()

        response = self._patch_json(
            reverse("api_student_log_edit", args=[log.pk]),
            {"task_summary": "  Updated summary with more detail.  "},
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()["data"]["log"]
        self.assertEqual(payload["status"], "PENDING")
        self.assertEqual(
            payload["task_summary"], "Updated summary with more detail."
        )
        self.assertFalse(payload["can_edit"])
        log.refresh_from_db()
        self.assertEqual(log.remarks, "Please add detail.")
        self.assertEqual(log.reviewed_by_id, self.supervisor.pk)
        self.assertEqual(log.reviewed_at, at(DAY, 17, 30))
        self.assertFalse(log.auto_closed)

    def test_edit_auto_closed_pending_log(self):
        log = create_daily_log(
            student=self.student,
            log_date=DAY,
            status=DailyLog.Status.PENDING,
            clock_in=at(DAY, 8),
            clock_out=at(DAY, 20),
            task_summary="Auto-closed summary.",
        )
        log.auto_closed = True
        log.save(update_fields=["auto_closed"])

        response = self._patch_json(
            reverse("api_student_log_edit", args=[log.pk]),
            {"task_summary": "Auto-closed summary updated."},
        )

        self.assertEqual(response.status_code, 200)
        payload = response.json()["data"]["log"]
        self.assertEqual(payload["status"], "PENDING")
        self.assertTrue(payload["auto_closed"])
        self.assertTrue(payload["can_edit"])

    def test_edit_manual_pending_conflict(self):
        log = create_daily_log(
            student=self.student,
            log_date=DAY,
            status=DailyLog.Status.PENDING,
            clock_in=at(DAY, 8),
            clock_out=at(DAY, 17),
            task_summary="Original summary.",
        )

        response = self._patch_json(
            reverse("api_student_log_edit", args=[log.pk]),
            {"task_summary": "Attempted updated summary."},
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.json()["error"]["code"], "invalid_transition"
        )
        log.refresh_from_db()
        self.assertEqual(log.task_summary, "Original summary.")

    def test_edit_approved_conflict(self):
        log = create_daily_log(
            student=self.student,
            log_date=DAY,
            status=DailyLog.Status.APPROVED,
            clock_in=at(DAY, 8),
            clock_out=at(DAY, 17),
            task_summary="Original summary.",
        )

        response = self._patch_json(
            reverse("api_student_log_edit", args=[log.pk]),
            {"task_summary": "Attempted updated summary."},
        )

        self.assertEqual(response.status_code, 409)

    def test_edit_short_summary_returns_validation_error(self):
        log = self._make_rejected()

        response = self._patch_json(
            reverse("api_student_log_edit", args=[log.pk]),
            {"task_summary": "short"},
        )

        self.assertEqual(response.status_code, 422)
        self.assertIn("task_summary", response.json()["error"]["fields"])
        log.refresh_from_db()
        self.assertEqual(log.status, DailyLog.Status.REJECTED)
        self.assertEqual(log.task_summary, "Original summary.")

    def test_edit_cross_student_returns_404(self):
        other = create_active_student(
            supervisor=self.supervisor,
            username="other",
            start_date=date(2026, 3, 1),
            end_date=date(2026, 3, 31),
        )
        log = create_daily_log(
            student=other,
            log_date=DAY,
            status=DailyLog.Status.REJECTED,
            clock_in=at(DAY, 8),
            clock_out=at(DAY, 17),
            task_summary="Other summary.",
        )

        response = self._patch_json(
            reverse("api_student_log_edit", args=[log.pk]),
            {"task_summary": "Attempted update summary."},
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "not_found")

    def test_edit_missing_log_returns_404(self):
        response = self._patch_json(
            reverse("api_student_log_edit", args=[999999]),
            {"task_summary": "Attempted update summary."},
        )

        self.assertEqual(response.status_code, 404)

    def test_edit_malformed_json_returns_400(self):
        log = self._make_rejected()

        response = self.client.patch(
            reverse("api_student_log_edit", args=[log.pk]),
            "{bad",
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "malformed_json")

    def test_edit_requires_active_enrollment(self):
        pending = create_student(username="pending")
        log = create_daily_log(
            student=pending,
            log_date=DAY,
            status=DailyLog.Status.REJECTED,
            clock_in=at(DAY, 8),
            clock_out=at(DAY, 17),
            task_summary="Pending summary.",
        )
        self.client.force_login(pending.user)

        response = self._patch_json(
            reverse("api_student_log_edit", args=[log.pk]),
            {"task_summary": "Attempted update summary."},
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "not_enrolled")


class StudentTrackingPagesTests(StudentClockTestBase):
    def test_dashboard_renders_clock_widget(self):
        response = self.client.get(reverse("student_dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "clockWidget")
        self.assertContains(response, "Time tracker")
        self.assertContains(response, "20:00")

    def test_logs_page_renders(self):
        response = self.client.get(reverse("student_logs"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "logsCard")
        self.assertContains(response, "My logs")

    def test_pending_student_logs_redirects(self):
        pending = create_student(username="pending")
        self.client.force_login(pending.user)

        response = self.client.get(reverse("student_logs"))

        self.assertRedirects(response, reverse("student_pending"))
