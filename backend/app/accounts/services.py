from django.db import transaction

from .models import StudentProfile, User


def register_student(
    *,
    username,
    first_name,
    last_name,
    email,
    student_number,
    program,
    host_company,
    supervisor,
    password,
):
    """Create a STUDENT user and PENDING profile atomically (FR-A1, PRD §3.1)."""
    with transaction.atomic():
        user = User.objects.create_user(
            username=username,
            email=email,
            first_name=first_name,
            last_name=last_name,
            password=password,
            role=User.Role.STUDENT,
        )
        profile = StudentProfile.objects.create(
            user=user,
            student_number=student_number,
            program=program,
            host_company=host_company,
            supervisor=supervisor,
        )
    return user, profile
