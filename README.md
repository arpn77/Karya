# Karya — Intelligent Task & Project Management

Karya is a full-stack project workspace for small delivery teams. Beyond
ordinary CRUD it ships **Karya Pulse**, a decision-support area that explains
workload pressure, dependency risk and scheduling impact with transparent,
rule-based maths — no AI claims, no black boxes.

Built with **Python 3 / Flask / MySQL (PyMySQL)** on the server and **server-rendered
Jinja templates + vanilla JavaScript** on the client. No Node build step, no SPA
framework, no external API keys.

---

## Highlights

| Area | What you get |
| --- | --- |
| **Dashboard** | Live counts, status/priority charts (Chart.js), six-week completion trend, workload bars, upcoming deadlines, risk alerts and recent activity — all from SQL. |
| **Projects** | Full CRUD, search/filter/sort, project detail with overview, task list, team and activity tabs. Named-confirmation delete when tasks exist. |
| **My Tasks** | Cross-project task table, "assigned to me" scope, search, status/priority/assignee/overdue filters, sorting, detail drawer, comments and activity. |
| **Kanban** | Four columns, HTML5 drag & drop, optimistic UI with server persistence, blocked tasks cannot be completed until dependencies close. |
| **Team** | Workspace directory with real utilisation, manager/member roles, create/edit/deactivate with safety guards. |
| **Karya Pulse** | Workload heatmap and capacity-backed reassignment suggestions, dependency graph with blocked/blocking analysis, transparent 0–100 risk score, read-only what-if simulator. |
| **Reports** | Five report previews and matching CSV exports, scoped to what the signed-in user may see. |
| **Settings** | Profile, job title, weekly capacity, avatar colour and password. |

Demo login: **demo@karya.app / Demo@123** (every seeded account uses the same
password). The demo manager owns three projects, so every Pulse module has
meaningful data on first load.

---

## Stack

- Python 3.11+ (verified on 3.14.11), Flask 3.1, PyMySQL 1.2, python-dotenv
- MySQL 8+ (verified on MySQL 26.10) with a normalised InnoDB schema
- Jinja templates, modular CSS, vanilla ES2020 JavaScript
- Chart.js and Lucide icons, vendored locally in `static/vendor/`
- pytest for the API/behaviour suite

---

## Quick start (Windows PowerShell)

```powershell
# 1. Project and virtual environment
cd D:\Karya
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Configuration
Copy-Item .env.example .env
#   Edit .env: set SECRET_KEY and your MySQL credentials.

# 3. Database (schema.sql creates task_manager_db and the demo data)
#    Replace the mysql.exe path with your MySQL installation.
Get-Content schema.sql -Raw |
  & "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" -u root -p --default-character-set=utf8mb4

# 4. Run
python app.py
```

Open <http://127.0.0.1:5001> and sign in with `demo@karya.app` / `Demo@123`.

> Linux/macOS: same steps with `source .venv/bin/activate` and
> `mysql -u root -p < schema.sql`.

### Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | dev-only value | Flask session signing — set a long random string. |
| `FLASK_DEBUG` | `1` | Debug flag for local development. |
| `MYSQL_HOST` / `MYSQL_PORT` | `127.0.0.1` / `3306` | MySQL location. |
| `MYSQL_USER` / `MYSQL_PASSWORD` | `root` / empty | MySQL credentials. |
| `MYSQL_DB` | `task_manager_db` | Development database. |
| `MYSQL_TEST_DB` | `task_manager_test_db` | Database rebuilt by the pytest suite. |
| `SESSION_COOKIE_SECURE` | `0` | Set to `1` behind HTTPS. |

The app runs on port **5001** (`app.py`) so it can coexist with other local
services on 5000.

---

## Tests

The suite creates and rebuilds `task_manager_test_db` from `schema.sql` before
every test, then exercises the real Flask app and MySQL:

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

Coverage includes authentication and CSRF, project/task permissions,
dependency-cycle prevention, blocked completion, Kanban status persistence,
workload maths, the risk formula, all five reports and CSV output, and a
before/after table snapshot proving the simulator writes nothing.

**Verified result: 64 passed.** JavaScript syntax is checked with
`node --check static/js/*.js` and Python with `python -m compileall karyas app.py`.

---

## Project layout

```
Karya/
├─ app.py                     # Flask entry point (127.0.0.1:5001)
├─ schema.sql                 # Schema + demo dataset (relative dates)
├─ requirements.txt
├─ .env.example
├─ karyas/
│  ├─ __init__.py             # App factory, JSON provider, CSRF hook, errors
│  ├─ db.py                   # PyMySQL helpers and transactions
│  ├─ security.py             # Sessions, CSRF, login/manager decorators
│  ├─ utils.py                # Validation and parsing helpers
│  ├─ constants.py            # Status/priority enums and labels
│  ├─ blueprints/             # auth, core, dashboard, projects, tasks,
│  │                          # team, pulse, reports
│  └─ services/               # permissions, tasks, projects, workload,
│                             # dependencies, risk, simulator, activity
├─ templates/                 # base shell + one template per page
├─ static/
│  ├─ css/                    # base, layout, pages-core, pages-insights, auth
│  ├─ js/                     # core + one module per page + shared task UI
│  ├─ vendor/                 # chart.umd.min.js, lucide.min.js
│  └─ img/logo.svg
└─ tests/                     # pytest suite + per-test database fixture
```

---

## Database schema

Eight InnoDB tables, all foreign keys declared, indexed where filtered or
joined, and CHECK constraints on dates, capacity and email shape:

| Table | Purpose |
| --- | --- |
| `users` | Accounts, role (`manager`/`member`), scrypt password hash, capacity, avatar, soft `is_active`. |
| `projects` | Name, description, start/deadline, status, owning manager. |
| `project_members` | Project-specific membership and project role; unique `(project_id, user_id)`. |
| `tasks` | Project task with assignee, status, priority, dates, estimate/actual hours. |
| `task_dependencies` | Directed prerequisite edges; unique pair, no self-edges. |
| `task_comments` | Discussion per task. |
| `activity_logs` | Project/task audit trail written in the same transaction as the change. |
| `notifications` | Per-user in-app notifications with read state. |

Seed data is relative to `CURDATE()` so the demo always contains overdue work,
live deadlines and real capacity pressure: **8 users, 6 projects, 40 tasks,
15 dependencies**, plus comments, activity and notifications.

Key demo facts:

- Project 1 **Nova Commerce Platform** is the Pulse showcase: 13 tasks, 4 blocked,
  3 overdue, two overloaded engineers and a high risk score.
- Aarav (demo) manages Nova, Atlas and Quantum; Priya manages Helios, Orion and Vertex.
- Orion is completed and therefore low risk; Vertex is on hold with medium risk.

---

## Roles and permissions

| Capability | Workspace manager | Project manager (owner or `manager` membership) | Member |
| --- | --- | --- | --- |
| View projects | All projects | Their projects | Only projects they belong to |
| Create projects | Yes | — | No |
| Edit/delete project, manage members | — | Yes (their project only) | No |
| Create/edit/delete tasks, dependencies | — | Yes (their project only) | No |
| Update status / actual hours of own task | Yes | Yes | Yes (own tasks only) |
| Comment | On visible projects | Yes | Yes |
| Team administration | Yes | — | No |
| Run Pulse simulator | — | Yes (their project only) | No |

Every rule is enforced in Flask via `services/permissions.py`; hiding a button
is presentation only. Additional guards:

- A task cannot be completed while any dependency is unfinished (409 + blocker list).
- A dependency set that would close a cycle is rejected before writing (DFS check).
- Deleting a task is blocked while other tasks depend on it.
- Removing a member is blocked while they own open tasks in that project.
- Deactivating a member is blocked while they manage projects or own open tasks.
- Turning a project `completed` requires all its tasks to be complete.
- Deleting a project with tasks requires typing its exact name.

Security: Werkzeug scrypt password hashing, fresh signed sessions on login,
`SameSite=Lax` cookies, custom CSRF token in the `X-CSRF-Token` header on every
non-GET request, parameterised SQL everywhere, and CSV formula-injection
escaping on export.

---

## Karya Pulse

All four modules read the live database; only the simulator is interactive and
it is strictly read-only.

### 1. Workload intelligence

- Active hours = sum of `estimated_hours` for unfinished tasks. Completed work is excluded.
- Utilisation = active hours ÷ weekly capacity × 100, where capacity is the
  member's saved value or a shared override (default full-time week = 40 h).
- Classification: **> 100% overloaded**, **60–100% balanced**, **< 60% underutilised**.
- The heatmap renders ten cells per person; each filled cell is 10% of capacity.
- Reassignment suggestions consider only current, active project members. A
  candidate must not be overloaded, must have enough real remaining hours for
  the whole task, and must stay at or under 100% afterwards. The lowest
  resulting utilisation wins. Project managers are excluded as targets because
  they coordinate delivery rather than absorb execution work.
- Each suggestion shows the exact before/after percentages and remaining hours;
  nothing is moved automatically.

### 2. Dependency intelligence

- The stored graph is `task → prerequisite`; arrows in the UI point from a
  prerequisite to its dependent task.
- Kahn's algorithm computes longest-path levels for a readable left-to-right
  layout and doubles as a cycle detector.
- **Blocked** = unfinished task with at least one unfinished dependency.
  **Blocking** = unfinished task with unfinished downstream dependents.
- Downstream reach is computed with an iterative DFS (no recursion limits),
  and the UI lists exactly which blocked tasks and which downstream tasks exist.

### 3. Risk intelligence

A 0–100 score with published weights, computed from open work only:

```
overdue  = 40% × min(100, overdue_ratio  × 200)
blocked  = 35% × min(100, blocked_ratio  × 250)
workload = 25% × min(100, overload_ratio × 200)
score    = round(overdue + blocked + workload, 1)

Low < 35   Medium < 65   High ≥ 65
```

- Ratios use open (unfinished) tasks; workload uses members who have active work.
- Saturation multipliers (2×/2.5×/2×) make severe pressure visible even on small teams.
- The UI shows each factor's weight, ratio, earned points and plain-language
  reasons, plus the contributing tasks and recommended actions. No randomness,
  no model inference.

### 4. What-if simulator (read-only)

Scenarios: delay a task, change a deadline, reassign a task, increase estimated
duration. The server recomputes the schedule over the real dependency graph:

- Duration = `ceil(estimated_hours / 8)` calendar days, minimum 1.
- Start ≥ max(project start, today, task start) and the day after the latest
  dependency finish.
- Finish = max(effort finish, due date); the due date is treated as a committed target.
- Projected completion = latest finish among unfinished tasks.
- Reassignment never speeds work up: if the new owner ends above 100%
  utilisation, duration grows by 25% per full 100% of overload.
- Results include completion impact in days, deadline buffer before/after,
  affected downstream tasks, workload changes and the full assumption list.

The handler performs SELECTs and arithmetic only. The test suite hashes every
table before and after four scenarios and asserts the hashes are unchanged.

---

## API overview

All endpoints return JSON and require a signed-in session unless noted.
Non-GET requests need `X-CSRF-Token`.

| Area | Endpoints |
| --- | --- |
| Auth | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`, `PUT /api/auth/profile`, `POST /api/auth/password` (plus browser-friendly `GET /logout`) |
| Meta | `GET /api/meta`, `GET /api/users`, `GET /api/search`, `GET /api/activity` |
| Notifications | `GET /api/notifications`, `POST /api/notifications/<id>/read`, `POST /api/notifications/read-all` |
| Dashboard | `GET /api/dashboard` (optional `project_id`, `weeks`) |
| Projects | `GET/POST /api/projects`, `GET/PUT/DELETE /api/projects/<id>`, `GET/PUT /api/projects/<id>/members`, `POST /api/projects/<id>/members`, `DELETE /api/projects/<id>/members/<user_id>` |
| Tasks | `GET/POST /api/tasks`, `GET/PUT/DELETE /api/tasks/<id>`, `PATCH /api/tasks/<id>/status`, `GET/POST /api/tasks/<id>/comments`, `POST/DELETE /api/tasks/<id>/dependencies[/<dep_id>]` |
| Team | `GET/POST /api/team`, `PUT/DELETE /api/team/<id>` |
| Pulse | `GET /api/pulse/workload`, `GET /api/pulse/dependencies`, `GET /api/pulse/risk`, `POST /api/pulse/simulate` |
| Reports | `GET /api/reports?type=…`, `GET /api/reports/export?type=…` |

Report types: `project_completion`, `task_status`, `team_workload`,
`overdue_tasks`, `project_risk`. CSV exports honour the same project scope and
include a UTF-8 BOM for Excel.

---

## Frontend notes

- Multi-page shell: Jinja renders the sidebar/topbar and each page includes its
  own JavaScript module, guarded by `document.body.dataset.page`.
- Shared task detail/create/edit modal lives in `static/js/task-ui.js` and is
  reused by My Tasks, Kanban and project detail.
- `static/js/core.js` provides the CSRF-aware fetch wrapper, toasts, stacked
  modals, tooltips/popovers, global search, notifications and Lucide refresh.
- CSS is split into focused modules imported by `styles.css`.
- Responsive down to mobile with an off-canvas sidebar; no tilt effects or
  decorative gradients that fight the data.

---

## Honest limitations

- Scheduling uses calendar days; weekends and holidays are not modelled.
- Weekly capacity is compared with the sum of open estimates, not time-phased
  week by week.
- Simulations are point estimates from current task fields — they are not
  Monte Carlo forecasts and are never presented as AI.
- Notifications are in-app only; no email delivery is configured.
- The development server is Flask's built-in server; use a WSGI server for production.
- Seed dates are relative to the import date, so re-import `schema.sql` if the
  demo data drifts far into the past.
