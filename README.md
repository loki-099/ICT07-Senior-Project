# OJT Manager

OJT Manager is a web app for tracking on-the-job training, from enrollment to the **300 approved hours** required for completion.

[Local setup](#local-setup) · [Demo accounts](#demo-sign-in) · [Tests](#verification) · [Screenshots](#screenshots) · [API reference](docs/API.md)

## Features

- **Students** clock in and out, track approved and pending hours, submit weekly PDF reports, and download their progress summary.
- **Supervisors** enroll assigned students, approve or reject logs, grade reports, and identify who needs attention using a searchable risk dashboard. They can export their roster and student records as CSV or PDF.
- **Administrators** manage accounts in Django admin and review an audit log. Report downloads are permission-checked, and attachments are stored privately.
- **Responsive interface** with light and dark modes, weekly hours charts, and risk labels that explain each status.

**Stack** · Django 4.2, MySQL 8, Bootstrap 5.3, Bootstrap Icons, Chart.js 4, and vanilla JavaScript modules.

## Local setup

### 1. Install prerequisites and dependencies

Use **Python 3.12** and **MySQL 8** for the verified setup. Start MySQL and make sure the `mysql` command is available if you plan to import the SQL snapshot. Clone this repository using GitHub's **Code** menu, then open PowerShell in the cloned folder.

```powershell
python -m venv venv
$ojtPython = ".\venv\Scripts\python.exe"
& $ojtPython -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Run `Copy-Item` only for first-time setup.

### 2. Create the MySQL database and configure Django

In a MySQL admin session, create the application database and user. Use your own local password in place of the example.

```sql
CREATE DATABASE ojt_manager CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'ojt_user'@'localhost' IDENTIFIED BY 'replace-with-a-local-password';
GRANT ALL PRIVILEGES ON ojt_manager.* TO 'ojt_user'@'localhost';
GRANT ALL PRIVILEGES ON test_ojt_manager.* TO 'ojt_user'@'localhost';
```

The test database grant lets Django create and drop its isolated test database. If you use different database names or MySQL account hosts, adjust the grants and `.env` together.

Set a unique `DJANGO_SECRET_KEY` in `.env` and replace the database placeholders with your MySQL credentials. Keep `.env` in your local checkout.

| Variable | Local setting |
|---|---|
| `DJANGO_SECRET_KEY` | Unique secret used by Django |
| `DJANGO_DEBUG` | `True` for local use and demo seeding |
| `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost` |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD` | MySQL schema and account credentials |
| `DB_HOST`, `DB_PORT` | `127.0.0.1`, `3306` |
| `SESSION_COOKIE_SECURE` | `False` for local HTTP |
| `TRUST_PROXY_HEADERS` | `False` for a direct local connection |

### 3. Apply migrations

```powershell
& $ojtPython backend/manage.py migrate
```

### 4. Add demo data (optional)

Pick one of the following paths. If you’re setting up your own accounts, skip demo data and create a Django administrator with `& $ojtPython backend/manage.py createsuperuser`. Add a supervisor user and profile at [Django admin](http://127.0.0.1:8000/admin/) after starting the server so students can select a supervisor at registration.

#### Option A · Generate demo data

```powershell
& $ojtPython backend/manage.py createsuperuser
& $ojtPython backend/manage.py seed_demo
```

`seed_demo` requires `DJANGO_DEBUG=True`. It creates the two demo supervisors, ten students, sample logs, and private PDF files. A repeat run keeps the existing demo records and restores missing demo files. Risk and due dates continue to use the current calendar.

If the default demo usernames are already in use, run `& $ojtPython backend/manage.py seed_demo --namespace demo`. This creates a separate set with usernames such as `demo_supervisor1` and `demo_student1`, using the same demo password.

#### Option B · Import the SQL snapshot

After migrations, import the snapshot into an empty demo database before creating a superuser. The MySQL client prompts for the database password.

```powershell
cmd /c "mysql -h 127.0.0.1 -u ojt_user -p ojt_manager < database_seed.sql"
& $ojtPython backend/manage.py seed_demo
& $ojtPython backend/manage.py createsuperuser
```

The snapshot contains demo rows and PBKDF2 password hashes. The command restores the private PDF files referenced by those rows. Before restoration, a missing report file returns a friendly 404. Snapshot dates reflect the date the dump was generated. Use Option A on a fresh database if you want risk examples relative to today.

### 5. Start the development server

```powershell
& $ojtPython backend/manage.py runserver
```

Open [OJT Manager](http://127.0.0.1:8000/).

Use the moon or sun button in the navbar to switch appearance. Light mode is the default, and the browser remembers your choice.

## Demo sign-in

All seeded accounts use **`Demo@12345`** for the local demo. If you seeded with `--namespace demo`, prepend `demo_` to the usernames below.

| Username | Sample workflow |
|---|---|
| `supervisor1` | Review, grade, or export records for `student1` through `student8` |
| `supervisor2` | Review the separately assigned `student9` and `student10` |
| `student1` | Pending enrollment |
| `student2` | On track |
| `student3` | At risk |
| `student4` | Critical |
| `student5` | Completed hours |
| `student6` | Mixed approvals, pending review, rejection, and auto-close |

## Verification

```powershell
& $ojtPython backend/manage.py check
& $ojtPython backend/manage.py test
& $ojtPython backend/manage.py test app.reports.tests.test_exports
& $ojtPython backend/manage.py test app.tracking.tests.test_seed_demo
```

Auto-close runs lazily on relevant requests. To run it on a schedule, create a Windows Task Scheduler task that repeats every 15 minutes. Use the project's `venv\Scripts\python.exe` as the program, `backend/manage.py auto_close_logs` as the arguments, and the project root as the working directory.

## Screenshots

![Supervisor dashboard with student risk filters](docs/supervisor-dashboard.png)

![Student dashboard with clock controls, progress, and weekly hours](docs/student-dashboard.png)

## Project references and limitations

- [API and export routes](docs/API.md) and [software requirements](docs/SRS.md).
- [Architecture](docs/ARCHITECTURE.md), [database ERD](docs/erd.png), and [phase verification checklist](docs/Phases.md).
- Rate limiting uses an in-process cache. The local development server is the verified deployment environment.
- Risk calculations use weekdays and have no holiday calendar. Supervisor risk filtering runs in Python over the assigned roster.
- Password resets are handled through Django admin. Email delivery is outside the current workflow.
