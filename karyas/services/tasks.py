"""Task queries and dependency-aware serialization."""
from __future__ import annotations

from datetime import date

from .. import db
from ..constants import PRIORITIES, TASK_STATUSES
from ..utils import ValidationError, parse_sort

TASK_BASE = """
SELECT t.*,
       p.name AS project_name,
       u.name AS assignee_name,
       u.avatar_color AS assignee_color,
       u.job_title AS assignee_title,
       (SELECT COUNT(*) FROM task_dependencies d WHERE d.task_id = t.id) AS dependency_count,
       (SELECT COUNT(*) FROM task_dependencies d
          JOIN tasks dep ON dep.id = d.depends_on_task_id
         WHERE d.task_id = t.id AND dep.status <> 'completed') AS open_blockers
FROM tasks t
JOIN projects p ON p.id = t.project_id
LEFT JOIN users u ON u.id = t.assigned_to
"""

TASK_SORTS = {
    "due": ("t.due_date", "ASC"),
    "created": ("t.created_at", "DESC"),
    "priority": ("FIELD(t.priority,'urgent','high','medium','low')", "ASC"),
    "title": ("t.title", "ASC"),
    "status": ("FIELD(t.status,'todo','in_progress','in_review','completed')", "ASC"),
}


def decorate_task(row: dict) -> dict:
    today = date.today()
    due = row.get("due_date")
    row["is_overdue"] = bool(due and row["status"] != "completed" and due < today)
    row["is_blocked"] = bool(row["status"] != "completed" and (row.get("open_blockers") or 0) > 0)
    row["estimated_hours"] = float(row["estimated_hours"] or 0)
    row["actual_hours"] = float(row["actual_hours"]) if row["actual_hours"] is not None else None
    row["dependency_count"] = int(row.get("dependency_count") or 0)
    row["open_blockers"] = int(row.get("open_blockers") or 0)
    return row


def list_tasks(*, accessible_ids: list[int] | None = None, project_id: int | None = None,
               status: str | None = None, priority: str | None = None,
               assigned_to: int | None = None, search: str | None = None,
               overdue_only: bool = False, sort: str | None = None,
               limit: int | None = None) -> list[dict]:
    where: list[str] = []
    params: list = []

    if accessible_ids is not None:
        if not accessible_ids:
            return []
        where.append(f"t.project_id IN ({','.join(['%s'] * len(accessible_ids))})")
        params.extend(accessible_ids)
    if project_id:
        where.append("t.project_id = %s")
        params.append(project_id)
    if status:
        if status not in TASK_STATUSES:
            raise ValidationError("Unknown task status.")
        where.append("t.status = %s")
        params.append(status)
    if priority:
        if priority not in PRIORITIES:
            raise ValidationError("Unknown priority.")
        where.append("t.priority = %s")
        params.append(priority)
    if assigned_to:
        where.append("t.assigned_to = %s")
        params.append(assigned_to)
    if search:
        where.append("(t.title LIKE %s OR t.description LIKE %s OR p.name LIKE %s)")
        term = f"%{search}%"
        params.extend([term, term, term])
    if overdue_only:
        where.append("t.due_date < CURDATE() AND t.status <> 'completed'")

    clause = f" WHERE {' AND '.join(where)}" if where else ""
    column, direction = parse_sort(sort, TASK_SORTS, "due")
    sql = f"{TASK_BASE}{clause} ORDER BY {column} {direction}"
    if limit:
        sql += " LIMIT %s"
        params.append(limit)
    return [decorate_task(row) for row in db.query_all(sql, tuple(params))]


def get_task(task_id: int) -> dict | None:
    row = db.query_one(f"{TASK_BASE} WHERE t.id = %s", (task_id,))
    return decorate_task(row) if row else None


def get_dependencies(task_id: int) -> list[dict]:
    return db.query_all(
        """SELECT d.id AS dependency_id, t.id, t.title, t.status, t.priority,
                  t.due_date, u.name AS assignee_name
           FROM task_dependencies d
           JOIN tasks t ON t.id = d.depends_on_task_id
           LEFT JOIN users u ON u.id = t.assigned_to
           WHERE d.task_id = %s
           ORDER BY t.due_date IS NULL, t.due_date""",
        (task_id,),
    )


def get_dependents(task_id: int) -> list[dict]:
    return db.query_all(
        """SELECT d.id AS dependency_id, t.id, t.title, t.status, t.priority,
                  t.due_date, u.name AS assignee_name
           FROM task_dependencies d
           JOIN tasks t ON t.id = d.task_id
           LEFT JOIN users u ON u.id = t.assigned_to
           WHERE d.depends_on_task_id = %s
           ORDER BY t.due_date IS NULL, t.due_date""",
        (task_id,),
    )


def open_blockers(task_id: int) -> list[dict]:
    return db.query_all(
        """SELECT t.id, t.title, t.status, t.due_date
           FROM task_dependencies d
           JOIN tasks t ON t.id = d.depends_on_task_id
           WHERE d.task_id = %s AND t.status <> 'completed'
           ORDER BY t.due_date IS NULL, t.due_date""",
        (task_id,),
    )


def get_comments(task_id: int) -> list[dict]:
    return db.query_all(
        """SELECT c.id, c.body, c.created_at, u.id AS user_id, u.name, u.avatar_color
           FROM task_comments c JOIN users u ON u.id = c.user_id
           WHERE c.task_id = %s ORDER BY c.created_at ASC""",
        (task_id,),
    )


def task_counts(project_id: int) -> dict:
    row = db.query_one(
        """SELECT COUNT(*) AS total,
                  COALESCE(SUM(status = 'completed'), 0) AS completed,
                  COALESCE(SUM(status <> 'completed' AND due_date < CURDATE()), 0) AS overdue
           FROM tasks WHERE project_id = %s""",
        (project_id,),
    )
    return {
        "total": int(row["total"] or 0),
        "completed": int(row["completed"] or 0),
        "overdue": int(row["overdue"] or 0),
    }
