from datetime import date, datetime, time, timedelta
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from app.audit.models import AuditLog
from app.core.tests.factories import (
    create_active_student,
    create_daily_log,
    create_supervisor,
)
from app.tracking.models import DailyLog

DAY = date(2026, 3, 10)


def at(day, hour, minute=0):
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


class ReviewApiTestBase(TestCase):
    def setUp(self):
        self.supervisor = create_supervisor(username="sup1")
        self.student = create_active_student(
            supervisor=self.supervisor,
            username="stud1",
            start_date=date(2026, 3, 1),
            end_date=date(2026, 3, 31),
        )
        self.client.force_login(self.supervisor.user)

    def _post(self, url, payload=None):
        return self.client.post(
            url, payload or {}, content_type="application/json"
        )

    def _make_log(
        self,
        *,
        student=None,
        log_date=DAY,
        status=DailyLog.Status.PENDING,
        task_summary="Completed assigned tasks.",
        auto_closed=False,
        clock_in=None,
        clock_out=None,
    ):
        student = student or self.student
        clock_in = clock_in or at(log_date, 8)
        if clock_out is None and status != DailyLog.Status.OPEN:
            clock_out = at(log_date, 17)
        log = create_daily_log(
            student=student,
            log_date=log_date,
            status=status,
            clock_in=clock_in,
            clock_out=clock_out,
            task_summary=task_summary,
        )
        if auto_closed:
            DailyLog.objects.filter(pk=log.pk).update(auto_closed=True)
            log.refresh_from_db()
        return log


class ApproveLogTests(ReviewApiTestBase):
    def test_approve_own_pending_log(self):
        log = self._make_log()

        response = self._post(
            reverse("api_supervisor_log_approve", args=[log.pk]),
            {"remarks": "Looks good."},
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["data"]["log"]["status"], "APPROVED")
        self.assertEqual(body["data"]["log"]["remarks"], "Looks good.")
        log.refresh_from_db()
        self.assertEqual(log.status, DailyLog.Status.APPROVED)
        self.assertEqual(log.reviewed_by, self.supervisor)
        self.assertIsNotNone(log.reviewed_at)
        self.assertEqual(log.remarks, "Looks good.")

    def test_approve_requires_a_task_summary(self):
        log = self._make_log(task_summary="   ")

        response = self._post(
            reverse("api_supervisor_log_approve", args=[log.pk]), {}
        )

        self.assertEqual(response.status_code, 422)
        self.assertIn("task_summary", response.json()["error"]["fields"])
        log.refresh_from_db()
        self.assertEqual(log.status, DailyLog.Status.PENDING)

    def test_auto_closed_requires_confirmed_clock_out(self):
        log = self._make_log(auto_closed=True, clock_out=at(DAY, 20))

        response = self._post(
            reverse("api_supervisor_log_approve", args=[log.pk]), {}
        )

        self.assertEqual(response.status_code, 422)
        self.assertIn("clock_out", response.json()["error"]["fields"])
        log.refresh_from_db()
        self.assertEqual(log.status, DailyLog.Status.PENDING)
        self.assertEqual(log.clock_out, at(DAY, 20))

    def test_auto_closed_accepts_confirmed_clock_out(self):
        log = self._make_log(auto_closed=True, clock_out=at(DAY, 20))
        confirmed = at(DAY, 19, 30)

        response = self._post(
            reverse("api_supervisor_log_approve", args=[log.pk]),
            {"clock_out": confirmed.isoformat()},
        )

        self.assertEqual(response.status_code, 200)
        log.refresh_from_db()
        self.assertEqual(log.status, DailyLog.Status.APPROVED)
        self.assertEqual(log.clock_out, confirmed)
        event = AuditLog.objects.get(action=AuditLog.Action.LOG_TIME_CONFIRMED, target_id=log.pk)
        self.assertEqual(event.details, {
            "old_clock_out": at(DAY, 20).isoformat(),
            "new_clock_out": confirmed.isoformat(),
        })

    def test_confirmed_clock_out_must_match_log_date(self):
        log = self._make_log(auto_closed=True, clock_out=at(DAY, 20))

        response = self._post(
            reverse("api_supervisor_log_approve", args=[log.pk]),
            {"clock_out": at(DAY - timedelta(days=1), 19).isoformat()},
        )

        self.assertEqual(response.status_code, 422)
        self.assertIn("clock_out", response.json()["error"]["fields"])

    def test_confirmed_clock_out_cannot_precede_clock_in(self):
        log = self._make_log(auto_closed=True, clock_out=at(DAY, 20))

        response = self._post(
            reverse("api_supervisor_log_approve", args=[log.pk]),
            {"clock_out": at(DAY, 7).isoformat()},
        )

        self.assertEqual(response.status_code, 422)
        self.assertIn("clock_out", response.json()["error"]["fields"])

    def test_approving_non_pending_log_returns_409(self):
        log = self._make_log(status=DailyLog.Status.APPROVED)

        response = self._post(
            reverse("api_supervisor_log_approve", args=[log.pk]), {}
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.json()["error"]["code"], "invalid_transition"
        )

    def test_cross_supervisor_approve_returns_404(self):
        other = create_supervisor(username="sup2")
        other_student = create_active_student(
            supervisor=other,
            username="stud2",
            start_date=date(2026, 3, 1),
            end_date=date(2026, 3, 31),
        )
        log = self._make_log(student=other_student)

        response = self._post(
            reverse("api_supervisor_log_approve", args=[log.pk]), {}
        )

        self.assertEqual(response.status_code, 404)


class RejectLogTests(ReviewApiTestBase):
    def test_reject_requires_remarks_of_at_least_five_characters(self):
        log = self._make_log()

        response = self._post(
            reverse("api_supervisor_log_reject", args=[log.pk]),
            {"remarks": "no"},
        )

        self.assertEqual(response.status_code, 422)
        self.assertIn("remarks", response.json()["error"]["fields"])
        log.refresh_from_db()
        self.assertEqual(log.status, DailyLog.Status.PENDING)

    def test_reject_own_pending_log(self):
        log = self._make_log()

        response = self._post(
            reverse("api_supervisor_log_reject", args=[log.pk]),
            {"remarks": "Please add more detail."},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["data"]["log"]["status"], "REJECTED"
        )
        log.refresh_from_db()
        self.assertEqual(log.status, DailyLog.Status.REJECTED)
        self.assertEqual(log.remarks, "Please add more detail.")
        self.assertEqual(log.reviewed_by, self.supervisor)
        self.assertIsNotNone(log.reviewed_at)

    def test_rejecting_non_pending_log_returns_409(self):
        log = self._make_log(status=DailyLog.Status.APPROVED)

        response = self._post(
            reverse("api_supervisor_log_reject", args=[log.pk]),
            {"remarks": "Too late now."},
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.json()["error"]["code"], "invalid_transition"
        )

    def test_cross_supervisor_reject_returns_404(self):
        other = create_supervisor(username="sup2")
        other_student = create_active_student(
            supervisor=other,
            username="stud2",
            start_date=date(2026, 3, 1),
            end_date=date(2026, 3, 31),
        )
        log = self._make_log(student=other_student)

        response = self._post(
            reverse("api_supervisor_log_reject", args=[log.pk]),
            {"remarks": "Not my student."},
        )

        self.assertEqual(response.status_code, 404)


class ReviewQueueTests(ReviewApiTestBase):
    def test_default_queue_is_pending_and_oldest_first(self):
        old = self._make_log(log_date=DAY - timedelta(days=1))
        new = self._make_log(log_date=DAY)
        self._make_log(
            log_date=DAY + timedelta(days=1),
            status=DailyLog.Status.APPROVED,
        )
        other = create_supervisor(username="sup2")
        other_student = create_active_student(
            supervisor=other,
            username="stud2",
            start_date=date(2026, 3, 1),
            end_date=date(2026, 3, 31),
        )
        self._make_log(student=other_student, log_date=DAY)

        response = self.client.get(reverse("api_supervisor_logs"))

        self.assertEqual(response.status_code, 200)
        logs = response.json()["data"]["logs"]
        self.assertEqual([log["id"] for log in logs], [old.pk, new.pk])
        self.assertEqual(response.json()["meta"]["total"], 2)

    def test_status_filter_all_includes_own_approved_logs(self):
        pending = self._make_log(log_date=DAY)
        approved = self._make_log(
            log_date=DAY - timedelta(days=1),
            status=DailyLog.Status.APPROVED,
        )

        response = self.client.get(
            reverse("api_supervisor_logs"), {"status": "ALL"}
        )

        ids = [log["id"] for log in response.json()["data"]["logs"]]
        self.assertEqual(ids, [approved.pk, pending.pk])

    def test_student_filter_limits_results(self):
        other_student = create_active_student(
            supervisor=self.supervisor,
            username="stud2",
            start_date=date(2026, 3, 1),
            end_date=date(2026, 3, 31),
        )
        own = self._make_log(log_date=DAY)
        self._make_log(student=other_student, log_date=DAY)

        response = self.client.get(
            reverse("api_supervisor_logs"),
            {"student": self.student.pk},
        )

        ids = [log["id"] for log in response.json()["data"]["logs"]]
        self.assertEqual(ids, [own.pk])

    def test_cross_supervisor_student_filter_returns_404(self):
        other = create_supervisor(username="sup2")
        other_student = create_active_student(
            supervisor=other,
            username="stud2",
            start_date=date(2026, 3, 1),
            end_date=date(2026, 3, 31),
        )

        response = self.client.get(
            reverse("api_supervisor_logs"),
            {"student": other_student.pk},
        )

        self.assertEqual(response.status_code, 404)

    def test_date_range_filters(self):
        first = self._make_log(log_date=DAY - timedelta(days=2))
        second = self._make_log(log_date=DAY)
        self._make_log(log_date=DAY + timedelta(days=2))

        response = self.client.get(
            reverse("api_supervisor_logs"),
            {
                "from": (DAY - timedelta(days=2)).isoformat(),
                "to": DAY.isoformat(),
            },
        )

        ids = [log["id"] for log in response.json()["data"]["logs"]]
        self.assertEqual(ids, [first.pk, second.pk])

    def test_invalid_filters_return_422(self):
        bad_status = self.client.get(
            reverse("api_supervisor_logs"), {"status": "BOGUS"}
        )
        bad_date = self.client.get(
            reverse("api_supervisor_logs"), {"from": "not-a-date"}
        )
        bad_range = self.client.get(
            reverse("api_supervisor_logs"),
            {"from": DAY.isoformat(), "to": (DAY - timedelta(days=1)).isoformat()},
        )

        self.assertEqual(bad_status.status_code, 422)
        self.assertEqual(bad_date.status_code, 422)
        self.assertEqual(bad_range.status_code, 422)

    def test_queue_lazily_auto_closes_open_logs(self):
        log = self._make_log(
            status=DailyLog.Status.OPEN,
            clock_in=at(DAY, 8),
            clock_out=None,
        )

        with patch(
            "app.tracking.services.clock.server_now",
            side_effect=lambda: at(DAY, 21),
        ):
            response = self.client.get(reverse("api_supervisor_logs"))

        self.assertEqual(response.status_code, 200)
        log.refresh_from_db()
        self.assertEqual(log.status, DailyLog.Status.PENDING)
        self.assertTrue(log.auto_closed)
        self.assertEqual(response.json()["data"]["logs"][0]["auto_closed"], True)


class ReviewPageTests(ReviewApiTestBase):
    def test_review_page_shows_pending_count(self):
        self._make_log()
        self._make_log(
            log_date=DAY - timedelta(days=1),
            status=DailyLog.Status.APPROVED,
        )

        response = self.client.get(reverse("supervisor_review"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["pending_reviews"], 1)
        self.assertContains(response, "Review queue")
