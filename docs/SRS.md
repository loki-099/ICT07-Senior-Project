# SRS — OJT Manager

OJT Manager records internship attendance and reports, tracks approved hours toward the 300-hour requirement, and helps supervisors identify students who need attention. The [PRD](PRD.md) defines requirements and acceptance criteria. The [architecture](ARCHITECTURE.md) and [API reference](API.md) document implementation and interfaces.

## Users and access

Students register with an assigned supervisor. They can view the enrollment status while pending and use their dashboard, time logs, reports, and PDF summary once active. Supervisors manage and review their assigned students. Django administrators manage accounts and can read the audit log. The application enforces role and object scope on the server.

## Functional requirements

| Requirements | Expected behavior |
|---|---|
| FR-A1–A6 · Accounts | Register, sign in, and sign out. Validate account fields, redirect users to their role home, protect role-specific routes, and store password hashes. |
| FR-E1–E4 · Enrollment | Show pending students to the assigned supervisor, activate them with a valid OJT period, and allow date changes that preserve existing log dates. |
| FR-T1–T5 · Time tracking | Use server-generated clock timestamps and one daily record per student. Auto-close stale logs at 20:00 Manila time. Show logs and allow eligible summary edits. |
| FR-R1–R4 · Review and hours | Filter the review queue, approve or reject pending logs, require confirmed time for auto-closed approvals, and count only approved duration toward progress. |
| FR-W1–W5 · Weekly reports | Show the week's deadline and status, validate PDF uploads, allow replacement of reports marked Revise, support grading, and serve files through permission-checked downloads. |
| FR-D1–D5 · Dashboards | Show progress, weekly hours, and report status. Provide computed risk with reasons, an assigned student table with filters and pagination, and a student detail page. |
| FR-X1–X2 · Exports and hardening | Generate permission-checked CSV/PDF attachments, neutralize spreadsheet prefixes, enforce rate limits, and audit authentication and sensitive operations. |

## Data and business rules

- MySQL stores users, role profiles, attendance logs, weekly reports, and audit events. See the [ERD](erd.png) and its [Mermaid source](erd.mmd).
- Daily logs use a local calendar date and timezone-aware timestamps. Progress, durations, due dates, and risk are computed from stored inputs.
- Risk considers weekday pace, missed weekdays, and overdue reports. Pace credits approved and pending closed hours. The progress bar counts approved hours.
- Report PDFs are limited to 5 MB and validated by extension, size, signature, MIME, parseability, and week. Report file paths are randomized under private storage.

## Interfaces and quality

- The browser UI uses responsive Bootstrap layouts, labelled dialogs, visible focus, and risk labels with color. It defaults to light mode and saves the user's light or dark selection in their browser. JavaScript uses the session-backed API for actions that update without a full page reload.
- Mutating API requests use Django CSRF protection. User-controlled text is escaped in browser views and exported as text. Response headers include clickjacking and content-sniffing protections.
- Authentication form submissions and API requests use local fixed-window limits. Audit events capture action, actor where available, time, client IP, and target.
- Supervisor requests for a foreign student record return 404. Wrong-role requests return 403. Unauthenticated API requests return 401 with JSON.

## Verification

The [phase checklist](Phases.md) maps delivery to the PRD acceptance criteria. The Django suite runs against MySQL. Browser checks exercise responsive layout, navigation, modal interactions, and downloads. The [README](../README.md) covers setup, demo data, and limitations.
