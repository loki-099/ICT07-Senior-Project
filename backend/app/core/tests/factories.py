from app.accounts.models import StudentProfile, SupervisorProfile, User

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
    )
