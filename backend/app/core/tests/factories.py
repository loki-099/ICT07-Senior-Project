from datetime import datetime, time, timedelta

from django.utils import timezone

from app.accounts.models import StudentProfile, SupervisorProfile, User
from app.tracking.models import DailyLog

DEFAULT_PASSWORD = "Passw0rd!123"


def create_supervisor(
    *,
    username="sup1",
    password=DEFAULT_PASSWORD,
    organization="Acme",
    position="Mentor",
):
    user = User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password=password,
        role=User.Role.SUPERVISOR,
        first_name="Supervisor",
        last_name=username,
    )
    return SupervisorProfile.objects.create(
        user=user, organization=organization, position=position
    )


def create_student(
    *,
    supervisor=None,
    username="stud1",
    password=DEFAULT_PASSWORD,
    student_number=None,
    status=StudentProfile.EnrollmentStatus.PENDING,
    start_date=None,
    end_date=None,
):
    if supervisor is None:
        supervisor = create_supervisor(username=f"sup-{username}")
    if student_number is None:
        student_number = f"SN-{username}"
    user = User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password=password,
        role=User.Role.STUDENT,
        first_name="Student",
        last_name=username,
    )
    return StudentProfile.objects.create(
        user=user,
        student_number=student_number,
        program="BSCS",
        host_company="Acme Corp",
        supervisor=supervisor,
        enrollment_status=status,
        start_date=start_date,
        end_date=end_date,
    )


def create_active_student(
    *,
    supervisor=None,
    username="stud1",
    student_number=None,
    start_date=None,
    end_date=None,
):
    start_date = start_date or timezone.localdate()
    end_date = end_date or (start_date + timedelta(days=27))
    return create_student(
        supervisor=supervisor,
        username=username,
        student_number=student_number,
        status=StudentProfile.EnrollmentStatus.ACTIVE,
        start_date=start_date,
        end_date=end_date,
    )


def create_daily_log(
    *,
    student,
    log_date=None,
    status=DailyLog.Status.OPEN,
    clock_in=None,
    clock_out=None,
    task_summary="",
):
    log_date = log_date or timezone.localdate()
    if clock_in is None:
        clock_in = timezone.make_aware(datetime.combine(log_date, time(8, 0)))
    if status != DailyLog.Status.OPEN and clock_out is None:
        clock_out = timezone.make_aware(datetime.combine(log_date, time(17, 0)))
    return DailyLog.objects.create(
        student=student,
        log_date=log_date,
        clock_in=clock_in,
        clock_out=clock_out,
        status=status,
        task_summary=task_summary,
    )
