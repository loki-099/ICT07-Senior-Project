from django.test import TestCase
from django.urls import reverse

from app.accounts.models import User
from app.core.tests.factories import (
    create_active_student,
    create_supervisor,
)


class RBACTests(TestCase):
    def setUp(self):
        self.student = create_active_student(username="stud1")
        self.supervisor = create_supervisor(username="sup1")

    def test_anonymous_page_redirects_to_login_with_next(self):
        response = self.client.get(reverse("student_dashboard"))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])
        self.assertIn("next=", response["Location"])

    def test_anonymous_api_returns_401_json(self):
        response = self.client.get("/api/student/clock/status/")

        self.assertEqual(response.status_code, 401)
        payload = response.json()
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error"]["code"], "unauthenticated")
        self.assertIn("login_url", payload)

    def test_student_cannot_access_supervisor_page(self):
        self.client.force_login(self.student.user)

        response = self.client.get(reverse("supervisor_dashboard"))

        self.assertEqual(response.status_code, 403)

    def test_supervisor_cannot_access_student_page(self):
        self.client.force_login(self.supervisor.user)

        response = self.client.get(reverse("student_dashboard"))

        self.assertEqual(response.status_code, 403)

    def test_student_cannot_access_supervisor_api(self):
        self.client.force_login(self.student.user)

        response = self.client.get("/api/supervisor/summary/")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "forbidden")

    def test_blank_role_root_redirects_to_admin(self):
        user = User.objects.create_user(
            username="rootuser",
            email="root@example.com",
            password="Passw0rd!123",
        )
        self.client.force_login(user)

        response = self.client.get(reverse("home"))

        self.assertRedirects(
            response, reverse("admin:index"), fetch_redirect_response=False
        )

    def test_authenticated_root_redirects_by_role(self):
        self.client.force_login(self.student.user)

        response = self.client.get(reverse("home"))

        self.assertRedirects(response, reverse("student_dashboard"))
