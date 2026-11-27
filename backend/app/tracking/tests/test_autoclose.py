from datetime import date, datetime, time, timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from app.core.tests.factories import create_daily_log, create_student
from app.tracking.models import DailyLog
from app.tracking.services.autoclose import close_stale_logs


def at(day, hour, minute=0):
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


class CloseStaleLogsTests(TestCase):
    def setUp(self):
        self.student = create_student(username="stud1")
        self.log_date = date(2026, 3, 9)
        self.next_day = date(2026, 3, 10)

    def test_previous_day_open_closed_at_cutoff(self):
        log = create_daily_log(
            student=self.student,
            log_date=self.log_date,
            clock_in=at(self.log_date, 8),
        )

        closed = close_stale_logs(now=at(self.next_day, 9))

        self.assertEqual(closed, 1)
        log.refresh_from_db()
        self.assertEqual(log.status, DailyLog.Status.PENDING)
        self.assertTrue(log.auto_closed)
        self.assertEqual(log.clock_out, at(self.log_date, 20))

    def test_late_clock_in_is_not_moved_before_clock_in(self):
        late = at(self.log_date, 21, 15)
        log = create_daily_log(
            student=self.student, log_date=self.log_date, clock_in=late
        )

        close_stale_logs(now=at(self.next_day, 9))

        log.refresh_from_db()
        self.assertEqual(log.clock_out, late)

    def test_today_before_cutoff_remains_open(self):
        log = create_daily_log(
            student=self.student,
            log_date=self.log_date,
            clock_in=at(self.log_date, 8),
        )

        closed = close_stale_logs(now=at(self.log_date, 19, 59))

        self.assertEqual(closed, 0)
        log.refresh_from_db()
        self.assertEqual(log.status, DailyLog.Status.OPEN)
        self.assertIsNone(log.clock_out)

    def test_today_at_cutoff_closes(self):
        log = create_daily_log(
            student=self.student,
            log_date=self.log_date,
            clock_in=at(self.log_date, 8),
        )

        closed = close_stale_logs(now=at(self.log_date, 20))

        self.assertEqual(closed, 1)
        log.refresh_from_db()
        self.assertEqual(log.clock_out, at(self.log_date, 20))

    def test_second_run_is_idempotent(self):
        log = create_daily_log(
            student=self.student,
            log_date=self.log_date,
            clock_in=at(self.log_date, 8),
        )
        close_stale_logs(now=at(self.next_day, 9))
        log.refresh_from_db()
        first_clock_out = log.clock_out

        closed = close_stale_logs(now=at(self.next_day, 10))

        self.assertEqual(closed, 0)
        log.refresh_from_db()
        self.assertEqual(log.clock_out, first_clock_out)
        self.assertEqual(log.status, DailyLog.Status.PENDING)

    def test_scope_limits_to_one_student(self):
        other = create_student(username="stud2")
        own_log = create_daily_log(
            student=self.student,
            log_date=self.log_date,
            clock_in=at(self.log_date, 8),
        )
        other_log = create_daily_log(
            student=other,
            log_date=self.log_date,
            clock_in=at(self.log_date, 8),
        )

        closed = close_stale_logs(
            student=self.student, now=at(self.next_day, 9)
        )

        self.assertEqual(closed, 1)
        own_log.refresh_from_db()
        other_log.refresh_from_db()
        self.assertEqual(own_log.status, DailyLog.Status.PENDING)
        self.assertEqual(other_log.status, DailyLog.Status.OPEN)

    def test_non_open_logs_are_untouched(self):
        log = create_daily_log(
            student=self.student,
            log_date=self.log_date,
            status=DailyLog.Status.PENDING,
            clock_in=at(self.log_date, 8),
            clock_out=at(self.log_date, 17),
        )

        closed = close_stale_logs(now=at(self.next_day, 9))

        self.assertEqual(closed, 0)
        log.refresh_from_db()
        self.assertFalse(log.auto_closed)
        self.assertEqual(log.clock_out, at(self.log_date, 17))


class AutoCloseCommandTests(TestCase):
    def setUp(self):
        self.student = create_student(username="stud1")
        self.log_date = timezone.localdate() - timedelta(days=1)

    def test_command_closes_previous_day_logs(self):
        log = create_daily_log(
            student=self.student,
            log_date=self.log_date,
            clock_in=timezone.make_aware(
                datetime.combine(self.log_date, time(8, 0))
            ),
        )

        out = StringIO()
        call_command("auto_close_logs", stdout=out)

        log.refresh_from_db()
        self.assertEqual(log.status, DailyLog.Status.PENDING)
        self.assertTrue(log.auto_closed)
        self.assertIn("Closed 1 stale log(s).", out.getvalue())

    def test_command_is_idempotent(self):
        create_daily_log(
            student=self.student,
            log_date=self.log_date,
            clock_in=timezone.make_aware(
                datetime.combine(self.log_date, time(8, 0))
            ),
        )
        call_command("auto_close_logs", stdout=StringIO())

        out = StringIO()
        call_command("auto_close_logs", stdout=out)

        self.assertIn("Closed 0 stale log(s).", out.getvalue())
