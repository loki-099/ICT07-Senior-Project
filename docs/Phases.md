# Phases — OJT Manager Development Plan

Progress tracker derived from `PRD.md` §11 (build order) and `ARCHITECTURE.md`.
Use this as the single basis for development status. Do not start a phase until the previous phase's acceptance criteria pass.

**Status legend:** `[ ]` not started · `[~]` in progress · `[x]` done · `[!]` blocked
**Source of truth:** `PRD.md` = what, `ARCHITECTURE.md` = how. If they conflict, stop and ask.

## Progress overview

| Phase | Deliverable | Acceptance | Status |
|---|---|---|---|
| 0 | Scaffold | `runserver` works; `check` passes; `.env` untracked | `[x]` |
| 1 | Accounts & RBAC | PRD §10 #1–2 | `[x]` |
| 2 | Enrollment | PRD §10 #3 | `[x]` |
| 3 | Time tracking | PRD §10 #4–6 | `[x]` |
| 4 | Review & hours | PRD §10 #7–8 | `[x]` |
| 5 | Reports | PRD §10 #9–10 | `[x]` |
| 6 | Dashboards & risk | PRD §10 #11 | `[ ]` |
| 7 | Hardening | PRD §10 #12–13, #15 | `[ ]` |
| 8 | Exports | PRD §10 #14 | `[ ]` |
| 9 | Polish | All acceptance criteria; clean-clone README | `[ ]` |

---

## Phase 0 — Scaffold

**Goal:** runnable Django skeleton with the mandatory layout and settings, no business logic.

**Tasks**
- [x] `requirements.txt` — `Django>=4.2,<4.3`, `mysqlclient>=2.2`, `python-dotenv>=1.0`, `reportlab>=4.0`, `filetype>=1.2`, `pypdf>=4.0` (no other runtime deps without a note).
- [x] `.env.example` and `.gitignore` per ARCHITECTURE §4.1–4.2.
- [x] `backend/manage.py`; `backend/config/{__init__,settings,urls,wsgi,asgi}.py`.
- [x] `backend/config/settings.py` — `load_dotenv`, env-only secrets, MySQL `utf8mb4`, `TIME_ZONE="Asia/Manila"`, `USE_TZ=True`, auth/session/CSRF settings, static + `PRIVATE_MEDIA_ROOT`, domain constants (`OJT_REQUIRED_HOURS`, `OJT_AUTO_CLOSE_TIME`, `REPORT_GRACE_DAYS`, `RISK_THRESHOLDS`, `RATE_LIMITS`), middleware order (ARCHITECTURE §4.3).
- [x] App skeletons `backend/app/{core,accounts,tracking,reports,audit}/` each with `apps.py` (`name="app.<x>"`, `label="<x>"`), `__init__.py`, `migrations/`, `tests/`; empty `models/urls/admin` placeholders as needed.
- [x] `core/middleware/`, `core/http.py`, `core/utils.py`, `core/context_processors.py` stubs (rate-limit/RBAC added in later phases).
- [x] `templates/base.html`, `templates/base_auth.html`, `templates/partials/` — Bootstrap 5 CDN + SRI, viewport meta, `<meta name="csrf-token">`, sidebar/Offcanvas shell, toast container, `{% block content %}` / `{% block page_js %}`.
- [x] `static/css/app.css` (CSS variables, risk colors); `static/js/common.js` (`apiFetch`, `escapeHtml`, `debounce`, `showToast`, `setFieldErrors`).
- [x] `templates/errors/{403,404,429,500}.html` placeholders.
- [x] Create MySQL DB (`utf8mb4`/`utf8mb4_unicode_ci`); run `migrate`, `check`, `runserver`.
- [x] Docs placeholders `docs/API.md`, `docs/SRS.md`, `docs/erd.mmd` (ERD source).

**Done when:** `python backend/manage.py check` passes, `runserver` serves the base page, and `.env` is untracked.

**Verify:** `python backend/manage.py check` · `python backend/manage.py migrate` · `python backend/manage.py runserver`

---

## Phase 1 — Accounts & RBAC

**Goal:** custom user, profiles, registration/login/logout, role access control.

**Tasks**
- [x] `app/accounts/models.py` — `User(AbstractUser)` with `role` (indexed, nullable for superuser), `email` unique, `is_student`/`is_supervisor`; `SupervisorProfile` (OneToOne, org/position); `StudentProfile` base (OneToOne, `student_number` unique, `program`, `host_company`, `supervisor` FK PROTECT, `enrollment_status` default PENDING).
- [x] Migrations for accounts; `AUTH_USER_MODEL="accounts.User"`.
- [x] `app/accounts/forms.py` — registration form (dual-layer validation, unique email/student number, supervisor select of active supervisors, password confirm).
- [x] `app/accounts/views.py` + `urls.py` — register, login (generic error, role redirect, `next` validated via `url_has_allowed_host_and_scheme`), POST-only logout.
- [x] `app/accounts/admin.py` — supervisor creation with `SupervisorProfile` inline; user read/search fields.
- [x] `app/accounts/signals.py` — not needed; profiles are created in the registration service and admin inlines.
- [x] `app/core/middleware/rbac.py` — `RoleAccessMiddleware` per ARCHITECTURE §7.1 (public prefixes, page redirect vs API 401, wrong role 403).
- [x] `templates/accounts/{login,register}.html`; role-aware navbar/sidebar partials.
- [x] `static/js/auth.js` — client-side register validation.
- [x] `templates/errors/403.html`, `404.html` finalized.
- [x] Tests: anonymous page → 302 with `?next=`, API → 401; student→supervisor and supervisor→student → 403.

**Done when:** PRD §10 #1–2 pass.

**Verify:** `python backend/manage.py test app.accounts`

---

## Phase 2 — Enrollment

**Goal:** supervisor activates pending students with an OJT date range.

**Tasks**
- [x] `app/accounts/models.py` — add `start_date`/`end_date` (nullable) and constraints: `end_date > start_date`, ACTIVE requires both dates; index `(supervisor, enrollment_status)`.
- [x] `app/tracking/models.py` — `DailyLog` brought forward from Phase 3 so BR-18 is enforceable/testable now.
- [x] `app/tracking/services/enrollment.py` — `enroll()` (end > start, ≥ 7 days, own student), `update_dates()` enforcing BR-18.
- [x] `app/tracking/api_supervisor.py` — `POST /api/supervisor/students/<id>/enroll/`, `PATCH .../dates/` (thin views → service).
- [x] `templates/student/pending.html` + redirect for PENDING students away from other `/student/*` pages.
- [x] `app/core` decorator `require_active_enrollment` (API → `403 not_enrolled`); temporary clock-in/report stubs return `501 not_implemented` for ACTIVE students.
- [x] Supervisor students page skeleton + enroll modal in `static/js/supervisor_dashboard.js`.
- [x] Tests: pending student cannot clock/upload; enroll validation; BR-18 date edits; acceptance #3.

**Done when:** PRD §10 #3 passes.

**Verify:** `python backend/manage.py test app.tracking.tests.test_enrollment`

---

## Phase 3 — Time tracking

**Goal:** clock-in/out with server timestamps, auto-close, and student logs.

**Tasks**
- [x] `app/tracking/models.py` — `DailyLog` fields + `UniqueConstraint(student, log_date)`, `clock_out >= clock_in`, `OPEN` may be null; indexes `(student,status)`, `(status,log_date)`, `(log_date)`; no stored duration. (Model created in Phase 2.)
- [x] `app/tracking/services/autoclose.py` — idempotent `close_stale_logs()` per BR-07 (20:00 cutoff, `max(cutoff, clock_in)`), `select_for_update`.
- [x] `app/tracking/management/commands/auto_close_logs.py`.
- [x] `app/tracking/services/clock.py` — `clock_in()`/`clock_out()` atomic, call auto-close first, enforce BR-04/05/06, typed `DomainError`, `IntegrityError`→409.
- [x] `app/tracking/services/review.py` — partial: `is_editable()` + `student_edit_summary()` for BR-10 (approve/reject remain Phase 4).
- [x] `app/tracking/api_student.py` — `GET /api/student/clock/status/`, `POST .../clock/in/`, `POST .../clock/out/`, `GET /api/student/logs/`, `PATCH .../logs/<id>/` (BR-10).
- [x] `templates/student/dashboard.html` + `logs.html`; `static/js/student_dashboard.js` (clock widget, timer, modal, live counter), `static/js/student_logs.js` (filter/pagination/inline edit).
- [x] Lazy auto-close calls on clock status/in APIs, student dashboard/log views.
- [x] Tests: clock-in, duplicate 409, outside period 403, summary length, auto-close edge cases + idempotency; acceptance #4–6.

**Done when:** PRD §10 #4–6 pass.

**Verify:** `python backend/manage.py test app.tracking.tests.test_clock app.tracking.tests.test_autoclose`

---

## Phase 4 — Review & hours

**Goal:** supervisor approve/reject with a strict state machine, and ORM hour aggregation.

**Tasks**
- [x] `app/tracking/services/review.py` — add `approve()` (BR-08/09), `reject()` (remarks ≥ 5); `student_edit_summary()` already landed in Phase 3; all transitions per ARCHITECTURE §6.4; invalid → `409`.
- [x] `app/tracking/services/hours.py` — `hours_summary()` and `weekly_hours()` via `ExpressionWrapper`/`Sum(filter=...)`, no stored durations; progress capped at 100 (BR-02).
- [x] `app/tracking/api_supervisor.py` — `GET /api/supervisor/logs/`, `POST .../logs/<id>/approve/`, `POST .../logs/<id>/reject/`.
- [x] `app/tracking/api_student.py` — `GET /api/student/progress/`.
- [x] `templates/supervisor/review.html` + `static/js/supervisor_review.js` (queue, approve/reject modals, confirmed clock-out for auto-closed, remove row on success).
- [x] `templates/student/dashboard.html` + `static/js/student_dashboard.js` — minimal progress card (bar, approved/pending/remaining, days left); chart/risk deferred to Phase 6.
- [x] Supervisor dashboard pending-review card, `/supervisor/logs/` page route, and sidebar link.
- [x] Tests: state machine incl. invalid transitions; auto-closed approval requires clock_out; empty-summary approval blocked; hours mixed statuses + percent capping; acceptance #7–8.

**Done when:** PRD §10 #7–8 pass.

**Verify:** `python backend/manage.py test app.tracking.tests.test_review app.tracking.tests.test_hours`

---

## Phase 5 — Reports

**Goal:** secure weekly PDF upload, private storage, grading, and permission-checked download.

**Tasks**
- [x] `app/reports/models.py` — `WeeklyReport` + unique `(student, week_number)`, `week_number >= 1`, indexes.
- [x] `app/reports/storage.py` — `PrivateFileSystemStorage` (`PRIVATE_MEDIA_ROOT`, no `base_url`); `report_upload_path()` → `reports/<student_id>/week-<n>-<uuid4hex>.pdf`.
- [x] `app/reports/validators.py` — ordered pipeline: extension → ≤5 MB → magic bytes + `filetype` MIME → `pypdf` parse (≥1 page, not encrypted) → week validity (FR-W2/BR-14).
- [x] `app/reports/api_student.py` — `GET /api/student/reports/`, `POST /api/student/reports/` (multipart; re-upload only when REVISE; delete old file via `transaction.on_commit`).
- [x] `app/reports/api_supervisor.py` — `GET /api/supervisor/reports/`, `POST .../reports/<id>/grade/` (BR-16).
- [x] `app/reports/views.py` — `GET /reports/<id>/download/` owner-or-supervisor check (foreign → 404), `as_attachment`, `nosniff`, audit event.
- [x] `templates/student/reports.html` + `static/js/student_reports.js` (week grid, client checks, FormData POST, in-place row update).
- [x] `templates/supervisor/reports.html` + `static/js/supervisor_reports.js` (filter, download, grade modal).
- [x] Tests: valid PDF accepted; renamed `.exe` → 422; 6 MB → 422; corrupt/encrypted → 422; wrong week; re-upload rules; random filename under `private_media`; download permissions; acceptance #9–10.

**Done when:** PRD §10 #9–10 pass.

**Verify:** `python backend/manage.py test app.reports`

---

## Phase 6 — Dashboards & risk

**Goal:** computed risk, Chart.js data, and the AJAX supervisor student table.

**Tasks**
- [x] `app/tracking/services/risk.py` — `RiskResult` + `compute_risk()` exactly per PRD §6 (credited hours = approved+pending; weekday pace; missed days; overdue reports; thresholds; edge cases); accept pre-fetched `logged_dates`/`report_weeks` to avoid queries.
- [x] `app/tracking/api_student.py` — `GET /api/student/hours-chart/`.
- [x] `app/tracking/api_supervisor.py` — `GET /api/supervisor/summary/`, `GET .../risk-summary/`, `GET .../students/` (search/risk filter/sort/pagination, one annotated query, no N+1), `GET .../students/<id>/`, `GET .../students/<id>/hours-chart/`.
- [x] Student dashboard: progress bar, stat cards, recent logs, report checklist; `student_dashboard.js` chart.
- [x] Supervisor dashboard: cards, doughnut, AJAX table; `supervisor_dashboard.js` (debounced search, risk filter, sort, pagination).
- [x] `templates/supervisor/student_detail.html` + `static/js/supervisor_student_detail.js` (profile, progress, risk reasons, chart, logs).
- [x] Tests: risk boundary table (10/25 %, 2/4 days, 1/2 reports), not-started, completed; `assertNumQueries` constant w.r.t. student count; acceptance #11.

**Done when:** PRD §10 #11 passes.

**Verify:** `python backend/manage.py test app.tracking.tests.test_risk`

---

## Phase 7 — Hardening

**Goal:** rate limiting, audit logging, and a security pass.

**Tasks**
- [x] `app/audit/models.py` — `AuditLog` (actor SET_NULL, action choices, target, IP, JSON details, timestamp, indexes); admin read-only (no add/change/delete).
- [x] `app/audit/recorder.py` — `record()` never raises; `app/audit/signals.py` — login success/logout/failed (no passwords); `app/audit/middleware.py` — `request.client_ip`, write `request.audit_event` on status < 400.
- [x] `app/core/middleware/ratelimit.py` — fixed-window cache counters (`auth` 5/60s per IP, `api` 60/60s per user/IP), `429` + `Retry-After`, `RATE_LIMITED` audit only on first exceed.
- [x] Wire audit events for approve/reject/grade/enroll/dates/download; `ACCESS_DENIED` from RBAC.
- [x] CSRF audit (no `@csrf_exempt`; all non-GET `fetch` sends header); XSS audit (no `|safe`/`mark_safe`; escape `innerHTML`); secure headers (`X_FRAME_OPTIONS`, `nosniff`, cookies).
- [x] `templates/errors/429.html`.
- [x] Tests: 6th login → 429 with `Retry-After`; no-CSRF POST → 403; XSS payload escaped; PBKDF2 hashes; grep test for `raw(`/`extra(`; audit rows with IP; acceptance #12–13 and the web portion of #15.

The Phase 7 browser check verified that task summaries render as inert text in tables and modals. Phase 8 verified the PDF and CSV portion of acceptance #15 and export audit hooks.

**Done when:** PRD §10 #12–13, #15 pass.

**Verify:** `python backend/manage.py test app.audit app.core.tests.test_ratelimit`

---

## Phase 8 — Exports

**Goal:** scoped CSV and PDF exports with audit logging.

**Tasks**
- [x] `app/reports/exports/csv_export.py` — `safe_cell()` formula neutralization (`= + - @ \t \r` → `'` prefix); `students.csv`, `logs.csv` columns; UTF-8 BOM; attachment response.
- [x] `app/reports/exports/pdf_export.py` — ReportLab `SimpleDocTemplate` + `Table`; header, progress/risk, approved logs, report status; all text escaped.
- [x] `app/reports/views.py` + `urls.py` — `/supervisor/export/students.csv`, `/supervisor/export/students/<id>/logs.csv`, `/supervisor/students/<id>/summary.pdf`, `/student/summary.pdf`; BR-15 scoping + `EXPORT_CSV`/`EXPORT_PDF` audit.
- [x] Tests: CSV only own students + formula neutralization; PDF returns `%PDF` bytes; export audit rows; task summaries render as inert text in PDF and CSV; acceptance #14 and the export portion of #15.

**Done when:** PRD §10 #14 passes.

**Verify:** `python backend/manage.py test app.reports.tests.test_exports`

---

## Phase 9 — Polish

**Goal:** responsive QA, demo data, documentation, full suite green.

**Tasks**
- [x] Responsive QA at **1200 / 768 / 375 px** — no horizontal scroll, Offcanvas sidebar, `.table-responsive`/cards, tap targets ≥ 44 px.
- [x] Accessibility pass — risk shown by colour + text, focus states, `aria-describedby`/`aria-live`, modal labels.
- [x] `app/tracking/management/commands/seed_demo.py` — idempotent, refuses `DEBUG=False`; 2 supervisors, 8+2 students across pending/on-track/at-risk/critical/completed, mixed logs, reports in all statuses; demo password `Demo@12345` (hashed).
- [x] `database_seed.sql` via `mysqldump` (PBKDF2 hashes only).
- [x] `README.md` — setup, env vars, demo credentials, tests, API summary link, limitations.
- [x] Render `docs/erd.mmd` → `docs/erd.png`; finalize `docs/API.md` and `docs/SRS.md`.
- [x] Full test suite + clean-clone setup verification.

Verified the student and supervisor screens in Edge at 1200, 768, and 375 px. Both README setup paths worked from a fresh source copy and virtual environment on a disposable MySQL schema. All 166 tests passed in that environment.

**Done when:** all PRD §10 acceptance criteria pass and README setup works on a clean clone.

**Verify:** `python backend/manage.py test` · `python backend/manage.py seed_demo`

---

## Cross-phase rules

- Every status transition goes through `app/tracking/services/`; views stay thin, templates never query.
- Derived values (duration, totals, progress %, risk, due dates) are computed, never stored.
- Cite `BR-xx` / `FR-xx` in comments when implementing a rule.
- Do not advance a phase until its acceptance tests pass; commit each phase before starting the next.
