from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = "STUDENT", "Student"
        SUPERVISOR = "SUPERVISOR", "Supervisor"

    role = models.CharField(
        max_length=10, choices=Role.choices, blank=True, db_index=True
    )
    email = models.EmailField(unique=True)

    @property
    def is_student(self):
        return self.role == self.Role.STUDENT

    @property
    def is_supervisor(self):
        return self.role == self.Role.SUPERVISOR


class SupervisorProfile(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="supervisor_profile",
        limit_choices_to={"role": User.Role.SUPERVISOR},
    )
    organization = models.CharField(max_length=200, blank=True)
    position = models.CharField(max_length=120, blank=True)

    def __str__(self):
        return self.user.get_full_name() or self.user.username


class StudentProfile(models.Model):
    class EnrollmentStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACTIVE = "ACTIVE", "Active"

    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="student_profile"
    )
    student_number = models.CharField(max_length=20, unique=True)
    program = models.CharField(max_length=120)
    host_company = models.CharField(max_length=200)
    supervisor = models.ForeignKey(
        SupervisorProfile, on_delete=models.PROTECT, related_name="students"
    )
    enrollment_status = models.CharField(
        max_length=10,
        choices=EnrollmentStatus.choices,
        default=EnrollmentStatus.PENDING,
    )
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["supervisor", "enrollment_status"])]
        constraints = [
            models.CheckConstraint(
                check=(
                    models.Q(start_date__isnull=True)
                    | models.Q(end_date__isnull=True)
                    | models.Q(end_date__gt=models.F("start_date"))
                ),
                name="studentprofile_end_after_start",
            ),
            models.CheckConstraint(
                check=(
                    ~models.Q(enrollment_status="ACTIVE")
                    | (
                        models.Q(start_date__isnull=False)
                        & models.Q(end_date__isnull=False)
                    )
                ),
                name="studentprofile_active_requires_dates",
            ),
        ]

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username} ({self.student_number})"
