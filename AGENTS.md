# AGENTS.md — OJT Manager

Django 4.2 + MySQL 8 OJT/internship tracker. **Only `docs/` exists so far** — no app code, no manifests yet. Scaffold from the docs; don't invent structure.

## Source of truth

- `docs/PRD.md` = **what** to build (rules, workflows, acceptance criteria, build order §11).
- `docs/ARCHITECTURE.md` = **how** to build (layout, models, services, API, security, conventions).
- If they conflict, **stop and ask** (PRD line 5). Preserve this.

## Non-negotiable layout

- Code lives under `backend/` (`backend/manage.py`). Apps under `backend/app/` are imported as `app.accounts`, `app.tracking`, `app.reports`, `app.audit`, `app.core`; each `AppConfig` sets `name = "app.<x>"`, `label = "<x>"`.
- Root `templates/` and `static/` are shared; `private_media/` holds uploads and is **not** publicly served.
- Follow the file tree in ARCHITECTURE §3 exactly (e.g. `tracking/services/`, `views_student.py`, `api_supervisor.py`).

## Commands

```powershell
python backend/manage.py migrate
python backend/manage.py runserver
python backend/manage.py test                  # full suite (custom runner defaults discovery to app.*)
python backend/manage.py test app.accounts     # single app/module
python backend/manage.py auto_close_logs       # idempotent; also runs lazily on requests
python backend/manage.py seed_demo             # refuses when DEBUG=False; demo password Demo@12345
```

Tests are Django `TestCase` against **MySQL** — the DB user needs `CREATE` privilege (granted on `test_ojt_manager`). No pytest configured. `TEST_RUNNER` is `app.core.test_runner.ProjectDiscoverRunner`, so plain `manage.py test` works from the repo root.

## Hard constraints (rubric / security)

- **Stack only:** Django 4.2 (no DRF), MySQL 8, Bootstrap 5 + Chart.js via CDN, vanilla ES modules. No React/Vue/jQuery, no frontend build step, no Docker/Celery/Redis. Extra runtime deps need an explicit note.
- **ORM only:** never `.raw()`, `.extra()`, or `cursor.execute` with string-built SQL.
- **CSRF:** never `@csrf_exempt`; every non-GET `fetch` sends `X-CSRFToken` (token read from `<meta name="csrf-token">`, cookie is HttpOnly).
- **XSS:** no `|safe`/`mark_safe`/`{% autoescape off %}` on user data; escape every interpolated value in `innerHTML` (`escapeHtml` in `common.js`); never inject server data into inline handlers.
- **Timestamps are server-generated** (BR-03) — clients never send clock-in/out times, except a supervisor confirming an auto-closed clock-out.
- Business logic lives in `services/`; views are thin; templates never query. Derived values (duration, totals, progress, risk, due dates) are **computed, never stored**.
- Cross-supervisor object access returns **404**, not 403 (BR-15). Wrong-role requests return 403; unauthenticated pages redirect, API returns 401 JSON.

## Gotchas

- `TIME_ZONE = "Asia/Manila"`, `USE_TZ = True`. On MySQL **do not** use `__date`/`TruncDate` on `DateTimeField`; use the stored `log_date` `DateField` (`TruncWeek("log_date")` is safe).
- Middleware order matters: rate-limit → RBAC → audit (audit last, sees final response). See ARCHITECTURE §4.3.
- `SECRET_KEY` and DB vars are read with `os.environ[...]` — missing `.env` fails loudly. Commit `.env.example`, never `.env`.
- PDF upload validation order: extension → ≤5 MB → magic bytes + `filetype` MIME → `pypdf` parse → week validity. Never trust `content_type`.
- Auto-close cutoff is 20:00 local; approving an auto-closed log requires a confirmed `clock_out`.

## Workflow

- Build in the phase order from PRD §11 (0 Scaffold → 9 Polish); each phase must pass its acceptance tests before the next.
- Commits: Conventional style (`feat(tracking): ...`, `fix(reports): ...`), one logical change each. Never commit `.env`, `venv/`, `private_media/`.
- When adding a rule, cite the `BR-xx` / `FR-xx` ID in a comment so it stays traceable.
