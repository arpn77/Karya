"""Reports page, JSON previews and CSV exports."""
from __future__ import annotations

import csv
import io
from datetime import date, datetime

from flask import Blueprint, Response, jsonify, render_template, request

from .. import db
from ..constants import TASK_STATUSES, TASK_STATUS_LABELS
from ..security import get_current_user, login_required
from ..services.permissions import accessible_project_ids, can_view_project
from ..services.projects import list_projects
from ..services.risk import compute_project_risk
from ..services.workload import calculate_workload
from ..utils import ValidationError, parse_int

reports_bp = Blueprint("reports", __name__)

REPORT_TYPES = {
    "project_completion": "Project completion",
    "task_status": "Task status",
    "team_workload": "Team workload",
    "overdue_tasks": "Overdue tasks",
    "project_risk": "Project risk",
}


@reports_bp.get("/reports")
@login_required
def reports_page():
    return render_template("reports.html", page_title="Reports", active_page="reports")


@reports_bp.get("/api/reports")
@login_required
def report_preview():
    user = get_current_user()
    report_type = request.args.get("type", "project_completion")
    if report_type not in REPORT_TYPES:
        raise ValidationError("Unknown report type.")
    project_id = _project_arg(user)
    data = _build_report(user, report_type, project_id)
    return jsonify(data)


@reports_bp.get("/api/reports/export")
@login_required
def export_report():
    user = get_current_user()
    report_type = request.args.get("type", "project_completion")
    if report_type not in REPORT_TYPES:
        raise ValidationError("Unknown report type.")
    project_id = _project_arg(user)
    data = _build_report(user, report_type, project_id)

    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow([column["label"] for column in data["columns"]])
    for row in data["rows"]:
        writer.writerow([_csv_safe(row.get(column["key"], "")) for column in data["columns"]])
    filename = f"karya_{report_type}_{date.today().isoformat()}.csv"
    return Response(
        "\ufeff" + buffer.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _project_arg(user) -> int | None:
    project_id = parse_int(request.args.get("project_id"), "Project")
    if project_id and not can_view_project(user, project_id):
        from flask import abort
        abort(403)
    return project_id


def _csv_safe(value):
    """Prevent spreadsheet formula injection while keeping numbers numeric."""
    if isinstance(value, str) and value[:1] in {"=", "+", "-", "@"}:
        return "'" + value
    return value


def _scope(user, project_id: int | None):
    accessible = accessible_project_ids(user)
    if project_id:
        return [project_id]
    return accessible


def _build_report(user, report_type: str, project_id: int | None) -> dict:
    if report_type == "project_completion":
        rows = _project_completion_rows(user, project_id)
        columns = [
            {"key": "project", "label": "Project"},
            {"key": "manager", "label": "Manager"},
            {"key": "status", "label": "Status"},
            {"key": "deadline", "label": "Deadline"},
            {"key": "total_tasks", "label": "Tasks"},
            {"key": "completed_tasks", "label": "Completed"},
            {"key": "progress", "label": "Progress %"},
            {"key": "risk_level", "label": "Risk"},
        ]
    elif report_type == "task_status":
        rows = _task_status_rows(user, project_id)
        columns = [
            {"key": "project", "label": "Project"},
            {"key": "status", "label": "Status"},
            {"key": "count", "label": "Tasks"},
            {"key": "share", "label": "Share of project %"},
        ]
    elif report_type == "team_workload":
        rows = _team_workload_rows(user, project_id)
        columns = [
            {"key": "member", "label": "Member"},
            {"key": "role", "label": "Role"},
            {"key": "active_tasks", "label": "Active tasks"},
            {"key": "active_hours", "label": "Active hours"},
            {"key": "capacity", "label": "Weekly capacity"},
            {"key": "utilization", "label": "Utilization %"},
            {"key": "status", "label": "Workload"},
        ]
    elif report_type == "overdue_tasks":
        rows = _overdue_rows(user, project_id)
        columns = [
            {"key": "project", "label": "Project"},
            {"key": "task", "label": "Task"},
            {"key": "assignee", "label": "Assignee"},
            {"key": "priority", "label": "Priority"},
            {"key": "status", "label": "Status"},
            {"key": "due_date", "label": "Due date"},
            {"key": "days_overdue", "label": "Days overdue"},
        ]
    else:
        rows = _risk_rows(user, project_id)
        columns = [
            {"key": "project", "label": "Project"},
            {"key": "score", "label": "Risk score"},
            {"key": "level", "label": "Risk level"},
            {"key": "overdue_tasks", "label": "Overdue"},
            {"key": "blocked_tasks", "label": "Blocked"},
            {"key": "overloaded_members", "label": "Overloaded members"},
            {"key": "primary_reason", "label": "Primary reason"},
        ]

    return {
        "type": report_type,
        "title": REPORT_TYPES[report_type],
        "project_id": project_id,
        "columns": columns,
        "rows": rows,
        "row_count": len(rows),
        "summary": _summary(rows, report_type),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }


def _project_completion_rows(user, project_id: int | None) -> list[dict]:
    projects = list_projects(accessible_ids=_scope(user, project_id))
    return [
        {
            "project": row["name"],
            "manager": row["manager_name"],
            "status": row["status"].replace("_", " ").title(),
            "deadline": row["deadline"].isoformat(),
            "total_tasks": row["total_tasks"],
            "completed_tasks": row["completed_tasks"],
            "progress": row["progress"],
            "risk_level": row["risk_level"].title(),
        }
        for row in projects
    ]


def _task_status_rows(user, project_id: int | None) -> list[dict]:
    accessible = _scope(user, project_id)
    params: list = []
    clause = ""
    if accessible is not None:
        if not accessible:
            return []
        clause = f" AND p.id IN ({','.join(['%s'] * len(accessible))})"
        params.extend(accessible)
    rows = db.query_all(
        f"""SELECT p.name AS project, t.status, COUNT(*) AS count
            FROM projects p LEFT JOIN tasks t ON t.project_id = p.id
            WHERE 1=1{clause}
            GROUP BY p.id, p.name, t.status
            ORDER BY p.name""",
        tuple(params),
    )
    counts: dict[str, dict] = {}
    for row in rows:
        counts.setdefault(row["project"], {})[row["status"] or "none"] = int(row["count"])
    output = []
    for project_name, statuses in counts.items():
        total = sum(value for key, value in statuses.items() if key in TASK_STATUSES)
        for status in TASK_STATUSES:
            count = statuses.get(status, 0)
            output.append({
                "project": project_name,
                "status": TASK_STATUS_LABELS[status],
                "count": count,
                "share": round(count / total * 100, 1) if total else 0,
            })
    return output


def _team_workload_rows(user, project_id: int | None) -> list[dict]:
    if project_id:
        members = db.query_all(
            """SELECT DISTINCT u.id, u.name, u.job_title, u.weekly_capacity
               FROM project_members pm JOIN users u ON u.id = pm.user_id
               WHERE pm.project_id = %s AND u.is_active = 1 ORDER BY u.name""",
            (project_id,),
        )
        tasks = db.query_all(
            """SELECT id, title, status, priority, assigned_to, estimated_hours, due_date
               FROM tasks WHERE project_id = %s AND status <> 'completed'""",
            (project_id,),
        )
    else:
        accessible = _scope(user, None)
        member_clause = ""
        task_clause = ""
        params: tuple = ()
        task_params: tuple = ()
        if accessible is not None:
            if not accessible:
                return []
            placeholders = ",".join(["%s"] * len(accessible))
            member_clause = f" AND pm.project_id IN ({placeholders})"
            task_clause = f" AND project_id IN ({placeholders})"
            params = tuple(accessible)
            task_params = tuple(accessible)
        members = db.query_all(
            f"""SELECT DISTINCT u.id, u.name, u.job_title, u.weekly_capacity
                FROM project_members pm JOIN users u ON u.id = pm.user_id
                WHERE u.is_active = 1{member_clause} ORDER BY u.name""",
            params,
        )
        tasks = db.query_all(
            f"""SELECT id, title, status, priority, assigned_to, estimated_hours, due_date
                FROM tasks WHERE status <> 'completed'{task_clause}""",
            task_params,
        )
    result = calculate_workload(members, tasks, generate_suggestions=False)
    return [
        {
            "member": row["name"],
            "role": row["job_title"] or "Team Member",
            "active_tasks": row["task_count"],
            "active_hours": row["active_hours"],
            "capacity": row["capacity"],
            "utilization": row["utilization"],
            "status": row["status"].title(),
        }
        for row in result["members"]
    ]


def _overdue_rows(user, project_id: int | None) -> list[dict]:
    where = ["t.status <> 'completed'", "t.due_date < CURDATE()"]
    params: list = []
    if project_id:
        where.append("t.project_id = %s")
        params.append(project_id)
    else:
        accessible = accessible_project_ids(user)
        if accessible is not None:
            if not accessible:
                return []
            where.append(f"t.project_id IN ({','.join(['%s'] * len(accessible))})")
            params.extend(accessible)
    rows = db.query_all(
        f"""SELECT t.title, t.priority, t.status, t.due_date, p.name AS project,
                   COALESCE(u.name, 'Unassigned') AS assignee
            FROM tasks t JOIN projects p ON p.id = t.project_id
            LEFT JOIN users u ON u.id = t.assigned_to
            WHERE {' AND '.join(where)}
            ORDER BY t.due_date ASC""",
        tuple(params),
    )
    today = date.today()
    return [
        {
            "project": row["project"],
            "task": row["title"],
            "assignee": row["assignee"],
            "priority": row["priority"].title(),
            "status": TASK_STATUS_LABELS[row["status"]],
            "due_date": row["due_date"].isoformat(),
            "days_overdue": (today - row["due_date"]).days,
        }
        for row in rows
    ]


def _risk_rows(user, project_id: int | None) -> list[dict]:
    projects = list_projects(accessible_ids=_scope(user, project_id))
    rows = []
    for project in projects:
        risk = compute_project_risk(project["id"])
        rows.append({
            "project": project["name"],
            "score": risk["score"],
            "level": risk["label"],
            "overdue_tasks": risk["metrics"]["overdue_tasks"],
            "blocked_tasks": risk["metrics"]["blocked_tasks"],
            "overloaded_members": risk["metrics"]["overloaded_members"],
            "primary_reason": risk["reasons"][0],
        })
    rows.sort(key=lambda row: row["score"], reverse=True)
    return rows


def _summary(rows: list[dict], report_type: str) -> dict:
    if not rows:
        return {"rows": 0}
    if report_type == "project_completion":
        return {
            "projects": len(rows),
            "average_progress": round(sum(row["progress"] for row in rows) / len(rows), 1),
            "completed_projects": sum(1 for row in rows if row["status"] == "Completed"),
        }
    if report_type == "overdue_tasks":
        return {
            "overdue_tasks": len(rows),
            "oldest_days": max(row["days_overdue"] for row in rows),
        }
    if report_type == "project_risk":
        return {
            "projects": len(rows),
            "high_risk": sum(1 for row in rows if row["level"] == "High Risk"),
            "average_score": round(sum(row["score"] for row in rows) / len(rows), 1),
        }
    if report_type == "team_workload":
        return {
            "members": len(rows),
            "active_hours": round(sum(row["active_hours"] for row in rows), 1),
            "overloaded": sum(1 for row in rows if row["status"] == "Overloaded"),
        }
    return {"rows": len(rows)}
