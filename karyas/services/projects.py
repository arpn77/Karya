"""Project queries with computed progress, membership and risk summaries."""
from __future__ import annotations

from .. import db
from ..utils import ValidationError, parse_sort

PROJECT_SORTS = {
    "deadline": ("p.deadline", "ASC"),
    "created": ("p.created_at", "DESC"),
    "name": ("p.name", "ASC"),
}


def get_project(project_id: int) -> dict | None:
    row = db.query_one(
        """SELECT p.*, u.name AS manager_name, u.avatar_color AS manager_color,
                  u.email AS manager_email,
                  (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id) AS total_tasks,
                  (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id
                     AND t.status = 'completed') AS completed_tasks,
                  (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id
                     AND t.status <> 'completed' AND t.due_date < CURDATE()) AS overdue_tasks
           FROM projects p JOIN users u ON u.id = p.manager_id
           WHERE p.id = %s""",
        (project_id,),
    )
    if not row:
        return None
    total = int(row["total_tasks"] or 0)
    completed = int(row["completed_tasks"] or 0)
    row["progress"] = round(completed / total * 100) if total else (
        100 if row["status"] == "completed" else 0
    )
    row["overdue_tasks"] = int(row["overdue_tasks"] or 0)
    row["total_tasks"] = total
    row["completed_tasks"] = completed
    return row


def list_projects(*, accessible_ids: list[int] | None = None, status: str | None = None,
                  search: str | None = None, sort: str | None = None) -> list[dict]:
    where = []
    params: list = []
    if accessible_ids is not None:
        if not accessible_ids:
            return []
        where.append(f"p.id IN ({','.join(['%s'] * len(accessible_ids))})")
        params.extend(accessible_ids)
    if status:
        where.append("p.status = %s")
        params.append(status)
    if search:
        where.append("(p.name LIKE %s OR p.description LIKE %s)")
        term = f"%{search}%"
        params.extend([term, term])
    clause = f" WHERE {' AND '.join(where)}" if where else ""
    column, direction = parse_sort(sort, PROJECT_SORTS, "deadline")
    rows = db.query_all(
        f"""SELECT p.*, u.name AS manager_name, u.avatar_color AS manager_color,
                   (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id) AS total_tasks,
                   (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id
                      AND t.status = 'completed') AS completed_tasks,
                   (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id
                      AND t.status <> 'completed' AND t.due_date < CURDATE()) AS overdue_tasks
            FROM projects p JOIN users u ON u.id = p.manager_id
            {clause} ORDER BY {column} {direction}""",
        tuple(params),
    )
    if not rows:
        return []
    ids = [row["id"] for row in rows]
    members = get_members_for_projects(ids)
    # Local import avoids a circular dependency while keeping risk logic isolated.
    from .risk import compute_project_risk

    for row in rows:
        total = int(row["total_tasks"] or 0)
        completed = int(row["completed_tasks"] or 0)
        row["progress"] = round(completed / total * 100) if total else (
            100 if row["status"] == "completed" else 0
        )
        row["total_tasks"] = total
        row["completed_tasks"] = completed
        row["overdue_tasks"] = int(row["overdue_tasks"] or 0)
        row["members"] = members.get(row["id"], [])
        risk = compute_project_risk(row["id"])
        row["risk_score"] = risk["score"]
        row["risk_level"] = risk["level"]
    return rows


def get_members_for_projects(project_ids: list[int]) -> dict[int, list[dict]]:
    if not project_ids:
        return {}
    placeholders = ",".join(["%s"] * len(project_ids))
    rows = db.query_all(
        f"""SELECT pm.project_id, pm.role AS project_role, u.id, u.name, u.email,
                   u.avatar_color, u.job_title, u.weekly_capacity
            FROM project_members pm JOIN users u ON u.id = pm.user_id
            WHERE pm.project_id IN ({placeholders}) AND u.is_active = 1
            ORDER BY pm.role DESC, u.name""",
        tuple(project_ids),
    )
    grouped: dict[int, list[dict]] = {}
    for row in rows:
        grouped.setdefault(row["project_id"], []).append(row)
    return grouped


def get_members(project_id: int) -> list[dict]:
    return get_members_for_projects([project_id]).get(project_id, [])


def ensure_members(project_id: int, user_ids: list[int], conn=None) -> None:
    """Validate member ids exist and (re)insert them; caller controls transaction."""
    if not user_ids:
        return
    placeholders = ",".join(["%s"] * len(user_ids))
    rows = db.query_all(
        f"SELECT id FROM users WHERE id IN ({placeholders}) AND is_active = 1",
        tuple(user_ids),
        conn=conn,
    )
    valid = {row["id"] for row in rows}
    missing = sorted(set(user_ids) - valid)
    if missing:
        raise ValidationError("One or more selected team members are unavailable.")


def project_activity(project_id: int, limit: int = 12) -> list[dict]:
    return db.query_all(
        """SELECT a.id, a.action, a.details, a.created_at, a.task_id,
                  u.name AS user_name, u.avatar_color,
                  t.title AS task_title
           FROM activity_logs a
           LEFT JOIN users u ON u.id = a.user_id
           LEFT JOIN tasks t ON t.id = a.task_id
           WHERE a.project_id = %s
           ORDER BY a.created_at DESC LIMIT %s""",
        (project_id, limit),
    )
