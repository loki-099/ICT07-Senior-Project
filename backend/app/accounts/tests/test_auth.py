from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from app.accounts.forms import StudentRegistrationForm
from app.accounts.models import StudentProfile, User
from app.core.tests.factories import (
    create_active_student,
    create_student,
    create_supervisor,
)


class RegistrationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.supervisor = create_supervisor(username="sup1")

    def payload(self, **overrides):
        data = {
            "username": "newstudent",
            "first_name": "New",
            "last_name": "Student",
            "email": "new@example.com",
            "student_number": "2024-9999",
            "program": "BSCS",
            "host_company": "Acme",
            "supervisor": self.supervisor.pk,
            "password1": "Str0ngPass!23",
            "password2": "Str0ngPass!23",
        }
        data.update(overrides)
        return data

    def test_registration_creates_pending_student_and_logs_in(self):
        response = self.client.post(reverse("register"), self.payload())

        self.assertRedirects(response, reverse("student_pending"))
        user = User.objects.get(username="newstudent")
        self.assertEqual(user.role, User.Role.STUDENT)
        self.assertEqual(
            user.student_profile.enrollment_status,
            StudentProfile.EnrollmentStatus.PENDING,
        )
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_duplicate_email_rejected(self):
        create_student(
            supervisor=self.supervisor,
            username="existing",
            student_number="2024-0001",
        )
        form = StudentRegistrationForm(self.payload(email="existing@example.com"))

        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)

    def test_duplicate_student_number_rejected(self):
        create_student(
            supervisor=self.supervisor,
            username="existing",
            student_number="2024-0001",
        )
        form = StudentRegistrationForm(self.payload(student_number="2024-0001"))

        self.assertFalse(form.is_valid())
        self.assertIn("student_number", form.errors)

    def test_password_mismatch_rejected(self):
        form = StudentRegistrationForm(self.payload(password2="Different!23"))

        self.assertFalse(form.is_valid())
        self.assertIn("password2", form.errors)

    def test_inactive_supervisor_not_selectable(self):
        self.supervisor.user.is_active = False
        self.supervisor.user.save(update_fields=["is_active"])

        form = StudentRegistrationForm()

        self.assertFalse(form.fields["supervisor"].queryset.exists())


class LoginTests(TestCase):
    def setUp(self):
        cache.clear()
        self.student = create_active_student(username="stud1")
        self.supervisor = create_supervisor(username="sup1")

    def test_student_login_redirects_to_dashboard(self):
        response = self.client.post(
            reverse("login"),
            {"username": "stud1", "password": "Passw0rd!123"},
        )

        self.assertRedirects(response, reverse("student_dashboard"))

    def test_supervisor_login_redirects_to_dashboard(self):
        response = self.client.post(
            reverse("login"),
            {"username": "sup1", "password": "Passw0rd!123"},
        )

        self.assertRedirects(response, reverse("supervisor_dashboard"))

    def test_invalid_login_shows_generic_message(self):
        response = self.client.post(
            reverse("login"),
            {"username": "stud1", "password": "wrong-password"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Invalid username or password.")

    def test_safe_next_is_used(self):
        response = self.client.post(
            reverse("login") + "?next=" + reverse("student_pending"),
            {"username": "stud1", "password": "Passw0rd!123"},
        )

        self.assertRedirects(response, reverse("student_pending"))

    def test_unsafe_next_is_ignored(self):
        response = self.client.post(
            reverse("login") + "?next=https://evil.example.com/",
            {"username": "stud1", "password": "Passw0rd!123"},
        )

        self.assertRedirects(response, reverse("student_dashboard"))

    def test_logout_requires_post(self):
        self.client.force_login(self.student.user)

        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        response = self.client.post(reverse("logout"))
        self.assertRedirects(response, reverse("login"))
