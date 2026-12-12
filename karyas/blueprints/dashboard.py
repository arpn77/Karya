"""Dashboard page and database-backed analytics endpoint."""
from __future__ import annotations

from datetime import date, timedelta

from flask import Blueprint, jsonify, render_template, request

from .. import db
from ..constants import PRIORITIES, TASK_STATUSES, TASK_STATUS_LABELS
from ..security import get_current_user, login_required
from ..services.permissions import accessible_project_ids, can_view_project
from ..services.risk import compute_project_risk
from ..services.workload import calculate_workload

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.get("/")
@login_required
def index():
    return render_template("dashboard.html", page_title="Dashboard", active_page="dashboard")


def _scope_sql(alias: str, accessible: list[int] | None, project_id: int | None):
    if project_id:
        return f" AND {alias}.id = %s", [project_id]
    if accessible is None:
        return "", []
    if not accessible:
        return " AND 1 = 0", []
    placeholders = ",".join(["%s"] * len(accessible))
    return f" AND {alias}.id IN ({placeholders})", list(accessible)


@dashboard_bp.get("/api/dashboard")
@login_required
def api_dashboard():
    user = get_current_user()
    accessible = accessible_project_ids(user)
    project_id = request.args.get("project_id", type=int)
    weeks = request.args.get("weeks", default=6, type=int)
    weeks = max(4, min(12, weeks or 6))
    if project_id and not can_view_project(user, project_id):
        return jsonify({"error": "You do not have access to this project."}), 403

    filter_projects = []
    if accessible is None:
        filter_projects = db.query_all(
            "SELECT id, name, status, deadline FROM projects ORDER BY name"
        )
    elif accessible:
        placeholders = ",".join(["%s"] * len(accessible))
        filter_projects = db.query_all(
            f"SELECT id, name, status, deadline FROM projects WHERE id IN ({placeholders}) ORDER BY name",
            tuple(accessible),
        )

    clue, cparams = _scope_sql("p", accessible, project_id)
    project_rows = db.query_all(
        f"""SELECT p.id, p.name, p.status, p.deadline, p.manager_id,
                   (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id) AS total_tasks,
                   (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id
                      AND t.status = 'completed') AS completed_tasks
            FROM projects p WHERE 1=1{clue}
            ORDER BY p.deadline ASC""",
        tuple(cparams),
    )
    projects = []
    risk_by_project = {}
    for row in project_rows:
        total = int(row["total_tasks"] or 0)
        completed = int(row["completed_tasks"] or 0)
        risk = compute_project_risk(row["id"])
        risk_by_project[row["id"]] = risk
        projects.append({
            "id": row["id"],
            "name": row["name"],
            "status": row["status"],
            "deadline": row["deadline"],
            "progress": round(completed / total * 100) if total else 0,
            "total_tasks": total,
            "completed_tasks": completed,
            "risk_level": risk["level"],
            "risk_score": risk["score"],
        })

    project_stats = db.query_one(
        f"""SELECT COUNT(*) AS total,
                   COALESCE(SUM(p.status = 'active'), 0) AS active,
                   COALESCE(SUM(p.status = 'completed'), 0) AS completed,
                   COALESCE(SUM(p.status = 'planning'), 0) AS planning,
                   COALESCE(SUM(p.status = 'on_hold'), 0) AS on_hold
            FROM projects p WHERE 1=1{clue}""",
        tuple(cparams),
    )
    task_stats = db.query_one(
        f"""SELECT COUNT(*) AS total,
                   COALESCE(SUM(t.status = 'completed'), 0) AS completed,
                   COALESCE(SUM(t.status <> 'completed'), 0) AS pending,
                   COALESCE(SUM(t.status <> 'completed' AND t.due_date < CURDATE()), 0) AS overdue
            FROM tasks t JOIN projects p ON p.id = t.project_id
            WHERE 1=1{clue}""",
        tuple(cparams),
    )
    team_row = db.query_one(
        f"""SELECT COUNT(DISTINCT pm.user_id) AS team_size
            FROM project_members pm JOIN projects p ON p.id = pm.project_id
            JOIN users u ON u.id = pm.user_id
            WHERE u.is_active = 1{clue}""",
        tuple(cparams),
    )
    my_row = db.query_one(
        f"""SELECT COUNT(*) AS mine
            FROM tasks t JOIN projects p ON p.id = t.project_id
            WHERE t.assigned_to = %s AND t.status <> 'completed'{clue}""",
        (user["id"], *cparams),
    )

    total_tasks = int(task_stats["total"] or 0)
    completed_tasks = int(task_stats["completed"] or 0)
    stats = {
        "total_projects": int(project_stats["total"] or 0),
        "active_projects": int(project_stats["active"] or 0),
        "completed_projects": int(project_stats["completed"] or 0),
        "planning_projects": int(project_stats["planning"] or 0),
        "on_hold_projects": int(project_stats["on_hold"] or 0),
        "total_tasks": total_tasks,
        "completed_tasks": completed_tasks,
        "pending_tasks": int(task_stats["pending"] or 0),
        "overdue_tasks": int(task_stats["overdue"] or 0),
        "completion_percentage": round(completed_tasks / total_tasks * 100) if total_tasks else 0,
        "team_size": int(team_row["team_size"] or 0),
        "my_open_tasks": int(my_row["mine"] or 0),
    }

    status_rows = db.query_all(
        f"""SELECT t.status, COUNT(*) AS count
            FROM tasks t JOIN projects p ON p.id = t.project_id
            WHERE 1=1{clue} GROUP BY t.status""",
        tuple(cparams),
    )
    status_counts = {row["status"]: int(row["count"]) for row in status_rows}
    status_chart = [
        {"key": key, "label": TASK_STATUS_LABELS[key], "count": status_counts.get(key, 0)}
        for key in TASK_STATUSES
    ]
    priority_rows = db.query_all(
        f"""SELECT t.priority, COUNT(*) AS count
            FROM tasks t JOIN projects p ON p.id = t.project_id
            WHERE 1=1{clue} GROUP BY t.priority""",
        tuple(cparams),
    )
    priority_counts = {row["priority"]: int(row["count"]) for row in priority_rows}
    priority_chart = [
        {"key": key, "label": key.title(), "count": priority_counts.get(key, 0)}
        for key in PRIORITIES
    ]

    # Weekly completion trend (real completed-task updates, not hardcoded).
    trend_start = date.today() - timedelta(weeks=weeks - 1)
    trend_start -= timedelta(days=trend_start.weekday())
    completed_rows = db.query_all(
        f"""SELECT t.updated_at FROM tasks t JOIN projects p ON p.id = t.project_id
            WHERE t.status = 'completed' AND t.updated_at >= %s{clue}""",
        (trend_start, *cparams),
    )
    buckets = []
    labels = []
    for index in range(weeks):
        start = trend_start + timedelta(weeks=index)
        end = start + timedelta(days=6)
        buckets.append({"start": start, "end": end, "count": 0})
        labels.append(start.strftime("%b %d"))
    for row in completed_rows:
        stamp = row["updated_at"].date()
        for bucket in buckets:
            if bucket["start"] <= stamp <= bucket["end"]:
                bucket["count"] += 1
                break
    trend = {
        "labels": labels,
        "completed": [bucket["count"] for bucket in buckets],
    }

    workload = _workload_for_scope(accessible, project_id)
    upcoming = _upcoming_deadlines(accessible, project_id)

    activity_rows = db.query_all(
        f"""SELECT a.id, a.action, a.details, a.created_at, a.project_id, a.task_id,
                   u.name AS user_name, u.avatar_color, p.name AS project_name,
                   t.title AS task_title
            FROM activity_logs a
            LEFT JOIN users u ON u.id = a.user_id
            LEFT JOIN projects p ON p.id = a.project_id
            LEFT JOIN tasks t ON t.id = a.task_id
            WHERE 1=1{clue}
            ORDER BY a.created_at DESC LIMIT 8""",
        tuple(cparams),
    )

    risk_alerts = []
    for project in projects:
        risk = risk_by_project[project["id"]]
        if risk["level"] in {"high", "medium"}:
            risk_alerts.append({
                "project_id": project["id"],
                "project_name": project["name"],
                "score": risk["score"],
                "level": risk["level"],
                "label": risk["label"],
                "reason": risk["reasons"][0],
                "overdue_tasks": risk["metrics"]["overdue_tasks"],
                "blocked_tasks": risk["metrics"]["blocked_tasks"],
            })
    risk_alerts.sort(key=lambda row: row["score"], reverse=True)

    return jsonify({
        "stats": stats,
        "filter_projects": filter_projects,
        "projects": projects[:8],
        "charts": {
            "status": status_chart,
            "priority": priority_chart,
            "trend": trend,
        },
        "workload": workload,
        "upcoming_deadlines": upcoming,
        "recent_activity": activity_rows,
        "risk_alerts": risk_alerts[:4],
        "scope": {"project_id": project_id, "weeks": weeks},
    })


def _workload_for_scope(accessible: list[int] | None, project_id: int | None) -> list[dict]:
    if project_id:
        members = db.query_all(
            """SELECT u.id, u.name, u.job_title, u.avatar_color, u.weekly_capacity
               FROM project_members pm JOIN users u ON u.id = pm.user_id
               WHERE pm.project_id = %s AND u.is_active = 1""",
            (project_id,),
        )
        tasks = db.query_all(
            """SELECT id, title, status, priority, assigned_to, estimated_hours, due_date
               FROM tasks WHERE project_id = %s AND status <> 'completed'""",
            (project_id,),
        )
    else:
        clause = ""
        params: tuple = ()
        if accessible is not None:
            if not accessible:
                return []
            placeholders = ",".join(["%s"] * len(accessible))
            clause = f" AND pm.project_id IN ({placeholders})"
            params = tuple(accessible)
        members = db.query_all(
            f"""SELECT DISTINCT u.id, u.name, u.job_title, u.avatar_color, u.weekly_capacity
                FROM project_members pm JOIN users u ON u.id = pm.user_id
                WHERE u.is_active = 1{clause}""",
            params,
        )
        task_clause = ""
        task_params: tuple = ()
        if accessible is not None:
            placeholders = ",".join(["%s"] * len(accessible))
            task_clause = f" AND project_id IN ({placeholders})"
            task_params = tuple(accessible)
        tasks = db.query_all(
            f"""SELECT id, title, status, priority, assigned_to, estimated_hours, due_date
                FROM tasks WHERE status <> 'completed'{task_clause}""",
            task_params,
        )
    result = calculate_workload(members, tasks, generate_suggestions=False)
    return result["members"][:6]


def _upcoming_deadlines(accessible: list[int] | None, project_id: int | None) -> list[dict]:
    where = ["t.status <> 'completed'", "t.due_date IS NOT NULL", "t.due_date >= CURDATE()",
             "t.due_date <= DATE_ADD(CURDATE(), INTERVAL 14 DAY)"]
    params: list = []
    if project_id:
        where.append("t.project_id = %s")
        params.append(project_id)
    elif accessible is not None:
        if not accessible:
            return []
        where.append(f"t.project_id IN ({','.join(['%s'] * len(accessible))})")
        params.extend(accessible)
    rows = db.query_all(
        f"""SELECT t.id, t.title, t.due_date, t.priority, t.status, t.estimated_hours,
                   p.id AS project_id, p.name AS project_name,
                   u.name AS assignee_name, u.avatar_color AS assignee_color
            FROM tasks t JOIN projects p ON p.id = t.project_id
            LEFT JOIN users u ON u.id = t.assigned_to
            WHERE {' AND '.join(where)}
            ORDER BY t.due_date ASC LIMIT 6""",
        tuple(params),
    )
    for row in rows:
        row["days_remaining"] = (row["due_date"] - date.today()).days
    return rows
