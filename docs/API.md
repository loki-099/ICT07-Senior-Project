# API — OJT Manager

Endpoint contracts are defined in `ARCHITECTURE.md` §9. Phase 2 (enrollment) and Phase 3 (time tracking) are implemented; Phase 4+ endpoints remain planned.

All success responses use `{"ok": true, "data": {...}}`; paginated lists add `meta` with `page`, `page_size`, `total`, `total_pages`. Errors use `{"ok": false, "error": {"code", "message", "fields?"}}`.

## Implemented — student time tracking

| Method & path | Purpose | Body → `data` |
|---|---|---|
| `GET /api/student/clock/status/` | Runs auto-close, then returns today's state | → `{state: "IDLE"\|"CLOCKED_IN"\|"PENDING_REVIEW", log: {...}\|null, server_time}` |
| `POST /api/student/clock/in/` | Server-stamped clock-in | `{}` → `201 {log}` · `409 already_logged_today` · `403 not_enrolled` / `outside_ojt_period` |
| `POST /api/student/clock/out/` | Server-stamped clock-out + summary | `{task_summary}` → `{log}` · `422` summary length · `409 not_clocked_in` |
| `GET /api/student/logs/?status=&page=&page_size=` | Own logs, newest first | → `{logs: [{id, log_date, clock_in, clock_out, duration_minutes, status, auto_closed, task_summary, remarks, can_edit}]}` + `meta` |
| `PATCH /api/student/logs/<id>/` | Resubmit rejected/auto-closed summary (BR-10) | `{task_summary}` → `{log}` · `409 invalid_transition` · `404 not_found` |

Log payload timestamps are Asia/Manila ISO-8601 strings. `duration_minutes` is derived, never stored. `can_edit` is `true` for `REJECTED` logs or `PENDING` logs that were auto-closed.

## Still stubbed

`POST /api/student/reports/` returns `501 not_implemented` until Phase 5.
