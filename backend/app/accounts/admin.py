from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import StudentProfile, SupervisorProfile, User


class SupervisorProfileInline(admin.StackedInline):
    model = SupervisorProfile
    can_delete = False
    extra = 0
    verbose_name_plural = "Supervisor profile"


class StudentProfileInline(admin.StackedInline):
    model = StudentProfile
    can_delete = False
    extra = 0
    readonly_fields = ("created_at",)
    verbose_name_plural = "Student profile"


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    inlines = [SupervisorProfileInline, StudentProfileInline]
    list_display = (
        "username",
        "email",
        "first_name",
        "last_name",
        "role",
        "is_active",
        "is_staff",
    )
    list_filter = BaseUserAdmin.list_filter + ("role",)
    fieldsets = BaseUserAdmin.fieldsets + (
        ("OJT role", {"fields": ("role",)}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ("OJT role", {"fields": ("role", "email")}),
    )
    search_fields = (
        "username",
        "email",
        "first_name",
        "last_name",
        "student_profile__student_number",
    )
