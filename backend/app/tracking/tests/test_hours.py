from datetime import date, datetime, time, timedelta
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from app.core.tests.factories import (
    create_active_student,
    create_daily_log,
    create_supervisor,
)
from app.tracking.models import DailyLog
from app.tracking.services.hours import (
    days_left,
    hours_summary,
    progress_summary,
    weekly_hours,
)

DAY = date(2026, 3, 10)


def at(day, hour, minute=0):
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


class HoursSummaryTests(TestCase):
    def setUp(self):
        self.supervisor = create_supervisor(username="sup1")
        self.student = create_active_student(
            supervisor=self.supervisor,
            username="stud1",
            start_date=date(2026, 3, 1),
            end_date=date(2026, 3, 31),
        )

    def test_only_approved_hours_count(self):
        create_daily_log(
            student=self.student,
            log_date=date(2026, 3, 2),
            status=DailyLog.Status.APPROVED,
            clock_in=at(date(2026, 3, 2), 8),
            clock_out=at(date(2026, 3, 2), 16),
        )
        create_daily_log(
            student=self.student,
            log_date=date(2026, 3, 3),
            status=DailyLog.Status.APPROVED,
            clock_in=at(date(2026, 3, 3), 8),
            clock_out=at(date(2026, 3, 3), 12),
        )
        create_daily_log(
            student=self.student,
            log_date=date(2026, 3, 4),
            status=DailyLog.Status.PENDING,
            clock_in=at(date(2026, 3, 4), 8),
            clock_out=at(date(2026, 3, 4), 13),
        )
        create_daily_log(
            student=self.student,
            log_date=date(2026, 3, 5),
            status=DailyLog.Status.REJECTED,
            clock_in=at(date(2026, 3, 5), 8),
            clock_out=at(date(2026, 3, 5), 17),
        )
        create_daily_log(
            student=self.student,
            log_date=date(2026, 3, 6),
            status=DailyLog.Status.OPEN,
            clock_in=at(date(2026, 3, 6), 8),
        )

        data = hours_summary(self.student)

        self.assertEqual(data["approved_hours"], 12.0)
        self.assertEqual(data["pending_hours"], 5.0)
        self.assertEqual(data["remaining_hours"], 288.0)
        self.assertEqual(data["required_hours"], 300)
        self.assertEqual(data["percent"], 4.0)

    @override_settings(OJT_REQUIRED_HOURS=10)
    def test_percent_is_capped_at_100(self):
        create_daily_log(
            student=self.student,
            log_date=date(2026, 3, 2),
            status=DailyLog.Status.APPROVED,
            clock_in=at(date(2026, 3, 2), 8),
            clock_out=at(date(2026, 3, 2), 20),
        )

        data = hours_summary(self.student)

        self.assertEqual(data["percent"], 100.0)
        self.assertEqual(data["remaining_hours"], 0.0)

    def test_days_left_is_inclusive_and_never_negative(self):
        self.assertEqual(days_left(self.student, today=DAY), 22)
        self.assertEqual(
            days_left(self.student, today=date(2026, 4, 1)), 0
        )

    def test_days_left_without_end_date_is_zero(self):
        self.student.end_date = None
        self.assertEqual(days_left(self.student, today=DAY), 0)

    def test_progress_summary_includes_days_left(self):
        data = progress_summary(self.student, today=DAY)
        self.assertEqual(data["days_left"], 22)


class WeeklyHoursTests(TestCase):
    def setUp(self):
        self.supervisor = create_supervisor(username="sup1")
        self.student = create_active_student(
            supervisor=self.supervisor,
            username="stud1",
            start_date=date(2026, 3, 1),
            end_date=date(2026, 3, 31),
        )

    def test_groups_by_week_starting_monday(self):
        create_daily_log(
            student=self.student,
            log_date=date(2026, 3, 2),
            status=DailyLog.Status.APPROVED,
            clock_in=at(date(2026, 3, 2), 8),
            clock_out=at(date(2026, 3, 2), 16),
        )
        create_daily_log(
            student=self.student,
            log_date=date(2026, 3, 4),
            status=DailyLog.Status.PENDING,
            clock_in=at(date(2026, 3, 4), 8),
            clock_out=at(date(2026, 3, 4), 13),
        )
        create_daily_log(
            student=self.student,
            log_date=date(2026, 3, 9),
            status=DailyLog.Status.APPROVED,
            clock_in=at(date(2026, 3, 9), 8),
            clock_out=at(date(2026, 3, 9), 12),
        )

        rows = weekly_hours(self.student)

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["week_start"], date(2026, 3, 2))
        self.assertEqual(rows[0]["approved_hours"], 8.0)
        self.assertEqual(rows[0]["pending_hours"], 5.0)
        self.assertEqual(rows[1]["week_start"], date(2026, 3, 9))
        self.assertEqual(rows[1]["approved_hours"], 4.0)

    def test_limits_number_of_weeks(self):
        for offset in range(3):
            day = date(2026, 3, 2) + timedelta(days=offset * 7)
            create_daily_log(
                student=self.student,
                log_date=day,
                status=DailyLog.Status.APPROVED,
                clock_in=at(day, 8),
                clock_out=at(day, 9),
            )

        self.assertEqual(len(weekly_hours(self.student, weeks=2)), 2)


class ProgressApiTests(TestCase):
    def setUp(self):
        self.supervisor = create_supervisor(username="sup1")
        self.student = create_active_student(
            supervisor=self.supervisor,
            username="stud1",
            start_date=date(2026, 3, 1),
            end_date=date(2026, 3, 31),
        )
        self.client.force_login(self.student.user)

    def test_progress_returns_hours_and_risk(self):
        create_daily_log(
            student=self.student,
            log_date=date(2026, 3, 2),
            status=DailyLog.Status.APPROVED,
            clock_in=at(date(2026, 3, 2), 8),
            clock_out=at(date(2026, 3, 2), 16),
        )

        with patch(
            "app.tracking.services.hours.timezone.localdate",
            return_value=DAY,
        ):
            response = self.client.get(reverse("api_student_progress"))

        self.assertEqual(response.status_code, 200)
        data = response.json()["data"]
        self.assertEqual(data["approved_hours"], 8.0)
        self.assertEqual(data["percent"], 2.7)
        self.assertEqual(data["days_left"], 22)
        self.assertEqual(data["risk"]["status"], "CRITICAL")
        self.assertTrue(data["risk"]["reasons"])

    def test_progress_reflects_only_approved_logs(self):
        create_daily_log(
            student=self.student,
            log_date=date(2026, 3, 2),
            status=DailyLog.Status.APPROVED,
            clock_in=at(date(2026, 3, 2), 8),
            clock_out=at(date(2026, 3, 2), 16),
        )
        create_daily_log(
            student=self.student,
            log_date=date(2026, 3, 3),
            status=DailyLog.Status.PENDING,
            clock_in=at(date(2026, 3, 3), 8),
            clock_out=at(date(2026, 3, 3), 17),
        )

        response = self.client.get(reverse("api_student_progress"))

        data = response.json()["data"]
        self.assertEqual(data["approved_hours"], 8.0)
        self.assertEqual(data["pending_hours"], 9.0)
