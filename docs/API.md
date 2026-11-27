# API — OJT Manager

Endpoint contracts are defined in `ARCHITECTURE.md` §9. This reference covers the implemented JSON API and CSV/PDF downloads.

All success responses use `{"ok": true, "data": {...}}`; paginated lists add `meta` with `page`, `page_size`, `total`, `total_pages`. Errors use `{"ok": false, "error": {"code", "message", "fields?"}}`.

API requests are limited to 60 per fixed minute per signed-in user or anonymous client IP. Login and registration POSTs share a limit of five per fixed minute per IP. The first request over the limit is audited. A throttled response is `429` with a `Retry-After` header in seconds. API responses use the error code `rate_limited`. The local cache applies limits per server process.

Use the Django session cookie for authentication and send the page's CSRF token in `X-CSRFToken` for API writes. API requests without a session return `401` and a `login_url`. Requests from the wrong role return `403`. Supervisor requests for objects outside their assignment return `404`.

## Implemented — enrollment

| Method & path | Purpose | Body → `data` |
|---|---|---|
| `POST /api/supervisor/students/<id>/enroll/` | Activate a pending assigned student | `{start_date, end_date}` → `{student}` · `409` already active · `422` invalid dates |
| `PATCH /api/supervisor/students/<id>/dates/` | Update dates for an active assigned student | `{start_date, end_date}` → `{student}` · `409` invalid transition or a range that excludes an existing log · `422` invalid dates |

Send calendar dates as `YYYY-MM-DD`.

## Implemented — student time tracking

| Method & path | Purpose | Body → `data` |
|---|---|---|
| `GET /api/student/clock/status/` | Runs auto-close, then returns today's state | → `{state: "IDLE"\|"CLOCKED_IN"\|"PENDING_REVIEW", log: {...}\|null, server_time}` |
| `POST /api/student/clock/in/` | Server-stamped clock-in | `{}` → `201 {log}` · `409 already_logged_today` · `403 not_enrolled` / `outside_ojt_period` |
| `POST /api/student/clock/out/` | Server-stamped clock-out + summary | `{task_summary}` → `{log}` · `422` summary length · `409 not_clocked_in` |
| `GET /api/student/logs/?status=&page=&page_size=` | Own logs, newest first | → `{logs: [{id, log_date, clock_in, clock_out, duration_minutes, status, auto_closed, task_summary, remarks, can_edit}]}` + `meta` |
| `PATCH /api/student/logs/<id>/` | Resubmit rejected/auto-closed summary (BR-10) | `{task_summary}` → `{log}` · `409 invalid_transition` · `404 not_found` |

Log payload timestamps are Asia/Manila ISO-8601 strings. `duration_minutes` is derived, never stored. `can_edit` is `true` for `REJECTED` logs or `PENDING` logs that were auto-closed.

## Implemented — review & hours

| Method & path | Purpose | Body → `data` |
|---|---|---|
| `GET /api/student/progress/` | Approved/pending hours, progress, and risk (BR-02, BR-17) | → `{approved_hours, pending_hours, remaining_hours, required_hours, percent, days_left, risk}`. |
| `GET /api/supervisor/logs/?status=PENDING&student=&from=&to=&page=&page_size=` | Review queue for the supervisor's students | Defaults to `PENDING`, oldest first. → `{logs: [{id, log_date, clock_in, clock_out, duration_minutes, status, auto_closed, task_summary, remarks, reviewed_at, student: {id, name, student_number, company}}]}` + `meta` · `404` foreign student filter · `422` bad filters |
| `POST /api/supervisor/logs/<id>/approve/` | `PENDING → APPROVED` (BR-08/09) | `{remarks?, clock_out?}` → `{log}` · `422` empty summary / missing or invalid confirmed clock-out · `409 invalid_transition` · `404 not_found` |
| `POST /api/supervisor/logs/<id>/reject/` | `PENDING → REJECTED` (BR-10) | `{remarks}` (≥5 chars) → `{log}` · `422` short remarks · `409 invalid_transition` · `404 not_found` |

Approving an `auto_closed` log requires `clock_out` on the log's date and not before `clock_in`. Approving replaces prior remarks; rejecting stores the rejection reason. Cross-supervisor log access returns `404`. Only `APPROVED` durations count toward progress; `percent` is capped at 100.

## Implemented — weekly reports

| Method & path | Purpose | Body → `data` |
|---|---|---|
| `GET /api/student/reports/` | List the student's report weeks | → `{reports: [...]}` |
| `POST /api/student/reports/` | Submit a weekly PDF or replace a report marked `REVISE` | Multipart `week_number` and `file` → `201 {report}` · `422` invalid file or week · `409` re-upload blocked |
| `GET /api/supervisor/reports/?status=&student=&page=&page_size=` | List and filter reports from the supervisor's students | → `{reports: [...]}` + `meta` · `404` foreign student filter |
| `POST /api/supervisor/reports/<id>/grade/` | Grade a report `PASSED`, `REVISE`, or `FAILED` | `{verdict, feedback?}` → `{report}` · `422` invalid verdict or feedback · `404` foreign report |
| `GET /reports/<id>/download/` | Download the PDF as the owning student or assigned supervisor | PDF attachment · `404` foreign report |

## Implemented — dashboards and risk

| Method & path | Purpose | Response data |
|---|---|---|
| `GET /api/student/hours-chart/?weeks=8` | Approved and pending hours by week | `{labels, approved, pending}` |
| `GET /api/supervisor/summary/` | Dashboard totals for the supervisor's students | `{students, pending_enrollments, pending_logs, pending_reports, at_risk, critical}` |
| `GET /api/supervisor/risk-summary/` | Counts by risk status | `{labels, counts}` |
| `GET /api/supervisor/students/?q=&risk=&enrollment=&sort=&page=` | Search by name or student number, filter, sort, and paginate | `{students: [...]}` + `meta` · `422` invalid filter |
| `GET /api/supervisor/students/<id>/` | Student profile, progress, and risk | `{student, progress, risk}` · `404` foreign student |
| `GET /api/supervisor/students/<id>/hours-chart/?weeks=8` | Student's weekly hours | `{labels, approved, pending}` · `404` foreign student |

Risk statuses are `ON_TRACK`, `AT_RISK`, and `CRITICAL`. Risk includes `behind_pct`, `missed_days`, `overdue_reports`, and `reasons`. The table accepts `name`, `-name`, `progress`, or `-progress` for `sort`.

## Implemented — exports

| Method & path | Access | Attachment |
|---|---|---|
| `GET /supervisor/export/students.csv` | Supervisor's assigned roster | `students.csv` with hours, progress, and risk |
| `GET /supervisor/export/students/<id>/logs.csv` | Assigned supervisor | `logs.csv` with timestamps, status, summaries, and remarks |
| `GET /supervisor/students/<id>/summary.pdf` | Assigned supervisor | `summary.pdf` with profile, progress, approved logs, and weekly report status |
| `GET /student/summary.pdf` | Signed-in student's own OJT record | `summary.pdf` |

CSV attachments include a UTF-8 BOM and neutralize formula-like cell prefixes. Foreign student IDs return `404` and wrong-role requests return `403`. Successful downloads are audited as `EXPORT_CSV` or `EXPORT_PDF`.
