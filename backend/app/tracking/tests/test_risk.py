from datetime import date, datetime, time, timedelta
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from app.core.tests.factories import create_active_student, create_daily_log, create_student, create_supervisor
from app.tracking.models import DailyLog
from app.tracking.services.risk import compute_risk, supervisor_risk_rows


START = date(2026, 1, 5)
TODAY = date(2026, 1, 19)
END = date(2026, 1, 30)


def last_weekdays(today):
    dates = [today - timedelta(days=offset) for offset in range(1, 8)]
    return sorted(day for day in dates if day.weekday() < 5)


class RiskThresholdTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student = create_active_student(start_date=START, end_date=END)

    def test_pace_thresholds_are_strict(self):
        # Ten of twenty weekdays have elapsed, so the expected pace is 150 h.
        for hours, status in (
            (150, "ON_TRACK"), (135, "ON_TRACK"), (134.99, "AT_RISK"),
            (112.5, "AT_RISK"), (112.49, "CRITICAL"),
        ):
            with self.subTest(hours=hours), self.assertNumQueries(0):
                result = compute_risk(
                    self.student, TODAY, credited_hours=hours,
                    logged_dates=set(last_weekdays(TODAY)), report_weeks={1},
                )
                self.assertEqual(result.status, status)

    def test_missed_day_thresholds_are_inclusive(self):
        weekdays = last_weekdays(TODAY)
        for missed, status in ((1, "ON_TRACK"), (2, "AT_RISK"), (3, "AT_RISK"), (4, "CRITICAL")):
            with self.subTest(missed=missed):
                result = compute_risk(
                    self.student, TODAY, credited_hours=150,
                    logged_dates=set(weekdays[missed:]), report_weeks={1},
                )
                self.assertEqual((result.status, result.missed_days), (status, missed))

    def test_exact_boundary_with_fractional_expected_hours(self):
        self.student.end_date = date(2026, 2, 10)
        today = date(2026, 1, 22)
        # Thirteen of twenty-seven weekdays have elapsed. 130 h is exactly 10% behind.
        result = compute_risk(
            self.student, today, credited_hours=130,
            logged_dates=set(last_weekdays(today)), report_weeks={1, 2},
        )
        self.assertEqual((result.status, result.behind_pct), ("ON_TRACK", 10.0))

    def test_overdue_thresholds_and_due_day(self):
        today = date(2026, 1, 26)
        for filed, status in (({1, 2}, "ON_TRACK"), ({1}, "AT_RISK"), (set(), "CRITICAL")):
            with self.subTest(filed=filed):
                result = compute_risk(
                    self.student, today, credited_hours=225,
                    logged_dates=set(last_weekdays(today)), report_weeks=filed,
                )
                self.assertEqual((result.status, result.overdue_reports), (status, 2 - len(filed)))
        due_date = date(2026, 1, 20)
        self.assertEqual(compute_risk(
            self.student, due_date, credited_hours=165,
            logged_dates=set(last_weekdays(due_date)), report_weeks={1},
        ).overdue_reports, 0)

    def test_not_started_pending_and_completed(self):
        with self.assertNumQueries(0):
            for today in (START - timedelta(days=1), START):
                result = compute_risk(
                    self.student, today, credited_hours=0,
                    logged_dates=set(), report_weeks=set(),
                )
                self.assertEqual((result.status, result.reasons), ("ON_TRACK", []))
            completed = compute_risk(self.student, TODAY, credited_hours=300, approved_hours=300)
            self.assertEqual((completed.status, completed.reasons), ("ON_TRACK", []))
            pending_credit = compute_risk(
                self.student, TODAY, credited_hours=300, approved_hours=50,
                logged_dates=set(), report_weeks=set(),
            )
            self.assertEqual(pending_credit.status, "CRITICAL")
        pending = create_student(username="pending", supervisor=self.student.supervisor)
        with self.assertNumQueries(0):
            self.assertEqual(compute_risk(pending, TODAY).status, "ON_TRACK")


class DashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.supervisor = create_supervisor()
        cls.student = create_active_student(supervisor=cls.supervisor, start_date=START, end_date=END)
        cls.other = create_active_student(username="foreign", start_date=START, end_date=END)
        for index, day in enumerate(last_weekdays(TODAY)):
            create_daily_log(
                student=cls.student, log_date=day,
                clock_in=timezone.make_aware(datetime.combine(day, time(0))),
                clock_out=timezone.make_aware(datetime.combine(day, time(21))),
                status=DailyLog.Status.PENDING if index == 0 else DailyLog.Status.APPROVED,
            )

    def setUp(self):
        self.client.force_login(self.supervisor.user)
        localdate = patch("app.tracking.services.risk.timezone.localdate", return_value=TODAY)
        localdate.start()
        self.addCleanup(localdate.stop)

    def test_critical_filter_includes_student_thirty_percent_behind(self):
        response = self.client.get(reverse("api_supervisor_students"), {
            "risk": "CRITICAL", "q": "Student stud1", "sort": "-progress", "page_size": 1,
        })
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["meta"]["total"], 1)
        student, = response.json()["data"]["students"]
        self.assertEqual(student["id"], self.student.pk)
        self.assertEqual(student["risk"]["behind_pct"], 30.0)
        self.assertIn("30.0% behind expected pace", student["risk"]["reasons"])
        self.assertEqual(student["approved_hours"], 84.0)
        self.assertEqual(student["missed_days"], 0)
        unfiltered = self.client.get(reverse("api_supervisor_students")).json()
        self.assertEqual(unfiltered["meta"]["total"], 1)

    def test_bulk_risk_queries_stay_constant(self):
        with self.assertNumQueries(3):
            self.assertEqual(len(supervisor_risk_rows(self.supervisor, TODAY)), 1)
        for index in range(3):
            create_active_student(
                supervisor=self.supervisor, username=f"extra{index}", start_date=START, end_date=END
            )
        with self.assertNumQueries(3):
            self.assertEqual(len(supervisor_risk_rows(self.supervisor, TODAY)), 4)

    def test_summary_and_detail_are_scoped(self):
        summary = self.client.get(reverse("api_supervisor_summary")).json()["data"]
        self.assertEqual((summary["students"], summary["pending_logs"], summary["critical"]), (1, 1, 1))
        distribution = self.client.get(reverse("api_supervisor_risk_summary")).json()["data"]
        self.assertEqual(distribution["counts"], [0, 0, 1])
        for route in ("supervisor_student_detail", "api_supervisor_student_detail", "api_supervisor_student_hours_chart"):
            with self.subTest(route=route):
                self.assertEqual(self.client.get(reverse(route, args=[self.other.pk])).status_code, 404)
        detail = self.client.get(reverse("api_supervisor_student_detail", args=[self.student.pk]))
        self.assertEqual(detail.json()["data"]["risk"]["status"], "CRITICAL")
        self.assertContains(self.client.get(reverse("supervisor_student_detail", args=[self.student.pk])), "Weekly reports")
        self.assertContains(self.client.get(reverse("supervisor_dashboard")), "studentRiskFilters")

    def test_student_and_supervisor_chart_data_match(self):
        chart = self.client.get(reverse("api_supervisor_student_hours_chart", args=[self.student.pk]))
        self.assertEqual(chart.status_code, 200)
        self.client.force_login(self.student.user)
        own_chart = self.client.get(reverse("api_student_hours_chart"))
        self.assertEqual(own_chart.json()["data"], {"labels": ["Jan 12"], "approved": [84.0], "pending": [21.0]})
        self.assertEqual(own_chart.json(), chart.json())
        self.assertContains(self.client.get(reverse("student_dashboard")), "Weekly report checklist")
