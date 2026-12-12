# Mission: Build Karya - Intelligent Task & Project Management System

## M1: Environment & Foundation | status: completed
### T1.1: Verify tooling and initialize MySQL | status: completed
- [x] S1.1.1: Check Python/pip and install Flask, PyMySQL, pytest, python-dotenv
- [x] S1.1.2: Initialize local MySQL data dir and start server on 3306
- [x] S1.1.3: Confirm database connectivity

### T1.2: Architecture & schema | status: completed
- [x] S1.2.1: Write schema.sql (8 tables, constraints, indexes, seeded demo data)
- [x] S1.2.2: Write config, app factory, db helpers, CSRF, auth decorators
- [x] S1.2.3: Create requirements.txt, .env.example, .gitignore

## M2: Backend API | status: completed
### T2.1: Authentication, team, projects | status: completed
- [x] S2.1.1: Auth register/login/logout/profile/password + permissions
- [x] S2.1.2: Project CRUD, members, filters, search
- [x] S2.1.3: Team member management APIs
### T2.2: Tasks, comments, activity, notifications | status: completed
- [x] S2.2.1: Task CRUD, filters, sorting, assignment
- [x] S2.2.2: Comments, activity log, notifications, global search
- [x] S2.2.3: Kanban status API with dependency blocking
### T2.3: Karya Pulse services | status: completed
- [x] S2.3.1: Workload intelligence + reassignment suggestions
- [x] S2.3.2: Dependency graph/DFS + cycle detection
- [x] S2.3.3: What-if simulator (read-only, topo scheduling)
- [x] S2.3.4: Risk engine (documented weights)
### T2.4: Dashboard & reports | status: completed
- [x] S2.4.1: Dashboard stats/charts/risk alerts
- [x] S2.4.2: Reports + CSV exports

## M3: Frontend | status: completed
### T3.1: Design system & shell | status: completed
- [x] S3.1.1: CSS design system, responsive sidebar/topbar, components (base/layout/pages-core/pages-insights/auth modules; visual screenshots reviewed)
- [x] S3.1.2: Auth pages, base shell, JS core (api, toast, modal, search) (`core.js`, `auth.js`, login/register templates)
### T3.2: Pages | status: completed
- [x] S3.2.1: Dashboard with Chart.js (widgets + trend/status/priority charts rendered in headless Chrome)
- [x] S3.2.2: Projects + project detail (6 cards, 4 tabs, 13 tasks)
- [x] S3.2.3: My Tasks + Kanban drag/drop (40 rows, 13 draggable cards, blocked completion rejected)
- [x] S3.2.4: Team, Settings (8 member cards, prefilled profile form)
- [x] S3.2.5: Karya Pulse (4 modules) (heatmap, suggestions, dependency graph, risk, simulator verified)
- [x] S3.2.6: Reports (rows + risk tab + CSV export verified)

## M4: Verification | status: completed
### T4.1: Tests | status: completed
- [x] S4.1.1: pytest suite covering auth, CRUD, dependencies, kanban, pulse, simulation read-only (tests/conftest.py + 6 modules)
- [x] S4.1.2: Run suite, fix failures (`64 passed in 27.71s`)
### T4.2: Runtime verification | status: completed
- [x] S4.2.1: Start server on 5001, smoke-test all APIs/pages (test-client E2E + headless Chrome CDP pass)
- [x] S4.2.2: Documentation (README) and final report (README.md written; compileall + node --check pass)
