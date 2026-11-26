# PRD — OJT Manager (Automated Internship & Capstone Tracking System)

> **Course:** ICT 07 – Web Design and Development (4BSCS) · **Theme:** Option C
> **Stack:** Django 4.2 · MySQL · Bootstrap 5 · Vanilla JS (ES6+, `fetch`) · Chart.js
> **Audience of this file:** the AI coding agent and the project team. It defines **what** to build. `ARCHITECTURE.md` defines **how**. If the two ever disagree, stop and ask the human.

---

## 1. Product Summary

OJT Manager is a centralized web portal where student trainees record on-the-job-training (OJT) hours with a clock-in/clock-out button, write a task summary every day, upload weekly PDF reports, and watch a live progress bar toward **300 required hours**. Supervisors (Faculty Advisor / Industry Mentor, combined into one role) review and approve each day's hours, grade weekly reports, and monitor which students are falling behind through an AJAX-filtered risk table.

### 1.1 Goals
1. Replace paper DTRs and emailed reports with a single, auditable system.
2. Make hour totals trustworthy: server-side timestamps, supervisor approval, and ORM-calculated aggregates.
3. Surface at-risk students early using an objective, explainable risk rule.
4. Satisfy every mandatory item in the ICT 07 specification and rubric (see §9), plus **two extra-credit features**.

### 1.2 Non-Goals (explicitly out of scope)
- Email/SMS notifications, WebSockets/SSE (not chosen for extra credit).
- Docker, Celery, Redis, cloud deployment. Local deployment only.
- Multiple supervisors per student, multiple placements per student, admin/coordinator role.
- Holiday calendars, shift schedules, overtime rules, geolocation/IP-based clock-in checks.
- Supervisor self-registration (supervisors are created in Django admin).
- Social login, password reset by email (admin resets passwords).
- DRF, React/Vue, jQuery, or any frontend build step.

---

## 2. Users & Roles

| Role | How the account is created | Can do |
|---|---|---|
| **Student** (`STUDENT`) | Self-registers at `/accounts/register/` | Clock in/out, write task summaries, view own logs, upload weekly PDF reports, view feedback/progress/risk, download own PDF summary |
| **Supervisor** (`SUPERVISOR`) | Created by a superuser in Django admin (role + profile) | Enroll students (set OJT dates), approve/reject daily logs, grade weekly reports, view risk dashboard for **their own students only**, export CSV/PDF |
| **Superuser** (Django) | `createsuperuser` | Django admin only (create supervisors, read audit log). Has **no** access to student/supervisor app pages unless it also has a role |

**Relationship:** each student has exactly **one** supervisor, chosen by the student at registration. A supervisor can have many students.

---

## 3. Core Workflows

### 3.1 Registration → Enrollment
1. Student registers (selects supervisor from a dropdown of active supervisors, enters host company).
2. Account is created with `enrollment_status = PENDING`. Student can log in but sees a "Waiting for supervisor approval" page. They **cannot** clock in or upload reports.
3. Supervisor sees the pending student, sets **start date** and **end date**, and activates → `ACTIVE`.
4. Student can now clock in on any date within `[start_date, end_date]`.

### 3.2 Daily Hours Cycle
```
Student: Clock In ──► log OPEN ──► Clock Out (+ task summary required) ──► PENDING
                         │                                                   │
                         └─ forgot? auto-close at 8:00 PM ─► PENDING          ├─ Supervisor Approve ─► APPROVED (counts toward 300h)
                            (auto_closed = true, flagged)                    └─ Supervisor Reject (remarks) ─► REJECTED
                                                                                   │
                                                                 Student edits summary ─► PENDING (re-review)
```

### 3.3 Weekly Report Cycle
```
Student uploads PDF for Week N ─► SUBMITTED ─► Supervisor grades:
     PASSED  (final)
     REVISE  (+feedback) ─► student re-uploads ─► SUBMITTED
     FAILED  (+feedback)   (final unless supervisor re-grades)
```

---

## 4. Business Rules

| ID | Rule |
|---|---|
| **BR-01** | Required OJT hours = **300**, fixed for all students (setting `OJT_REQUIRED_HOURS`). |
| **BR-02** | Only **APPROVED** logs count toward progress. Progress % = `approved_hours / 300 × 100`, capped at 100. |
| **BR-03** | **All timestamps are server-generated.** Clients never send clock-in/clock-out times (the only exception: supervisor confirming the final clock-out of an auto-closed log). |
| **BR-04** | One `DailyLog` per student per calendar date (`Asia/Manila`). A second clock-in on the same date returns `409`. |
| **BR-05** | Clock-in requires `enrollment_status = ACTIVE` and today ∈ `[start_date, end_date]`. |
| **BR-06** | Clock-out requires a `task_summary` of **10–2000 characters**. |
| **BR-07** | **Auto-close:** any log still `OPEN` after **20:00** local time (or from a previous date) is closed automatically with `clock_out = log_date 20:00` (or `= clock_in` if clocked in after 20:00), `status = PENDING`, `auto_closed = true`. |
| **BR-08** | Approving an `auto_closed` log **requires** the supervisor to submit a confirmed `clock_out` time (pre-filled with the provisional value; must be ≥ `clock_in` and on the same date). |
| **BR-09** | A log cannot be approved if `task_summary` is empty. Supervisor must reject with remarks instead. |
| **BR-10** | Rejection requires remarks (≥ 5 chars). Student may then edit the summary; the log returns to `PENDING`. Students may also edit the summary of an `auto_closed` log while it is `PENDING`. `APPROVED` logs are immutable to students. |
| **BR-11** | Week N covers `[start + 7(N−1), start + 7N − 1]`. Total weeks = `ceil(((end − start).days + 1) / 7)`. A report for week N may be uploaded once the week has started. |
| **BR-12** | Report for week N is **due** `REPORT_GRACE_DAYS = 2` days after the week ends; after that it is **overdue** if missing. |
| **BR-13** | One report per student per week. Re-upload is allowed **only** when status is `REVISE`. The old file is deleted from storage on re-upload. |
| **BR-14** | Report files: **PDF only, ≤ 5 MB**, validated by extension, size, real MIME/magic bytes, and structural parse (see FR-W2). Stored outside any public path with a randomized filename. |
| **BR-15** | Supervisors may only see and act on their **own** students' data. Cross-supervisor access to an object returns `404`. |
| **BR-16** | Weekly report grading verdicts: `PASSED`, `REVISE`, `FAILED`. Feedback is required (≥ 5 chars) for `REVISE` and `FAILED`, optional for `PASSED`. A supervisor may re-grade at any time. |
| **BR-17** | Risk status is **computed, never stored** (see §6). |
| **BR-18** | Supervisor may change a student's start/end dates only if no existing log date falls outside the new range. |

---

## 5. Functional Requirements

Priority: **M** = must (rubric/security), **S** = should, **X** = extra credit.

### 5.1 Authentication & Access Control
| ID | Pri | Requirement |
|---|---|---|
| FR-A1 | M | Student registration form: username, first/last name, email (unique), student number (unique), program, host company, supervisor (select), password + confirm. Dual-layer validation. |
| FR-A2 | M | Login/logout. Generic failure message ("Invalid username or password"). After login, redirect by role (`/student/dashboard/` or `/supervisor/dashboard/`). `next` parameter must be validated with `url_has_allowed_host_and_scheme`. |
| FR-A3 | M | Supervisors are created only through Django admin (user with `role=SUPERVISOR` + `SupervisorProfile` inline). |
| FR-A4 | M | Password rules via Django validators (min 8, not common, not entirely numeric, not similar to username). Hashing: PBKDF2-SHA256 (Django default). |
| FR-A5 | M | Custom RBAC middleware: unauthenticated → **redirect** to login (pages) / `401` JSON with `login_url` (API). Wrong role → **HTTP 403** (custom 403 page / JSON). |
| FR-A6 | S | Session expires after 2 hours of inactivity; logout is POST-only. |

### 5.2 Enrollment (Supervisor)
| ID | Pri | Requirement |
|---|---|---|
| FR-E1 | M | Supervisor dashboard shows a "Pending enrollment" count; the students table can filter `enrollment = PENDING`. |
| FR-E2 | M | Enroll action (modal): start date, end date (`end > start`, at least 7 days) → status `ACTIVE`. Via `fetch`. |
| FR-E3 | M | Pending students see a waiting page; clock/upload endpoints return `403` with code `not_enrolled`. |
| FR-E4 | S | Supervisor can edit dates later, subject to BR-18. |

### 5.3 Time Tracking (Student)
| ID | Pri | Requirement |
|---|---|---|
| FR-T1 | M | **Clock In** button → `POST` via `fetch`, no page reload. Creates an `OPEN` log (BR-03, 04, 05). |
| FR-T2 | M | **Clock Out** opens a modal with a required task-summary textarea (live character counter, 10–2000). `POST` via `fetch`; sets `PENDING`. |
| FR-T3 | M | Clock widget shows current state (Not clocked in / Clocked in since HH:MM with a running timer / Awaiting review). State comes from the server (`GET /api/student/clock/status/`) on load; the timer is a client-side display only. |
| FR-T4 | M | "My Logs" page: paginated table (date, in, out, duration, status badge, supervisor remarks), filter by status, inline edit of summary where BR-10 allows. Durations are **ORM-annotated**, not stored. |
| FR-T5 | M | Auto-close (BR-07) runs lazily on relevant requests **and** via `python manage.py auto_close_logs`. Auto-closed logs show a visible "Auto-closed" badge to both roles. |

### 5.4 Log Review (Supervisor)
| ID | Pri | Requirement |
|---|---|---|
| FR-R1 | M | Review queue: table of `PENDING` logs for own students; filter by student and date range; shows summary, duration, auto-closed flag. Loaded and refreshed via `fetch`. |
| FR-R2 | M | **Approve** (modal; optional remarks; confirmed clock-out field for auto-closed logs per BR-08). Row disappears from queue without reload; toast confirms. |
| FR-R3 | M | **Reject** (modal; remarks required). |
| FR-R4 | S | Student detail page lists all of that student's logs with status filter. |

### 5.5 Weekly Reports
| ID | Pri | Requirement |
|---|---|---|
| FR-W1 | M | Student "Reports" page: grid/table of all weeks (1…total) with status: Not submitted / Submitted / Passed / Revise / Failed / Overdue, due date, feedback. |
| FR-W2 | M | **Upload validation pipeline** (server-side, in order): (1) extension `.pdf`; (2) size ≤ 5 MB; (3) magic bytes `%PDF-` and detected MIME `application/pdf` (never trust the browser's `Content-Type`); (4) parses with `pypdf`, ≥ 1 page, not encrypted; (5) week number valid and allowed (BR-11, BR-13). Failures return `422` with field errors. Client-side checks (extension, size) give instant feedback first. |
| FR-W3 | M | Upload via `fetch` + `FormData` with CSRF header; row updates in place on success. |
| FR-W4 | M | Supervisor "Reports" page: filter by status/student, download (permission-checked view, `Content-Disposition: attachment`), grade via modal (BR-16). |
| FR-W5 | M | Files served only through `GET /reports/<id>/download/`, allowed for the owning student and their supervisor. |

### 5.6 Dashboards, Progress & Risk
| ID | Pri | Requirement |
|---|---|---|
| FR-D1 | M | **Student dashboard:** live progress bar (approved/300 as %), cards (approved h, pending h, remaining h, days left, risk badge), Chart.js **weekly hours bar chart** (approved vs pending) fed by `GET /api/student/hours-chart/`, recent logs, report checklist. |
| FR-D2 | M | **Supervisor dashboard:** cards (students, pending logs, pending reports, at-risk + critical), Chart.js **risk distribution doughnut** (`GET /api/supervisor/risk-summary/`), and the **AJAX student table**. |
| FR-D3 | M | **Student table** (AJAX): columns — name, student no., company, approved hours, progress bar, missed days (7d), overdue reports, risk badge. Controls — debounced search (name/student no.), risk filter (All / On Track / At Risk / Critical), sort by progress or name, pagination. No full page reloads. |
| FR-D4 | M | Risk is shown with colour **and** text (accessibility): On Track = green, At Risk = amber, Critical = red. |
| FR-D5 | S | Student detail page for supervisors: profile, progress, risk breakdown (which rule triggered), weekly chart, logs, reports. |

### 5.7 Extra Credit (target +10)
| ID | Pri | Requirement |
|---|---|---|
| FR-X1 | X | **Reporting engine.** Supervisor: `students.csv` (all own students' progress), `students/<id>/logs.csv`, `students/<id>/summary.pdf`. Student: own `summary.pdf`. PDF via **ReportLab**; CSV via `csv` module with formula-injection protection (cells starting with `= + - @` are prefixed with `'`). Exports are scoped by BR-15 and audit-logged. |
| FR-X2 | X | **Rate limiting + audit logging middleware.** Rate limits: login/register `POST` 5/min per IP; `/api/` 60/min per user (IP if anonymous); exceeding returns `429` + `Retry-After`. Audit table records sensitive actions with actor, IP, timestamp, target, details (§5.8). |

### 5.8 Audit Log — events recorded
`LOGIN_SUCCESS`, `LOGIN_FAILED` (attempted username in details), `LOGOUT`, `ENROLLMENT_APPROVED`, `ENROLLMENT_DATES_CHANGED`, `LOG_APPROVED`, `LOG_REJECTED`, `LOG_TIME_CONFIRMED`, `REPORT_GRADED`, `REPORT_DOWNLOADED`, `EXPORT_CSV`, `EXPORT_PDF`, `ACCESS_DENIED` (403), `RATE_LIMITED`.
Viewable read-only in Django admin. Never editable or deletable from the UI.

---

## 6. Risk Status Specification

Computed by `risk.compute_risk(student, today)` and returned as a `RiskResult(status, behind_pct, missed_days, overdue_reports, reasons[])`.

**Inputs**
- `credited_hours` = approved + pending hours (excludes rejected and still-open). *Pace uses credited hours so that a slow supervisor review does not make a student look late.* The **progress bar** still uses approved hours only (BR-02).
- `weekdays_total` = Mon–Fri days in `[start, end]`.
- `weekdays_elapsed` = Mon–Fri days in `[start, min(yesterday, end)]`.
- `expected_hours = 300 × weekdays_elapsed / weekdays_total` (0 if elapsed is 0).
- `behind_pct = max(0, (expected_hours − credited_hours) / expected_hours × 100)` (0 if expected is 0).
- `missed_days` = weekdays in `[today−7, today−1]` ∩ `[start, end]` with **no** `DailyLog` row.
- `overdue_reports` = weeks N ≤ total weeks whose due date < today and that have **no** `WeeklyReport` row.

**Thresholds** (settings `RISK_THRESHOLDS`)

| Status | Condition (any one is enough) |
|---|---|
| **CRITICAL** | `behind_pct > 25` **or** `missed_days ≥ 4` **or** `overdue_reports ≥ 2` |
| **AT_RISK** | `behind_pct > 10` **or** `missed_days ≥ 2` **or** `overdue_reports ≥ 1` |
| **ON_TRACK** | otherwise |

Edge cases: `PENDING` enrollment, or today before `start_date` → `ON_TRACK`, no reasons. Student with approved ≥ 300 → `ON_TRACK` (completed). Supervisor UI shows the `reasons` list (e.g., "18% behind expected pace", "3 missed days in last 7") in a tooltip/detail.

---

## 7. Screens (server-rendered templates + JS)

| Screen | URL | Role |
|---|---|---|
| Login / Register | `/accounts/login/`, `/accounts/register/` | public |
| Awaiting approval | `/student/pending/` | student (PENDING) |
| Student dashboard | `/student/dashboard/` | student |
| My logs | `/student/logs/` | student |
| My reports | `/student/reports/` | student |
| Supervisor dashboard | `/supervisor/dashboard/` | supervisor |
| Students (AJAX table) | `/supervisor/students/` | supervisor |
| Student detail | `/supervisor/students/<id>/` | supervisor |
| Review queue | `/supervisor/logs/` | supervisor |
| Reports grading | `/supervisor/reports/` | supervisor |
| Error pages | 403, 404, 429, 500 | all |

**UI requirements:** Bootstrap 5 grid; verified at **1200 px, 768 px, 375 px with no horizontal scrollbar**; sidebar becomes an **Offcanvas** on mobile; tables are wrapped in `.table-responsive` (or collapse to cards < 576 px); Bootstrap **Modals** for clock-out/approve/reject/grade/enroll; **Toasts** for all async feedback; **Cards** for stats; custom CSS variables in `static/css/app.css`; visible focus states; form errors tied to inputs with `aria-describedby`; status never conveyed by colour alone.

---

## 8. Non-Functional Requirements

| Area | Requirement |
|---|---|
| **Security** | CSRF on every POST/PUT/PATCH/DELETE including `fetch`; all output auto-escaped, no `|safe`/`mark_safe` on user data, no `innerHTML` with unescaped data; PBKDF2 hashing; ORM only (no raw SQL); `.env` for secrets; private file storage; secure cookies; `403` on role violation (see `ARCHITECTURE.md` §12). |
| **Data integrity** | 3NF schema; FK constraints; DB-level `UNIQUE` and `CHECK` constraints; indexes on filter/sort columns. |
| **Performance** | Supervisor table and dashboards use annotated/aggregated queries, no N+1 (verify with `assertNumQueries`). List endpoints paginated (default 10, max 50). Target < 500 ms for local list endpoints with ~50 students / 5,000 logs. |
| **Reliability** | Auto-close is idempotent. All state transitions validated server-side in one place (services layer). |
| **Time** | `TIME_ZONE = "Asia/Manila"`, `USE_TZ = True`. |
| **Maintainability** | Business logic in `services/`, thin views, docstrings on public functions, comments where rules are non-obvious. |
| **Git** | Small commits, conventional messages, feature branches, no secrets/venv/media in history. |
| **Docs** | README with setup, demo credentials, API summary; ERD image in `docs/`. |

---

## 9. Rubric & Spec Compliance Checklist

| Requirement (ICT 07) | Where satisfied |
|---|---|
| 3NF, PK/FK, indexes explicitly declared (30 pts) | `ARCHITECTURE.md` §5; model `Meta.indexes/constraints` |
| ORM only, no string-built SQL | AGENTS.md hard rule; code review grep for `raw(`, `extra(`, `cursor` |
| Custom RBAC middleware, redirect + 403 | FR-A5; `core/middleware/rbac.py` |
| `.env` isolation, `.env.example`, `.gitignore` | `ARCHITECTURE.md` §4, §17 |
| Bootstrap 5 responsive (1200/768/375) (25 pts) | §7 UI requirements |
| ≥ 3 `fetch()` features without reload (20 pts) | Clock in/out, approve/reject, risk-filter table, grade report, enroll, upload, inline edit (7 features) |
| Dual-layer form validation | HTML5 + JS client checks; Django forms/validators server-side |
| Chart.js fed from JSON endpoints | FR-D1, FR-D2 |
| CSRF / XSS / password hashing (15 pts) | `ARCHITECTURE.md` §12 |
| Secure file upload (MIME + size) | FR-W2, BR-14 |
| Automated hour aggregation in ORM | `ARCHITECTURE.md` §6.1 |
| Repo structure, seed data, README (10 pts) | `ARCHITECTURE.md` §3, §16 |
| Extra credit: Reporting engine (+5) | FR-X1 |
| Extra credit: Rate limiting + audit logging (+5) | FR-X2, §5.8 |

---

## 10. Acceptance Criteria (key scenarios)

1. **Given** an unauthenticated visitor, **when** they open `/student/dashboard/`, **then** they are redirected to login with `?next=`.
2. **Given** a logged-in student, **when** they request `/supervisor/dashboard/` or `/api/supervisor/students/`, **then** the response is `403`.
3. **Given** a `PENDING` student, **when** they `POST /api/student/clock/in/`, **then** the response is `403 not_enrolled`.
4. **Given** an `ACTIVE` student with no log today, **when** they clock in, **then** an `OPEN` log exists with a server timestamp; a second clock-in returns `409`.
5. **Given** an `OPEN` log, **when** the student clocks out with a 5-character summary, **then** `422` with a field error; with ≥ 10 characters, the log is `PENDING`.
6. **Given** an `OPEN` log from yesterday, **when** any relevant page/endpoint is hit (or the command runs), **then** it becomes `PENDING`, `auto_closed = true`, `clock_out` = yesterday 20:00.
7. **Given** an auto-closed `PENDING` log, **when** a supervisor approves without a confirmed clock-out, **then** `422`; with a valid one, `APPROVED` and hours count toward progress.
8. **Given** approved logs totaling 150 h, **when** the dashboard loads, **then** the progress bar shows 50%.
9. **Given** a `.exe` renamed to `.pdf`, **when** uploaded as a report, **then** it is rejected with `422` and nothing is stored. A 6 MB PDF is rejected. A valid 1 MB PDF is accepted and stored under a randomized name outside `static/`.
10. **Given** student A's report, **when** student B or an unrelated supervisor requests its download URL, **then** the response is `404`.
11. **Given** a student 30% behind pace, **when** the supervisor filters "Critical", **then** the student appears and the table updates without a page reload.
12. **Given** a `fetch` POST without the CSRF header, **then** the response is `403`.
13. **Given** a 6th login attempt within one minute from one IP, **then** `429` with `Retry-After`, and a `RATE_LIMITED` audit row exists.
14. **Given** a supervisor exports `students.csv`, **then** the file contains only their students, any cell starting with `=` is neutralized, and an `EXPORT_CSV` audit row exists.
15. **Given** a student enters `<script>alert(1)</script>` as a task summary, **then** it displays as inert text everywhere (tables, modals, PDFs, CSV).

---

## 11. Build Order (for the agent)

Complete and commit each phase before starting the next. Each phase ends with passing tests for that phase.

| Phase | Deliverable | Done when |
|---|---|---|
| **0 Scaffold** | Repo structure, venv, `requirements.txt`, `.env.example`, `.gitignore`, settings split by env vars, MySQL connection, base template with Bootstrap | `runserver` works; `check` passes; `.env` is untracked |
| **1 Accounts & RBAC** | Custom `User`, profiles, register/login/logout, admin for supervisors, RBAC middleware, 403/404 pages | Acceptance 1–2 pass |
| **2 Enrollment** | Enrollment states, supervisor enroll modal + API, pending page | Acceptance 3 passes |
| **3 Time tracking** | `DailyLog`, clock in/out APIs, widget, auto-close service + command, student logs page | Acceptance 4–6 pass |
| **4 Review & hours** | Review queue, approve/reject, hour aggregation service, progress API | Acceptance 7–8 pass |
| **5 Reports** | `WeeklyReport`, upload validator, private storage, grading, download view | Acceptance 9–10 pass |
| **6 Dashboards & risk** | Risk service, hours chart, risk summary, AJAX student table, detail page | Acceptance 11 passes |
| **7 Hardening** | CSRF audit, XSS review, secure headers, rate-limit + audit middleware | Acceptance 12–13, 15 pass |
| **8 Exports** | CSV + PDF engine | Acceptance 14 passes |
| **9 Polish** | Responsive QA at 3 widths, seed data, README, ERD image, test run | All acceptance criteria pass; README setup verified on a clean clone |

---

## 12. Assumptions & Open Items

Confirmed by the product owner: roles, daily approval, MySQL, one supervisor per student, 300 fixed hours, supervisors via admin, weekly-report-only milestones, Pass/Revise/Fail grading, forgot-clock-out auto-close, mandatory task summary at clock-out, extra credit selection.

Assumed (change here first if wrong, then update `ARCHITECTURE.md`):
- Auto-close cutoff 20:00 · risk thresholds in §6 · 2-day report grace · 5 MB limit · rate-limit numbers.
- Student chooses supervisor at registration; supervisor sets OJT dates at enrollment.
- Weekends are allowed for clock-in but are not counted in pace or missed-day calculations.
- Cross-supervisor object access returns `404` (not `403`) to avoid leaking existence.
- No Philippine holiday calendar; a holiday counts as a missed weekday (acceptable limitation, documented in README).
