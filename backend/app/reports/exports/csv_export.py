import csv

from django.http import HttpResponse
from django.utils import timezone

from app.tracking.services.hours import DURATION, _to_hours
from app.tracking.services.risk import supervisor_risk_rows


def safe_cell(value):
    """FR-X1: protect text cells that spreadsheet software could interpret."""
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + text
    return text


def _attachment(filename, columns, rows):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(columns)
    writer.writerows(tuple(map(safe_cell, row)) for row in rows)
    return response


def students_csv(supervisor):
    rows = supervisor_risk_rows(supervisor, timezone.localdate())
    rows.sort(key=lambda row: row[0].student_number.casefold())
    return _attachment(
        "students.csv",
        ("student_number", "name", "company", "approved_hours", "pending_hours",
         "percent", "risk", "missed_days", "overdue_reports", "start", "end"),
        (
            (
                student.student_number, student.user.get_full_name() or student.user.username,
                student.host_company, progress["approved_hours"], progress["pending_hours"],
                progress["percent"], risk.status, risk.missed_days, risk.overdue_reports,
                student.start_date, student.end_date,
            )
            for student, progress, risk in rows
        ),
    )


def logs_csv(student):
    logs = student.daily_logs.annotate(duration=DURATION).order_by("log_date", "pk")
    return _attachment(
        "logs.csv",
        ("date", "clock_in", "clock_out", "hours", "status", "auto_closed", "task_summary", "remarks"),
        (
            (
                log.log_date, timezone.localtime(log.clock_in).isoformat(),
                timezone.localtime(log.clock_out).isoformat() if log.clock_out else None,
                _to_hours(log.duration) if log.clock_out else None,
                log.status, log.auto_closed, log.task_summary, log.remarks,
            )
            for log in logs.iterator()
        ),
    )
