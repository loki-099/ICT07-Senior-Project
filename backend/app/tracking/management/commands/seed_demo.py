from datetime import datetime, time, timedelta
from io import BytesIO
from pathlib import Path
from re import fullmatch

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from reportlab.pdfgen import canvas

from app.accounts.models import StudentProfile, SupervisorProfile, User
from app.reports.models import WeeklyReport
from app.reports.services import total_weeks, week_bounds
from app.reports.storage import report_upload_path
from app.tracking.models import DailyLog

DEMO_PASSWORD = "Demo@12345"
SCENARIOS = (
    "pending", "on_track", "at_risk", "critical", "completed",
    "mixed", "critical", "on_track", "on_track", "pending",
)


def _demo_user(username, role, first_name, last_name):
    address = f"{username}@demo.example"
    user, created = User.objects.get_or_create(
        username=username,
        defaults={"email": address, "role": role, "first_name": first_name, "last_name": last_name},
    )
    if user.email != address or user.role != role or user.is_superuser or user.is_staff:
        raise CommandError(f"{username} is already used by a non-demo account.")
    if created:
        user.set_password(DEMO_PASSWORD)
        user.save(update_fields=["password"])
    return user


def _demo_student(index, supervisor, scenario, anchor, namespace):
    username = f"{namespace}_student{index}" if namespace else f"student{index}"
    student_number = f"DEMO-{namespace.upper()}-{index:02d}" if namespace else f"DEMO-{index:02d}"
    user = _demo_user(username, User.Role.STUDENT, "Demo", f"Student {index}")
    start = end = None
    if scenario != "pending":
        start = anchor - timedelta(weeks=10 if scenario == "completed" else 3)
        end = start + timedelta(days=55)
    student, _ = StudentProfile.objects.get_or_create(
        user=user,
        defaults={
            "supervisor": supervisor, "student_number": student_number,
            "program": "BSCS", "host_company": supervisor.organization,
            "enrollment_status": StudentProfile.EnrollmentStatus.ACTIVE if start else StudentProfile.EnrollmentStatus.PENDING,
            "start_date": start, "end_date": end,
        },
    )
    if student.supervisor_id != supervisor.pk or student.student_number != student_number:
        raise CommandError(f"{username} has a non-demo profile.")
    return student


def _seed_logs(student, scenario, today):
    start, end = student.start_date, student.end_date
    last_day = min(today - timedelta(days=1), end)
    weekdays = [
        day for offset in range((last_day - start).days + 1)
        if (day := start + timedelta(days=offset)).weekday() < 5
    ]
    if scenario == "critical":
        weekdays = weekdays[:1]
    for index, day in enumerate(weekdays):
        status = DailyLog.Status.APPROVED
        auto_closed = False
        hours = 8 if scenario == "completed" else 9
        if scenario == "at_risk":
            hours = 6.375
        if scenario == "mixed" and index < 3:
            status = DailyLog.Status.REJECTED if index == 0 else DailyLog.Status.PENDING
            auto_closed = index == 2
        clock_in = timezone.make_aware(datetime.combine(day, time(8)))
        clock_out = (
            timezone.make_aware(datetime.combine(day, settings.OJT_AUTO_CLOSE_TIME))
            if auto_closed else clock_in + timedelta(hours=hours)
        )
        reviewed = status in (DailyLog.Status.APPROVED, DailyLog.Status.REJECTED)
        DailyLog.objects.get_or_create(
            student=student, log_date=day,
            defaults={
                "clock_in": clock_in, "clock_out": clock_out, "status": status,
                "auto_closed": auto_closed,
                "task_summary": "Updated the project notes and reviewed internship tasks with the team.",
                "reviewed_by": student.supervisor if reviewed else None,
                "reviewed_at": clock_out if reviewed else None,
                "remarks": "Please add more detail about the tasks completed." if status == DailyLog.Status.REJECTED else "",
            },
        )


def _seed_reports(student, scenario, today):
    statuses = WeeklyReport.Status.values
    for week in range(1, total_weeks(student) + 1):
        start, _ = week_bounds(student, week)
        if start > today or (scenario == "critical" and week > 1):
            break
        status = statuses[(week - 1) % len(statuses)]
        if WeeklyReport.objects.filter(student=student, week_number=week).exists():
            continue
        graded = status != WeeklyReport.Status.SUBMITTED
        report = WeeklyReport(
            student=student, week_number=week, status=status,
            original_filename=f"demo-week-{week}.pdf",
            graded_by=student.supervisor if graded else None,
            graded_at=timezone.now() if graded else None,
            feedback="Please expand on the tasks and outcomes." if status in (
                WeeklyReport.Status.REVISE, WeeklyReport.Status.FAILED
            ) else "",
        )
        report.file = Path(report_upload_path(report, report.original_filename)).as_posix()
        report.save()


def _restore_report_files(student_ids):
    reports = WeeklyReport.objects.filter(student_id__in=student_ids).select_related("student")
    for report in reports:
        storage = report.file.storage
        if report.original_filename != f"demo-week-{report.week_number}.pdf":
            continue
        if not report.file.name or storage.exists(report.file.name):
            continue
        buffer = BytesIO()
        pdf = canvas.Canvas(buffer)
        pdf.drawString(72, 760, f"Demo weekly report: {report.student.student_number}")
        pdf.drawString(72, 738, f"Week {report.week_number}")
        pdf.drawString(72, 716, "Documented internship tasks, outcomes, and next steps.")
        pdf.save()
        storage.save(report.file.name, ContentFile(buffer.getvalue()))


class Command(BaseCommand):
    help = "Create the demo accounts, logs, and private report PDFs in DEBUG mode."

    def add_arguments(self, parser):
        parser.add_argument("--namespace", default="", help="Prefix demo usernames and student numbers.")

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_demo requires DEBUG=True.")

        namespace = options["namespace"]
        if namespace and not fullmatch(r"[a-z0-9]{1,12}", namespace):
            raise CommandError("Use 1–12 lowercase letters or digits for the demo namespace.")

        today = timezone.localdate()
        anchor = today - timedelta(days=today.weekday())
        student_ids = []
        with transaction.atomic():
            supervisors = []
            for index in (1, 2):
                username = f"{namespace}_supervisor{index}" if namespace else f"supervisor{index}"
                user = _demo_user(username, User.Role.SUPERVISOR, "Demo", f"Supervisor {index}")
                supervisor, _ = SupervisorProfile.objects.get_or_create(
                    user=user,
                    defaults={"organization": f"Demo Placement {index}", "position": "Mentor"},
                )
                supervisors.append(supervisor)
            for index, scenario in enumerate(SCENARIOS, start=1):
                supervisor = supervisors[0 if index <= 8 else 1]
                student = _demo_student(index, supervisor, scenario, anchor, namespace)
                student_ids.append(student.pk)
                if scenario == "pending" or not student.start_date or not student.end_date:
                    continue
                # Use the profile's original demo window so re-running the command does
                # not add new dated fixtures as the calendar advances.
                seed_start = student.start_date + timedelta(weeks=10 if scenario == "completed" else 3)
                seed_day = min(today, seed_start + timedelta(days=6))
                # The first run uses the current weekday. Preserve that date on rerun.
                first_run = timezone.localtime(student.created_at).date()
                if first_run >= seed_start:
                    seed_day = min(seed_day, first_run)
                _seed_logs(student, scenario, seed_day)
                _seed_reports(student, scenario, seed_day)
        _restore_report_files(student_ids)
        self.stdout.write(self.style.SUCCESS("Demo data is ready for 2 supervisors and 10 students."))
