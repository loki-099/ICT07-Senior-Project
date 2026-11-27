from io import BytesIO
from xml.sax.saxutils import escape

from django.http import FileResponse
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

from app.reports.services import all_weeks_summary
from app.tracking.models import DailyLog
from app.tracking.services.hours import DURATION, _to_hours
from app.tracking.services.risk import RISK_LABELS, progress_with_risk


def _text(value, style):
    text = "" if value is None else str(value)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return Paragraph(escape(text).replace("\n", "<br/>"), style)


def _table(headings, rows, widths, styles):
    cells = [[_text(heading, styles["Normal"]) for heading in headings]]
    cells.extend([_text(value, styles["BodyText"]) for value in row] for row in rows)
    table = Table(cells, colWidths=widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EDEDFF")),
        ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor("#B7B8DA")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F5F8")]),
    ]))
    return table


def _summary_excerpt(summary):
    excerpt = " ".join(summary.split())
    return excerpt[:240] + ("…" if len(excerpt) > 240 else "")


def summary_pdf(student):
    """FR-X1: build a private OJT summary with escaped ReportLab text."""
    buffer = BytesIO()
    styles = getSampleStyleSheet()
    document = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=36, rightMargin=36,
        topMargin=36, bottomMargin=44, title="OJT summary",
    )
    progress, risk = progress_with_risk(student)
    supervisor = student.supervisor.user
    story = [
        Paragraph("OJT summary", styles["Title"]),
        _text(f"Student: {student.user.get_full_name() or student.user.username}", styles["BodyText"]),
        _text(f"Student number: {student.student_number}", styles["BodyText"]),
        _text(f"Company: {student.host_company}", styles["BodyText"]),
        _text(f"Supervisor: {supervisor.get_full_name() or supervisor.username}", styles["BodyText"]),
        _text(
            f"OJT period: {student.start_date} to {student.end_date}"
            if student.start_date and student.end_date else "OJT period: Not set",
            styles["BodyText"],
        ),
        Paragraph("Progress", styles["Heading2"]),
        _text(
            f"Approved: {progress['approved_hours']:.2f} h | Pending: {progress['pending_hours']:.2f} h | "
            f"Remaining: {progress['remaining_hours']:.2f} h | Progress: {progress['percent']:.1f}%",
            styles["BodyText"],
        ),
        _text(f"Risk: {RISK_LABELS[risk.status]}", styles["BodyText"]),
        Paragraph("Approved logs", styles["Heading2"]),
    ]
    logs = student.daily_logs.filter(status=DailyLog.Status.APPROVED).annotate(
        duration=DURATION
    ).order_by("log_date", "pk")
    log_rows = [
        (
            log.log_date, timezone.localtime(log.clock_in).strftime("%H:%M"),
            timezone.localtime(log.clock_out).strftime("%H:%M"), f"{_to_hours(log.duration):.2f}",
            _summary_excerpt(log.task_summary),
        )
        for log in logs
    ]
    if log_rows:
        story.append(_table(("Date", "In", "Out", "Hours", "Task summary"),
                            log_rows, (76, 44, 44, 44, 300), styles))
    else:
        story.append(Paragraph("No approved logs yet.", styles["BodyText"]))

    story.append(Paragraph("Weekly reports", styles["Heading2"]))
    report_rows = [
        (week["week_number"], week["due_date"], week["status"].replace("_", " ").title())
        for week in all_weeks_summary(student)
    ]
    if report_rows:
        story.append(_table(("Week", "Due date", "Status"), report_rows, (70, 112, 326), styles))
    else:
        story.append(Paragraph("No reporting weeks scheduled.", styles["BodyText"]))

    generated = timezone.localtime().strftime("%Y-%m-%d %H:%M %Z")

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 9)
        canvas.drawString(doc.leftMargin, 26, f"Generated at {generated}")
        canvas.drawRightString(A4[0] - doc.rightMargin, 26, f"Page {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    buffer.seek(0)
    return FileResponse(buffer, as_attachment=True, filename="summary.pdf", content_type="application/pdf")
