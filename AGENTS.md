# AGENTS.md — OJT Manager

Django 4.2 + MySQL 8 OJT/internship tracker.

## Project status

- Phases 0–9 are complete. The app supports accounts, enrollment, time tracking and review, private weekly PDF reports and grading, dashboards with computed risk, rate limits, audit logging, and scoped CSV and PDF exports.
- `README.md` documents local setup, demo credentials, and both demo data paths. `seed_demo` requires `DEBUG=True` and restores missing demo PDF files.

## Source of truth

- `docs/PRD.md` = **what** to build (rules, workflows, acceptance criteria, build order §11).
- `docs/ARCHITECTURE.md` = **how** to build (layout, models, services, API, security, conventions).
- If the PRD and architecture conflict, **stop and ask** (PRD line 5).
- Use `docs/Phases.md` for progress and verification commands, and `docs/API.md` for implemented endpoints.
- Use `docs/DESIGN.md` for the visual system. Light is the default, and the navbar lets users switch between light and dark.

## Non-negotiable layout

- Code lives under `backend/` (`backend/manage.py`). Apps under `backend/app/` are imported as `app.accounts`, `app.tracking`, `app.reports`, `app.audit`, `app.core`; each `AppConfig` sets `name = "app.<x>"`, `label = "<x>"`.
- Root `templates/` and `static/` are shared; `private_media/` holds uploads and is **not** publicly served.
- Follow the file tree in ARCHITECTURE §3 exactly (e.g. `tracking/services/`, `views_student.py`, `api_supervisor.py`).

## Commands

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env   # first-time setup only, then fill in local credentials
python backend/manage.py migrate
python backend/manage.py runserver
python backend/manage.py test                  # full suite (custom runner defaults discovery to app.*)
python backend/manage.py test app.accounts     # single app/module
python backend/manage.py test app.tracking.tests.test_risk
python backend/manage.py test app.audit app.core.tests.test_ratelimit
python backend/manage.py test app.reports.tests.test_exports
python backend/manage.py auto_close_logs       # idempotent; also runs lazily on requests
python backend/manage.py seed_demo             # local demo accounts, logs, and PDFs
```

Run commands from the repository root with the virtual environment active, or use `& .\venv\Scripts\python.exe` in place of `python` on Windows. The default development URL is `http://127.0.0.1:8000/`.

Tests use Django `TestCase` against **MySQL**. The database user needs permission to create the test database (`test_ojt_manager` with the example settings). `app.core.test_runner.ProjectDiscoverRunner` handles repo-root test discovery.

## Hard constraints (rubric / security)

- **Stack only:** Django 4.2 (no DRF), MySQL 8, Bootstrap 5.3, Bootstrap Icons, Chart.js 4 via CDN, and vanilla ES modules. No React/Vue/jQuery, no frontend build step, no Docker/Celery/Redis. Extra runtime dependencies need an explicit note.
- **ORM only:** never `.raw()`, `.extra()`, or `cursor.execute` with string-built SQL.
- **CSRF:** never `@csrf_exempt`; every non-GET `fetch` sends `X-CSRFToken` (token read from `<meta name="csrf-token">`, cookie is HttpOnly).
- **XSS:** no `|safe`/`mark_safe`/`{% autoescape off %}` on user data; escape every interpolated value in `innerHTML` (`escapeHtml` in `common.js`); never inject server data into inline handlers.
- **Timestamps are server-generated** (BR-03) — clients never send clock-in/out times, except a supervisor confirming an auto-closed clock-out.
- Business logic lives in `services/`; views are thin; templates never query. Derived values (duration, totals, progress, risk, due dates) are **computed, never stored**.
- Cross-supervisor object access returns **404**, not 403 (BR-15). Wrong-role requests return 403; unauthenticated pages redirect, API returns 401 JSON.

## Frontend conventions

- Use Bootstrap grids, Offcanvas, modals, and responsive tables. Shared styles live in `static/css/app.css`. The shared shell loads General Sans, DM Sans, and JetBrains Mono.
- Use Bootstrap Icons alongside text labels or give icon-only controls accessible names. Pair risk colors with text labels.
- Define theme colors with shared CSS custom properties so Bootstrap components and charts can switch together. The browser stores the theme preference locally.
- On student logs, supervisor review, and supervisor student detail, **View full summary** opens the shared scrollable modal. Render summaries as escaped text, populate the modal with `textContent`, and preserve line breaks.
- Use `apiFetch` from `static/js/common.js` for AJAX. Verify UI changes in a browser at desktop and mobile widths, including the relevant click and keyboard flows.

## Gotchas

- `TIME_ZONE = "Asia/Manila"`, `USE_TZ = True`. On MySQL **do not** use `__date`/`TruncDate` on `DateTimeField`; use the stored `log_date` `DateField` (`TruncWeek("log_date")` is safe).
- Middleware order matters: rate-limit → RBAC → audit (audit last, sees final response). See ARCHITECTURE §4.3.
- The rate limiter uses fixed windows in Django's local cache, which is per process. Keep the first-over-limit audit event and the `Retry-After` response header.
- Settings load the root `.env` and require `DJANGO_SECRET_KEY`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD` from the environment. Commit `.env.example`, never `.env`.
- PDF upload validation order: extension → ≤5 MB → magic bytes + `filetype` MIME → `pypdf` parse → week validity. Never trust `content_type`.
- Auto-close cutoff is 20:00 local; approving an auto-closed log requires a confirmed `clock_out`.
- The supervisor student table loads risk inputs in bulk. Keep database query counts independent of the number of students, and filter by computed risk before paginating.

## Workflow

- Build in the phase order from PRD §11 (0 Scaffold → 9 Polish); each phase must pass its acceptance tests before the next.
- Check off phase tasks in `docs/Phases.md` only after verifying the implementation and acceptance criteria.
- Commits: Conventional style (`feat(tracking): ...`, `fix(reports): ...`), one logical change each. Never commit `.env`, `venv/`, `private_media/`.
- When adding a rule, cite the `BR-xx` / `FR-xx` ID in a comment so it stays traceable.
