from django.contrib import admin

from app.reports.models import WeeklyReport


@admin.register(WeeklyReport)
class WeeklyReportAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "student",
        "week_number",
        "status",
        "uploaded_at",
        "graded_by",
        "graded_at",
    )
    list_filter = ("status",)
    search_fields = (
        "student__user__username",
        "student__student_number",
    )
    readonly_fields = (
        "student",
        "week_number",
        "file",
        "original_filename",
        "uploaded_at",
        "graded_at",
    )
    ordering = ("-uploaded_at",)
