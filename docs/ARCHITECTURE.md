# ARCHITECTURE — OJT Manager

> Companion to `PRD.md`. This file defines **how** the system is built: structure, data model, algorithms, API contracts, security controls, and conventions. Where code appears, it is a **reference sketch** — match the intent, not necessarily every line.

---

## 1. System Overview

A classic server-rendered Django application (MVC → Django's MTV) enhanced with vanilla-JS `fetch()` calls to JSON endpoints for dynamic behaviour.

```mermaid
flowchart LR
  Browser["Browser<br/>Bootstrap 5 · ES modules · Chart.js"]
  subgraph Django["Django 4.2 (backend/)"]
    MW["Middleware chain<br/>Security · Session · CSRF · Auth<br/>RateLimit · RBAC · AuditLog"]
    Pages["Page views<br/>(templates)"]
    API["JSON views<br/>(/api/...)"]
    Svc["Services layer<br/>hours · risk · autoclose · exports"]
    ORM["Django ORM"]
  end
  DB[("MySQL 8<br/>utf8mb4")]
  Files[("private_media/<br/>PDF reports")]

  Browser -->|HTML| MW
  Browser -->|fetch JSON + X-CSRFToken| MW
  MW --> Pages
  MW --> API
  Pages --> Svc
  API --> Svc
  Svc --> ORM --> DB
  API --> Files
```

**Layering rule (strict separation of concerns):**
`urls → views (thin: auth, parse, call service, shape response) → services (business rules, transactions) → models/ORM`. Views never contain business rules. Templates never contain queries. JS never contains business rules beyond instant UX validation.

---

## 2. Tech Stack & Dependencies

| Layer | Choice |
|---|---|
| Language | Python 3.10+ |
| Framework | Django **4.2 LTS** (no DRF) |
| Database | MySQL **8.0**, charset `utf8mb4`, InnoDB (MariaDB 10.6+ also works) |
| Frontend | HTML5, CSS3, Bootstrap **5.3** (CDN with SRI), vanilla JS ES modules, Chart.js **4.x** (CDN with SRI) |
| Env | `python-dotenv` |

`requirements.txt`
```
Django>=4.2,<4.3
mysqlclient>=2.2        # fallback: PyMySQL (add pymysql.install_as_MySQLdb() in config/__init__.py)
python-dotenv>=1.0
reportlab>=4.0          # PDF export (extra credit)
filetype>=1.2           # pure-Python magic-byte/MIME detection (no libmagic needed)
pypdf>=4.0              # structural validation of uploaded PDFs
```
No other runtime dependencies without an explicit note in the PR/commit message.

---

## 3. Repository Structure (mandatory layout)

```
project-root/
├── backend/
│   ├── manage.py
│   ├── config/
│   │   ├── __init__.py
│   │   ├── settings.py
│   │   ├── urls.py
│   │   ├── wsgi.py
│   │   └── asgi.py
│   └── app/
│       ├── __init__.py
│       ├── accounts/                # User, profiles, auth views, admin
│       │   ├── models.py  forms.py  views.py  urls.py  admin.py  apps.py  signals.py
│       │   └── migrations/  tests/
│       ├── tracking/                # DailyLog, clock, review, dashboards, risk
│       │   ├── models.py
│       │   ├── services/            # hours.py  risk.py  autoclose.py  clock.py  review.py  enrollment.py
│       │   ├── views_student.py     views_supervisor.py     # page views
│       │   ├── api_student.py       api_supervisor.py       # JSON views
│       │   ├── forms.py  urls.py  admin.py  apps.py
│       │   ├── management/commands/ # auto_close_logs.py  seed_demo.py
│       │   └── migrations/  tests/
│       ├── reports/                 # WeeklyReport, upload, grading, exports
│       │   ├── models.py  validators.py  storage.py  services.py
│       │   ├── views.py             # download view
│       │   ├── api_student.py  api_supervisor.py
│       │   ├── exports/             # csv_export.py  pdf_export.py
│       │   ├── urls.py  admin.py  apps.py
│       │   └── migrations/  tests/
│       ├── audit/                   # AuditLog model, middleware, signals, recorder
│       │   ├── models.py  middleware.py  signals.py  recorder.py  admin.py  apps.py
│       │   └── migrations/  tests/
│       └── core/                    # cross-cutting
│           ├── middleware/          # rbac.py  ratelimit.py
│           ├── http.py              # json_ok / json_error / parse_json / paginate
│           ├── utils.py             # client_ip, local_today, weekdays_between
│           ├── context_processors.py
│           └── tests/
├── static/
│   ├── css/app.css                  # CSS variables + Bootstrap overrides
│   └── js/
│       ├── common.js                # apiFetch, toast, escapeHtml, debounce, formatters
│       ├── auth.js                  # register-form validation
│       ├── student_dashboard.js     # clock widget, progress, chart
│       ├── student_logs.js
│       ├── student_reports.js
│       ├── supervisor_dashboard.js  # doughnut + AJAX student table
│       ├── supervisor_review.js
│       ├── supervisor_reports.js
│       └── supervisor_student_detail.js
├── templates/
│   ├── base.html  base_auth.html
│   ├── partials/ _navbar.html _sidebar.html _toasts.html _status_badge.html _pagination.html
│   ├── accounts/ login.html register.html
│   ├── student/  dashboard.html logs.html reports.html pending.html
│   ├── supervisor/ dashboard.html students.html student_detail.html review.html reports.html
│   └── errors/   403.html 404.html 429.html 500.html
├── docs/
│   ├── PRD.md  ARCHITECTURE.md  SRS.md  API.md  erd.png  erd.mmd
├── private_media/                   # runtime uploads (gitignored)
├── .env.example
├── .gitignore
├── database_seed.sql
├── requirements.txt
├── AGENTS.md
└── README.md
```

Django app modules are imported as `app.accounts`, `app.tracking`, … (the `backend/` directory is on `sys.path` because `manage.py` lives there). Each `AppConfig` sets `name = "app.<x>"` and `label = "<x>"`.

---

## 4. Configuration

### 4.1 `.env.example` (no real secrets)
```
DJANGO_SECRET_KEY=change-me-to-a-long-random-string
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost
DB_NAME=ojt_manager
DB_USER=ojt_user
DB_PASSWORD=change-me
DB_HOST=127.0.0.1
DB_PORT=3306
SESSION_COOKIE_SECURE=False
TRUST_PROXY_HEADERS=False
```

### 4.2 `.gitignore` (minimum)
```
.env
venv/
.venv/
__pycache__/
*.pyc
private_media/
node_modules/
.idea/
.vscode/
staticfiles/
*.sqlite3
```

### 4.3 `settings.py` — key items
```python
from pathlib import Path
from datetime import time
import os
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent          # backend/
PROJECT_ROOT = BASE_DIR.parent
load_dotenv(PROJECT_ROOT / ".env")

SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]                 # fail loudly if missing
DEBUG = os.getenv("DJANGO_DEBUG", "False") == "True"
ALLOWED_HOSTS = [h for h in os.getenv("DJANGO_ALLOWED_HOSTS", "").split(",") if h]

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "app.core", "app.accounts", "app.tracking", "app.reports", "app.audit",
]
AUTH_USER_MODEL = "accounts.User"

MIDDLEWARE = [                                              # ORDER MATTERS
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "app.core.middleware.ratelimit.RateLimitMiddleware",     # needs request.user
    "app.core.middleware.rbac.RoleAccessMiddleware",
    "app.audit.middleware.AuditLogMiddleware",               # last: sees final response
]

DATABASES = {"default": {
    "ENGINE": "django.db.backends.mysql",
    "NAME": os.environ["DB_NAME"], "USER": os.environ["DB_USER"],
    "PASSWORD": os.environ["DB_PASSWORD"], "HOST": os.getenv("DB_HOST", "127.0.0.1"),
    "PORT": os.getenv("DB_PORT", "3306"),
    "OPTIONS": {"charset": "utf8mb4", "init_command": "SET sql_mode='STRICT_TRANS_TABLES'"},
}}

TIME_ZONE = "Asia/Manila"; USE_TZ = True

TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates",
  "DIRS": [PROJECT_ROOT / "templates"], "APP_DIRS": True,
  "OPTIONS": {"context_processors": [
      "django.template.context_processors.request",
      "django.contrib.auth.context_processors.auth",
      "django.contrib.messages.context_processors.messages",
      "app.core.context_processors.app_constants"]}}]

STATIC_URL = "/static/"; STATICFILES_DIRS = [PROJECT_ROOT / "static"]
PRIVATE_MEDIA_ROOT = PROJECT_ROOT / "private_media"          # NOT served by static/media URLs

# --- Auth / sessions / cookies
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher",
                    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher"]
AUTH_PASSWORD_VALIDATORS = [...]                              # the 4 Django defaults
LOGIN_URL = "/accounts/login/"
SESSION_COOKIE_HTTPONLY = True; SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE") == "True"
SESSION_COOKIE_AGE = 7200; SESSION_SAVE_EVERY_REQUEST = True # sliding 2h
CSRF_COOKIE_HTTPONLY = True                                   # JS reads token from <meta>, not cookie
CSRF_COOKIE_SAMESITE = "Lax"; CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
SECURE_CONTENT_TYPE_NOSNIFF = True; X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
TRUST_PROXY_HEADERS = os.getenv("TRUST_PROXY_HEADERS") == "True"

# --- Upload limits
MAX_REPORT_SIZE_BYTES = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024

# --- Domain constants
OJT_REQUIRED_HOURS = 300
OJT_AUTO_CLOSE_TIME = time(20, 0)
REPORT_GRACE_DAYS = 2
RISK_THRESHOLDS = {
    "AT_RISK":  {"behind_pct": 10, "missed_days": 2, "overdue_reports": 1},
    "CRITICAL": {"behind_pct": 25, "missed_days": 4, "overdue_reports": 2},
}

# --- Rate limits: (max_requests, window_seconds)
RATE_LIMITS = {"auth": (5, 60), "api": (60, 60)}
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
```
When `DEBUG=False`, additionally set `SECURE_SSL_REDIRECT`, HSTS, and secure cookies (documented in README; not required for local demo).

---

## 5. Data Model

### 5.1 ERD

```mermaid
erDiagram
  USER ||--o| STUDENT_PROFILE : "has (role=STUDENT)"
  USER ||--o| SUPERVISOR_PROFILE : "has (role=SUPERVISOR)"
  SUPERVISOR_PROFILE ||--o{ STUDENT_PROFILE : supervises
  STUDENT_PROFILE ||--o{ DAILY_LOG : records
  STUDENT_PROFILE ||--o{ WEEKLY_REPORT : submits
  SUPERVISOR_PROFILE ||--o{ DAILY_LOG : reviews
  SUPERVISOR_PROFILE ||--o{ WEEKLY_REPORT : grades
  USER ||--o{ AUDIT_LOG : performs

  USER {
    bigint id PK
    varchar username UK
    varchar email UK
    varchar first_name
    varchar last_name
    varchar password
    varchar role "STUDENT|SUPERVISOR (indexed, nullable for superuser)"
    bool is_active
    datetime date_joined
  }
  SUPERVISOR_PROFILE {
    bigint id PK
    bigint user_id FK,UK
    varchar organization
    varchar position
  }
  STUDENT_PROFILE {
    bigint id PK
    bigint user_id FK,UK
    varchar student_number UK
    varchar program
    varchar host_company
    bigint supervisor_id FK
    varchar enrollment_status "PENDING|ACTIVE"
    date start_date "null until ACTIVE"
    date end_date "null until ACTIVE"
    datetime created_at
  }
  DAILY_LOG {
    bigint id PK
    bigint student_id FK
    date log_date
    datetime clock_in
    datetime clock_out "null while OPEN"
    text task_summary
    varchar status "OPEN|PENDING|APPROVED|REJECTED"
    bool auto_closed
    bigint reviewed_by_id FK "null"
    datetime reviewed_at "null"
    text remarks
    datetime created_at
    datetime updated_at
  }
  WEEKLY_REPORT {
    bigint id PK
    bigint student_id FK
    smallint week_number
    varchar file "private path"
    varchar original_filename
    datetime uploaded_at
    varchar status "SUBMITTED|PASSED|REVISE|FAILED"
    text feedback
    bigint graded_by_id FK "null"
    datetime graded_at "null"
  }
  AUDIT_LOG {
    bigint id PK
    bigint actor_id FK "null"
    varchar action
    varchar target_type
    bigint target_id "null"
    varchar ip_address
    json details
    datetime created_at
  }
```
Export the rendered diagram to `docs/erd.png` and keep the source at `docs/erd.mmd`.

### 5.2 Model specifications

**`accounts.User`** (`AbstractUser`)
- `role = CharField(max_length=10, choices=Role.choices, blank=True, db_index=True)`; `email` overridden as `unique=True`.
- `is_student` / `is_supervisor` convenience properties.

**`accounts.SupervisorProfile`**
- `user = OneToOneField(User, CASCADE, related_name="supervisor_profile", limit_choices_to={"role": "SUPERVISOR"})`; `organization`, `position` (CharField).

**`accounts.StudentProfile`**
- `user = OneToOneField(User, CASCADE, related_name="student_profile")`
- `student_number = CharField(max_length=20, unique=True)`, `program`, `host_company`
- `supervisor = ForeignKey(SupervisorProfile, PROTECT, related_name="students")`
- `enrollment_status = CharField(choices=[PENDING, ACTIVE], default=PENDING)`
- `start_date`, `end_date` = `DateField(null=True, blank=True)`
- Constraints: `CheckConstraint(end_date > start_date when both set)`; `CheckConstraint(enrollment_status != 'ACTIVE' OR (start_date IS NOT NULL AND end_date IS NOT NULL))`
- Indexes: `(supervisor, enrollment_status)`.

**`tracking.DailyLog`**
- Fields per ERD. `status` choices: `OPEN, PENDING, APPROVED, REJECTED`.
- Constraints: `UniqueConstraint(student, log_date)`; `CheckConstraint(clock_out IS NULL OR clock_out >= clock_in)`; `CheckConstraint(status = 'OPEN' OR clock_out IS NOT NULL)`.
- Indexes: `(student, status)`, `(status, log_date)`, `(log_date)`.
- **No stored duration or hours column** (derived data; see §6.1).

**`reports.WeeklyReport`**
- `file = FileField(upload_to=report_upload_path, storage=PrivateFileSystemStorage())`
- Constraint: `UniqueConstraint(student, week_number)`; `CheckConstraint(week_number >= 1)`.
- Indexes: `(student, status)`, `(status, uploaded_at)`.
- `report_upload_path(instance, filename)` → `reports/<student_id>/week-<n>-<uuid4hex>.pdf` (the user-supplied name is **never** used on disk; only stored in `original_filename` for display after sanitizing with `os.path.basename`).

**`audit.AuditLog`**
- `actor = ForeignKey(User, SET_NULL, null=True)`; `action = CharField(choices=Action.choices, db_index=True)`; `target_type`, `target_id`, `ip_address = GenericIPAddressField(null=True)`, `details = JSONField(default=dict)`, `created_at = DateTimeField(auto_now_add=True, db_index=True)`.
- Indexes: `(action, created_at)`, `(actor, created_at)`.
- Admin: read-only (`has_add/change/delete_permission = False`).

### 5.3 3NF justification (for defense)
- Every non-key attribute depends on the key, the whole key, and nothing but the key. `host_company` depends on the student (one placement per student), not on the supervisor.
- Repeating data is factored out: supervisors are referenced by FK, never copied into students/logs.
- Derived values (duration, total hours, progress %, risk status, week due dates, overdue flags) are **computed**, never stored.
- Role-specific attributes live in separate profile tables instead of nullable columns on `User`.
- `AuditLog.details` is an intentional schemaless event payload (append-only, never joined or updated).

### 5.4 MySQL pitfalls (read before writing queries)
- Django's `__date`, `__year`, `TruncDate`, etc. on **DateTimeFields** require MySQL timezone tables when `USE_TZ=True`. **Do not use them.** Use the stored `log_date` `DateField` instead.
- Weekly grouping uses `TruncWeek("log_date")` on the `DateField` (safe; Monday start).
- `JSONField` requires MySQL ≥ 5.7.8 / MariaDB ≥ 10.2.7.
- Create DB with: `CREATE DATABASE ojt_manager CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;`

---

## 6. Domain Services (`app/tracking/services/`)

### 6.1 Hour aggregation (`hours.py`) — the "automated hour calculation"
```python
from django.db.models import F, Sum, Q, ExpressionWrapper, DurationField
from django.db.models.functions import TruncWeek

DURATION = ExpressionWrapper(F("clock_out") - F("clock_in"), output_field=DurationField())

def hours_summary(student):
    agg = DailyLog.objects.filter(student=student, clock_out__isnull=False).aggregate(
        approved=Sum(DURATION, filter=Q(status="APPROVED")),
        pending=Sum(DURATION, filter=Q(status="PENDING")),
    )
    to_h = lambda td: round(td.total_seconds() / 3600, 2) if td else 0.0
    approved, pending = to_h(agg["approved"]), to_h(agg["pending"])
    required = settings.OJT_REQUIRED_HOURS
    return {"approved_hours": approved, "pending_hours": pending,
            "remaining_hours": max(0.0, round(required - approved, 2)),
            "required_hours": required,
            "percent": min(100.0, round(approved / required * 100, 1))}

def weekly_hours(student, weeks=8):
    qs = (DailyLog.objects.filter(student=student, clock_out__isnull=False,
                                  status__in=["APPROVED", "PENDING"])
          .annotate(week=TruncWeek("log_date")).values("week")
          .annotate(approved=Sum(DURATION, filter=Q(status="APPROVED")),
                    pending=Sum(DURATION, filter=Q(status="PENDING")))
          .order_by("week"))
    ...  # take last N weeks, convert to hours
```
For the supervisor student table, annotate approved/pending per student in **one query** (`Sum(DURATION, filter=...)` over the reverse relation) to avoid N+1.

### 6.2 Auto-close (`autoclose.py`)
```python
def close_stale_logs(student=None, now=None):
    """Idempotent. Close OPEN logs from past dates, or today's after the cutoff."""
    now = now or timezone.localtime()
    today, cutoff_t = now.date(), settings.OJT_AUTO_CLOSE_TIME
    qs = DailyLog.objects.select_for_update().filter(status="OPEN")
    if student: qs = qs.filter(student=student)
    qs = qs.filter(Q(log_date__lt=today) | Q(log_date=today) if now.time() >= cutoff_t else Q(log_date__lt=today))
    with transaction.atomic():
        for log in qs:
            cutoff_dt = make_aware(datetime.combine(log.log_date, cutoff_t))
            log.clock_out = max(cutoff_dt, log.clock_in)      # BR-07
            log.status, log.auto_closed = "PENDING", True
            log.save(update_fields=["clock_out", "status", "auto_closed", "updated_at"])
```
Called at the start of: clock status/in APIs, student dashboard/log views, supervisor review queue and students APIs; and by `python manage.py auto_close_logs` (cron/Task Scheduler friendly).

### 6.3 Clock service (`clock.py`)
`clock_in(student_profile)` and `clock_out(student_profile, summary)` run inside `transaction.atomic()`, call `close_stale_logs(student)` first, enforce BR-04/05/06, and raise typed `DomainError(code, message, http_status, fields=None)`. Views translate `DomainError` into the JSON error envelope. The `UniqueConstraint(student, log_date)` is the final guard against double-click races (catch `IntegrityError` → `409`).

### 6.4 Review service (`review.py`)
`approve(log, supervisor, remarks, confirmed_clock_out=None)`, `reject(log, supervisor, remarks)`, `student_edit_summary(log, student, summary)` implement the state machine below. **All status changes go through these functions.**

| From | Action | To | Guards |
|---|---|---|---|
| — | clock in | OPEN | BR-04, 05 |
| OPEN | clock out | PENDING | BR-06 |
| OPEN | auto-close | PENDING (`auto_closed`) | BR-07 |
| PENDING | approve | APPROVED | BR-08, 09; own student |
| PENDING | reject | REJECTED | remarks ≥ 5; own student |
| REJECTED | student edits summary | PENDING | summary 10–2000 |
| PENDING (`auto_closed`) | student edits summary | PENDING | summary 10–2000 |

Any other transition raises `DomainError("invalid_transition", ..., 409)`. Approve/reject write `reviewed_by`, `reviewed_at`, `remarks` and set `request.audit_event`.

### 6.5 Risk (`risk.py`)
```python
@dataclass
class RiskResult:
    status: str            # ON_TRACK | AT_RISK | CRITICAL
    behind_pct: float
    missed_days: int
    overdue_reports: int
    reasons: list[str]

def compute_risk(student, today=None, *, credited_hours=None, logged_dates=None, report_weeks=None) -> RiskResult:
    today = today or local_today()
    if student.enrollment_status != "ACTIVE" or today < student.start_date:
        return RiskResult("ON_TRACK", 0, 0, 0, [])
    start, end = student.start_date, student.end_date
    total_wd = weekdays_between(start, end)
    elapsed_wd = weekdays_between(start, min(today - timedelta(days=1), end)) if today > start else 0
    expected = settings.OJT_REQUIRED_HOURS * elapsed_wd / total_wd if total_wd else 0
    behind = max(0.0, (expected - credited) / expected * 100) if expected else 0.0

    window = [today - timedelta(days=i) for i in range(1, 8)]
    missed = sum(1 for d in window if start <= d <= end and d.weekday() < 5 and d not in logged_dates)

    total_weeks = math.ceil(((end - start).days + 1) / 7)
    overdue = sum(1 for n in range(1, total_weeks + 1)
                  if start + timedelta(days=7*n - 1 + settings.REPORT_GRACE_DAYS) < today
                  and n not in report_weeks)
    t = settings.RISK_THRESHOLDS
    ...  # CRITICAL if behind > t.C.behind_pct or missed >= t.C.missed_days or overdue >= t.C.overdue_reports
         # else AT_RISK by the same pattern; build human-readable `reasons`
```
- `credited_hours` = approved + pending (from §6.1). Completed students (approved ≥ 300) → `ON_TRACK`.
- For lists, callers pre-fetch `logged_dates` (set of `log_date`s in the last 7 days) and `report_weeks` for all students in two queries and pass them in. `compute_risk` itself performs no queries when these are supplied.
- Filtering by risk status in the AJAX table happens **after** computing risk in Python for the supervisor's students (small N), then pagination is applied to the filtered list. Document this in code comments.

### 6.6 Enrollment (`enrollment.py`)
`enroll(student, supervisor, start, end)`: validates `end > start`, `(end − start).days + 1 ≥ 7`, own student; sets dates + `ACTIVE`. `update_dates(...)` enforces BR-18 (no existing log outside the new range).

---

## 7. Middleware

### 7.1 `RoleAccessMiddleware` (`core/middleware/rbac.py`)
```python
ROLE_PREFIXES = {
    "/student/": "STUDENT", "/api/student/": "STUDENT",
    "/supervisor/": "SUPERVISOR", "/api/supervisor/": "SUPERVISOR",
}
PUBLIC_PREFIXES = ("/accounts/login/", "/accounts/register/", "/static/", "/admin/")
```
Logic (`process_view` or `__call__`):
1. Path matches `PUBLIC_PREFIXES` → pass through (Django admin enforces its own auth).
2. Path matches a role prefix:
   - `not request.user.is_authenticated` → pages: `redirect(f"{LOGIN_URL}?next={quote(path)}")`; `/api/`: `401` JSON `{"ok": false, "error": {"code": "unauthenticated", ...}, "login_url": "..."}`.
   - `request.user.role != required` → record `ACCESS_DENIED` audit event, return **403** (rendered `errors/403.html` for pages; JSON for `/api/`).
3. Shared authenticated paths (`/reports/<id>/download/`, `/`) require login only; object-level rules are enforced in the view.
4. Any other non-public path → require login.
5. Students whose `enrollment_status == PENDING` hitting `/student/*` pages other than `/student/pending/` are redirected to `/student/pending/`; API calls return `403 not_enrolled` (checked in a shared decorator `require_active_enrollment`, not in the middleware).

### 7.2 `RateLimitMiddleware` (`core/middleware/ratelimit.py`)
- Fixed-window counter in Django cache. Key: `rl:{scope}:{ident}:{int(time // window)}`. Use `cache.add(key, 0, timeout=window + 1)` then `cache.incr(key)`.
- Scopes: `auth` — `POST` to `/accounts/login/` or `/accounts/register/`, ident = client IP, limit 5/60 s. `api` — any path under `/api/`, ident = `user:<id>` or `ip:<ip>`, limit 60/60 s.
- Over limit → `429`, header `Retry-After: <seconds left>`, JSON for `/api/`, `errors/429.html` otherwise. Emits `RATE_LIMITED` audit event only when the count first exceeds the limit (avoid log flooding).
- Known limitation: `LocMemCache` is per-process. Fine for the single-process demo; production would use Redis. Documented in README.

### 7.3 `AuditLogMiddleware` (`audit/middleware.py`)
- Adds `request.client_ip` (via `core.utils.client_ip`; honours `X-Forwarded-For` **only** if `TRUST_PROXY_HEADERS`).
- After the response: if the view set `request.audit_event = {"action", "target_type", "target_id", "details"}` **and** response status < 400, writes an `AuditLog` row (actor, IP, timestamp). Denials (403/429) are recorded by the middleware that produced them via `audit.recorder.record(request, action, ...)`.
- `audit/signals.py` connects `user_logged_in`, `user_logged_out`, `user_login_failed` to `recorder.record(...)` (failed login stores the attempted username in `details`, never the password).
- `recorder.record` must never raise (wrap in `try/except` and log to `logging`), so auditing cannot break a user action.

---

## 8. Page URL Map

| URL | View | Role |
|---|---|---|
| `/` | redirect by role | any auth |
| `/accounts/login/` · `/accounts/logout/` (POST) · `/accounts/register/` | accounts | public / auth |
| `/student/dashboard/` · `/student/logs/` · `/student/reports/` · `/student/pending/` | tracking/reports | STUDENT |
| `/student/summary.pdf` | PDF export | STUDENT |
| `/supervisor/dashboard/` · `/supervisor/students/` · `/supervisor/students/<id>/` · `/supervisor/logs/` · `/supervisor/reports/` | tracking/reports | SUPERVISOR |
| `/supervisor/export/students.csv` · `/supervisor/export/students/<id>/logs.csv` · `/supervisor/students/<id>/summary.pdf` | exports | SUPERVISOR |
| `/reports/<id>/download/` | permission-checked file response | owner student or their supervisor |
| `/admin/` | Django admin | superuser/staff |

---

## 9. JSON API

### 9.1 Conventions
- Base `/api/`. JSON in/out except report upload (`multipart/form-data`). `Content-Type: application/json` required for JSON bodies.
- **Success:** `{"ok": true, "data": {...}, "meta": {...}}` (`meta` only for paginated lists: `page, page_size, total, total_pages`).
- **Error:** `{"ok": false, "error": {"code": "validation_error", "message": "...", "fields": {"task_summary": ["Too short."]}}}`
- Status codes: `200` OK · `201` created · `400` malformed JSON · `401` unauthenticated · `403` wrong role / not enrolled / CSRF failure · `404` not found **or not yours** · `409` conflict/invalid transition · `422` validation · `429` rate limit.
- Mutating requests require header `X-CSRFToken`. Views use class-based `View` subclasses with explicit `http_method_names`.
- Pagination: `?page=1&page_size=10` (max 50).
- Helpers in `core/http.py`: `json_ok`, `json_error`, `parse_json(request)`, `paginate(qs_or_list, request)`, and a `DomainError` → response mapper.

### 9.2 Student endpoints
| Method & Path | Purpose | Body → Response `data` |
|---|---|---|
| `GET /api/student/clock/status/` | Current clock state (runs auto-close first) | → `{state: "IDLE"\|"CLOCKED_IN"\|"PENDING_REVIEW", log: {id, clock_in, ...}\|null, server_time}` |
| `POST /api/student/clock/in/` | Clock in | `{}` → `201 {log}` · `409 already_logged_today` · `403 not_enrolled` / `outside_ojt_period` |
| `POST /api/student/clock/out/` | Clock out | `{task_summary}` → `{log}` · `422` summary length · `409 not_clocked_in` |
| `GET /api/student/progress/` | Progress + risk | → `{approved_hours, pending_hours, remaining_hours, required_hours, percent, days_left, risk: {status, reasons[]}}` |
| `GET /api/student/hours-chart/?weeks=8` | Chart.js data | → `{labels: ["Jan 5", ...], approved: [...], pending: [...]}` |
| `GET /api/student/logs/?status=&page=` | Own logs | → list of `{id, log_date, clock_in, clock_out, duration_minutes, status, auto_closed, task_summary, remarks}` |
| `PATCH /api/student/logs/<id>/` | Edit summary (BR-10) | `{task_summary}` → `{log}` · `409` if not editable |
| `GET /api/student/reports/` | All weeks + status | → `[{week_number, week_start, week_end, due_date, status, feedback, uploaded_at, download_url, is_overdue, can_upload}]` |
| `POST /api/student/reports/` | Upload / re-upload | `multipart: week_number, file` → `201 {report}` · `422` with `fields.file` messages |

### 9.3 Supervisor endpoints
| Method & Path | Purpose | Body → Response `data` |
|---|---|---|
| `GET /api/supervisor/summary/` | Dashboard cards | → `{students, pending_enrollments, pending_logs, pending_reports, at_risk, critical}` |
| `GET /api/supervisor/risk-summary/` | Doughnut data | → `{labels: ["On Track","At Risk","Critical"], counts: [n,n,n]}` |
| `GET /api/supervisor/students/?q=&risk=&enrollment=&sort=&page=` | AJAX table (`risk` ∈ `ON_TRACK,AT_RISK,CRITICAL`; `sort` ∈ `name,-name,progress,-progress`) | → rows `{id, name, student_number, company, enrollment_status, approved_hours, percent, missed_days, overdue_reports, risk: {status, reasons}}` |
| `POST /api/supervisor/students/<id>/enroll/` | Activate + set dates | `{start_date, end_date}` → `{student}` |
| `PATCH /api/supervisor/students/<id>/dates/` | Edit dates (BR-18) | `{start_date, end_date}` |
| `GET /api/supervisor/students/<id>/` | Detail + risk breakdown | → profile, progress, risk |
| `GET /api/supervisor/students/<id>/hours-chart/` | Chart data | as student chart |
| `GET /api/supervisor/logs/?status=PENDING&student=&from=&to=&page=` | Review queue | → list incl. `student`, `auto_closed` |
| `POST /api/supervisor/logs/<id>/approve/` | Approve | `{remarks?, clock_out?}` (`clock_out` ISO required if `auto_closed`) → `{log}` |
| `POST /api/supervisor/logs/<id>/reject/` | Reject | `{remarks}` → `{log}` |
| `GET /api/supervisor/reports/?status=&student=&page=` | Reports list | → rows with `download_url` |
| `POST /api/supervisor/reports/<id>/grade/` | Grade | `{verdict: "PASSED"\|"REVISE"\|"FAILED", feedback}` → `{report}` |

### 9.4 Example exchanges
```http
POST /api/student/clock/out/
X-CSRFToken: <token>
Content-Type: application/json

{"task_summary": "Configured the staging server and wrote unit tests for the login module."}
```
```json
{"ok": true, "data": {"log": {"id": 42, "log_date": "2026-11-26", "status": "PENDING",
  "clock_in": "2026-11-26T08:02:11+08:00", "clock_out": "2026-11-26T17:05:40+08:00",
  "duration_minutes": 543, "auto_closed": false}}}
```
```json
{"ok": false, "error": {"code": "validation_error", "message": "Please fix the highlighted fields.",
  "fields": {"file": ["Only valid PDF files are accepted."]}}}
```

---

## 10. File Upload & Private Serving

### 10.1 Validation pipeline (`reports/validators.py`)
```python
def validate_report_pdf(f):
    errors = []
    if not f.name.lower().endswith(".pdf"):               errors.append("File must have a .pdf extension.")
    if f.size > settings.MAX_REPORT_SIZE_BYTES:           errors.append("File exceeds the 5 MB limit.")
    if errors: raise ValidationError(errors)

    head = f.read(2048); f.seek(0)
    kind = filetype.guess(head)
    if not head.startswith(b"%PDF-") or kind is None or kind.mime != "application/pdf":
        raise ValidationError("Only valid PDF files are accepted.")        # real MIME, not browser header
    try:
        reader = PdfReader(f)
        if reader.is_encrypted or len(reader.pages) < 1: raise ValueError
    except Exception:
        raise ValidationError("The PDF is corrupted, encrypted, or empty.")
    finally:
        f.seek(0)
```
Never rely on `UploadedFile.content_type`. Never echo exception details to the client.

### 10.2 Storage
- `PrivateFileSystemStorage(FileSystemStorage)` with `location=settings.PRIVATE_MEDIA_ROOT` and `base_url=None` (no public URL).
- Path: `reports/<student_id>/week-<n>-<uuid4hex>.pdf`. On re-upload, delete the old file (`storage.delete`) **after** the new row is saved successfully (inside `transaction.on_commit`).

### 10.3 Download view
```python
@login_required
def download_report(request, pk):
    report = get_object_or_404(WeeklyReport.objects.select_related("student__supervisor"), pk=pk)
    sp = getattr(request.user, "student_profile", None)
    sv = getattr(request.user, "supervisor_profile", None)
    if not ((sp and report.student_id == sp.id) or (sv and report.student.supervisor_id == sv.id)):
        raise Http404
    resp = FileResponse(report.file.open("rb"), as_attachment=True,
                        filename=f"week-{report.week_number}-{report.student.student_number}.pdf",
                        content_type="application/pdf")
    resp["X-Content-Type-Options"] = "nosniff"
    if sv: request.audit_event = {...REPORT_DOWNLOADED...}
    return resp
```

---

## 11. Frontend Architecture

### 11.1 Templates
- `base.html`: `<meta name="viewport">`, `<meta name="csrf-token" content="{{ csrf_token }}">`, Bootstrap CSS/JS (CDN + SRI), `static/css/app.css`, navbar, role-aware sidebar (Offcanvas below `lg`), toast container, `{% block content %}`, `{% block page_js %}`.
- Each page loads **one** module: `<script type="module" src="{% static 'js/student_dashboard.js' %}"></script>`.
- Server renders the page shell and initial server-known values via `data-*` attributes (e.g., `data-api-progress="{% url ... %}"`). Dynamic lists and charts are filled by JS.

### 11.2 `common.js` (shared)
```js
const csrf = document.querySelector('meta[name="csrf-token"]')?.content;

export async function apiFetch(url, { method = "GET", body = null, isForm = false } = {}) {
  const headers = { Accept: "application/json", "X-Requested-With": "fetch" };
  if (method !== "GET") headers["X-CSRFToken"] = csrf;
  if (body && !isForm) { headers["Content-Type"] = "application/json"; body = JSON.stringify(body); }
  const res = await fetch(url, { method, headers, body, credentials: "same-origin" });
  const payload = await res.json().catch(() => ({ ok: false, error: { code: "bad_response", message: "Unexpected server response." } }));
  if (res.status === 401 && payload.login_url) { window.location.assign(payload.login_url); return; }
  if (!res.ok) throw Object.assign(new Error(payload.error?.message || "Request failed."), { status: res.status, payload });
  return payload;
}
export const escapeHtml = (s) => String(s ?? "").replace(/[&<>"']/g, c => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]));
export const debounce = (fn, ms = 300) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
export function showToast(message, variant = "success") { /* builds Bootstrap toast with textContent */ }
export function setFieldErrors(form, fields) { /* adds .is-invalid and writes messages via textContent */ }
```

### 11.3 DOM-safety rules (XSS)
1. Prefer `element.textContent = value` and `document.createElement`.
2. When building rows with template strings and `innerHTML`, **every** interpolated server value goes through `escapeHtml()`.
3. Never put server data into inline event handlers, `href="javascript:"`, or `<script>` blocks. Pass data via `data-*` attributes (escaped by Django) and read with `dataset`.
4. Django templates: autoescape stays on; **no** `|safe`, `mark_safe`, or `{% autoescape off %}` on user-controlled data. JSON for Chart.js comes from the API, not from `json.dumps` inline.

### 11.4 Per-page JS responsibilities
| Module | Behaviour |
|---|---|
| `student_dashboard.js` | Load status → render clock widget + running timer; clock-in button; clock-out modal with counter + validation; reload progress/chart after each action without page reload; Chart.js bar chart |
| `student_logs.js` | Status filter + pagination via fetch; inline summary edit modal (PATCH) |
| `student_reports.js` | Week grid; client checks (`.pdf`, ≤ 5 MB) → `FormData` POST; disable button + spinner; update row in place; show server `fields.file` errors |
| `supervisor_dashboard.js` | Summary cards; doughnut; AJAX student table (debounced search, risk filter, sort, pagination); enroll modal |
| `supervisor_review.js` | Review queue; approve/reject modals; remove row on success; confirmed clock-out input for auto-closed logs |
| `supervisor_reports.js` | List, filter, download link, grade modal |
| `supervisor_student_detail.js` | Detail card, risk reasons, chart, logs |

Chart.js instances are created once and updated via `chart.data = ...; chart.update()`.

### 11.5 Responsive & accessible UI
- Mobile-first, Bootstrap grid classes (`col-12 col-md-6 col-xl-3`). No fixed pixel widths on containers. `img/canvas` are `max-width: 100%`. Charts live in a wrapper with `position: relative; height: 280px`.
- Test checklist at 1200 px, 768 px, 375 px: no horizontal page scroll; tap targets ≥ 44 px; tables inside `.table-responsive`.
- `app.css`: `:root { --brand: ...; --risk-ok: ...; --risk-warn: ...; --risk-crit: ...; }`.
- Badges include text labels; modals use proper `aria-labelledby`; toasts use `role="status"`/`aria-live`.
- Dual validation: HTML5 attributes (`required`, `minlength`, `maxlength`, `pattern`, `type`) + Bootstrap `.was-validated`, then server errors mapped onto fields with `setFieldErrors`.

---

## 12. Security Controls Matrix

| Threat | Control | Where |
|---|---|---|
| **CSRF** | `CsrfViewMiddleware` on; token in `<meta>`; `apiFetch` sends `X-CSRFToken` on non-GET; HTML forms include `{% csrf_token %}`; no `@csrf_exempt` anywhere | settings, `common.js`, templates |
| **XSS** | Autoescape; DOM-safety rules §11.3; CSV formula neutralization; PDF text via ReportLab `Paragraph` with `xml.sax.saxutils.escape` | templates, JS, exports |
| **SQL injection** | ORM only; **forbidden:** `.raw()`, `.extra()`, `cursor.execute` with f-strings/concatenation | all code (grep in review) |
| **Password storage** | PBKDF2-SHA256 (salted, Django default); validators; no plaintext anywhere; seed data uses hashed passwords | settings, seed |
| **Broken access control** | RBAC middleware (redirect/401/403) + object-level ownership checks (404) + `require_active_enrollment` | middleware, views |
| **Insecure file upload** | Pipeline §10.1; private storage; random names; attachment download; `nosniff` | reports app |
| **Brute force / abuse** | Rate-limit middleware (login 5/min/IP; API 60/min/user) | core |
| **Session security** | HttpOnly, SameSite=Lax, Secure (env), 2 h sliding expiry, POST-only logout | settings |
| **Open redirect** | `next` validated with `url_has_allowed_host_and_scheme` | accounts views |
| **Clickjacking / sniffing** | `X_FRAME_OPTIONS=DENY`, `nosniff` | settings |
| **Secrets leakage** | `.env` ignored, `.env.example` committed, `DEBUG` from env, no secrets in templates/JS | repo |
| **Information disclosure** | Generic login errors; `404` for foreign objects; custom 500 page; no stack traces when `DEBUG=False`; exception details never returned to client | views |
| **Auditability** | AuditLog for sensitive actions with IP/timestamp | audit app |
| **Mass assignment** | Forms/serializer functions whitelist fields; `role`, `status`, `reviewed_by` never read from the request body | views/forms |

---

## 13. Exports (Extra Credit)

### 13.1 CSV (`exports/csv_export.py`)
```python
def safe_cell(v):
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s
```
- `students.csv` columns: student number, name, company, approved hours, pending hours, percent, risk, missed days, overdue reports, start, end.
- `logs.csv` columns: date, clock in, clock out, hours, status, auto-closed, task summary, remarks.
- Response: `HttpResponse(content_type="text/csv; charset=utf-8")`, `Content-Disposition: attachment`, UTF-8 BOM for Excel, streamed with `csv.writer`.

### 13.2 PDF (`exports/pdf_export.py`)
ReportLab `SimpleDocTemplate` + `Table`: header (student, number, company, supervisor, OJT period), progress summary (approved/pending/remaining/percent, risk), approved-logs table (date, in, out, hours, summary truncated), weekly-report status table, generated-at footer. All text escaped. Both exports call `audit.recorder` (`EXPORT_CSV`/`EXPORT_PDF`) with the target student.

---

## 14. Audit Events Reference

| Action | Trigger | `target_type` | `details` |
|---|---|---|---|
| `LOGIN_SUCCESS` / `LOGOUT` | auth signals | `user` | — |
| `LOGIN_FAILED` | `user_login_failed` | — | `{"username": "<attempted>"}` |
| `ENROLLMENT_APPROVED` / `ENROLLMENT_DATES_CHANGED` | enroll/dates | `student` | `{start, end}` |
| `LOG_APPROVED` / `LOG_REJECTED` | review | `daily_log` | `{remarks}` |
| `LOG_TIME_CONFIRMED` | approve of auto-closed log | `daily_log` | `{old_clock_out, new_clock_out}` |
| `REPORT_GRADED` | grade | `weekly_report` | `{verdict}` |
| `REPORT_DOWNLOADED` | supervisor download | `weekly_report` | — |
| `EXPORT_CSV` / `EXPORT_PDF` | exports | `student` or `students` | `{file}` |
| `ACCESS_DENIED` | RBAC 403 | — | `{path, role}` |
| `RATE_LIMITED` | 429 | — | `{scope, path}` |

---

## 15. Testing Strategy

Use Django's `TestCase` (test DB on MySQL; user needs `CREATE` privilege). Fixtures via factory helper functions in `core/tests/factories.py`. Minimum test set:

| Area | Tests |
|---|---|
| RBAC | anonymous → 302 (page) / 401 (API); student → supervisor URL = 403; supervisor → student URL = 403; foreign-student object = 404 |
| Enrollment | pending student cannot clock in/upload; enroll validates dates; BR-18 |
| Clock | clock-in creates log; duplicate = 409; outside period = 403; clock-out summary length; unique constraint race |
| Auto-close | stale log closes with correct `clock_out`; idempotent; late clock-in edge |
| Review | state machine incl. invalid transitions; auto-closed approval needs `clock_out`; empty summary approval blocked |
| Hours | `hours_summary` with mixed statuses; percent capping; weekly grouping |
| Risk | table-driven tests for each threshold boundary (10/25 %, 2/4 days, 1/2 reports), not-started, completed |
| Upload | valid PDF OK; `.exe` renamed `.pdf` → 422; 6 MB → 422; encrypted/corrupt PDF → 422; wrong week; re-upload rules; file stored under `private_media` with random name |
| Download | owner OK; other student 404; other supervisor 404; headers |
| Security | POST without CSRF → 403; XSS payload rendered escaped; passwords hashed with `pbkdf2_sha256$`; no `raw(`/`extra(` in codebase (a grep-style test) |
| Rate limit | 6th login → 429 with `Retry-After`; counter resets next window |
| Audit | rows written for approve/reject/grade/export/login-failed with IP |
| Exports | CSV scoping + formula neutralization; PDF returns `%PDF` bytes |
| Queries | `assertNumQueries` on the supervisor students endpoint (constant w.r.t. student count) |

Run: `python backend/manage.py test`.

---

## 16. Seed Data & Demo Accounts

- `python backend/manage.py seed_demo` (idempotent; refuses to run if `DEBUG=False`) creates:
  - **2 supervisors:** `supervisor1`, `supervisor2` (with profiles).
  - **8 students** under `supervisor1`, 2 under `supervisor2`, covering: pending enrollment, on-track, at-risk (behind pace), critical (many missed days + overdue reports), completed (≥ 300 h), plus mixed log statuses (APPROVED, PENDING, REJECTED, auto-closed) and weekly reports in every status (valid tiny PDFs generated with ReportLab into `private_media/`).
  - Demo password for all seeded accounts documented in README (`Demo@12345`), **demo only**.
- `database_seed.sql`: produce with `python backend/manage.py seed_demo` then
  `mysqldump -u <user> -p --no-create-info --complete-insert --skip-extended-insert ojt_manager > database_seed.sql`.
  Password columns contain PBKDF2 hashes (never plaintext). Document both paths in README ("Option A: run `seed_demo`; Option B: `mysql ojt_manager < database_seed.sql` after `migrate`"). Seed PDFs are generated by the command; the SQL path notes that report downloads need the command-generated files or will return a friendly "file missing" error.

---

## 17. Dev Workflow & Git Practices

- **Setup (README):** clone → `python -m venv venv` → activate → `pip install -r requirements.txt` → `cp .env.example .env` and edit → create MySQL DB/user → `python backend/manage.py migrate` → `createsuperuser` → `seed_demo` → `runserver`.
- **Auto-close scheduling:** document Task Scheduler/cron example running `auto_close_logs` every 15 minutes (optional; lazy close already covers correctness).
- **Branching:** `main` (stable) + `feature/<short-name>`; merge via PR or `--no-ff`.
- **Commits:** Conventional style — `feat(tracking): add clock-out summary validation`, `fix(reports): reject encrypted PDFs`, `test(risk): boundary cases`, `docs: add ERD`. One logical change per commit; never commit `.env`, `venv/`, `private_media/`, or generated caches. If a secret is ever committed, rotate it (history rewriting alone is not enough).
- **Code quality:** PEP 8; type hints on service functions; docstrings on services, middleware, validators; comments explain **why** for business rules (cite `BR-xx`).
- **README must include:** overview, features, tech stack, setup steps, env vars, demo credentials, how to run tests, API summary (link to `docs/API.md`), screenshots, known limitations.

---

## 18. Known Limitations (state them proactively in the defense)

- `LocMemCache` rate limiting is per-process; production should use Redis.
- No holiday calendar; holidays count as missed weekdays in risk calculations.
- Risk filter is computed in Python over the supervisor's own students (small N) rather than in SQL.
- Auto-close is lazy + command-driven, not a background worker.
- Admin password resets only; no email flows.
- Local deployment only; production hardening (HTTPS redirect, HSTS, Redis, object storage) is documented but not exercised.
