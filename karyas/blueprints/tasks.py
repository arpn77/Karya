"""Task CRUD, kanban status changes, dependencies and comments."""
from __future__ import annotations

from flask import Blueprint, jsonify, render_template, request

from .. import db
from ..constants import PRIORITIES, TASK_STATUSES, TASK_STATUS_LABELS
from ..security import get_current_user, login_required
from ..services.activity import log_activity, notify_user
from ..services.dependencies import proposed_dependency_cycle, would_create_cycle
from ..services.permissions import (
    accessible_project_ids,
    can_edit_task,
    can_manage_project,
    can_view_project,
    require_manage,
    require_view,
)
from ..services.tasks import (
    decorate_task,
    get_comments,
    get_dependencies,
    get_dependents,
    get_task,
    list_tasks,
    open_blockers,
)
from ..utils import (
    ValidationError,
    clean_text,
    one_of,
    parse_date,
    parse_float,
    parse_int,
    require_json,
)

tasks_bp = Blueprint("tasks", __name__)


@tasks_bp.get("/tasks")
@login_required
def tasks_page():
    return render_template("tasks.html", page_title="My Tasks", active_page="tasks")


@tasks_bp.get("/kanban")
@login_required
def kanban_page():
    return render_template("kanban.html", page_title="Kanban Board", active_page="kanban")


def _attach_permissions(user, rows: list[dict]) -> list[dict]:
    if not rows:
        return rows
    project_ids = {row["project_id"] for row in rows}
    placeholders = ",".join(["%s"] * len(project_ids))
    projects = {
        row["id"]: row
        for row in db.query_all(
            f"SELECT * FROM projects WHERE id IN ({placeholders})", tuple(project_ids)
        )
    }
    for row in rows:
        project = projects.get(row["project_id"])
        manage = bool(project and can_manage_project(user, project))
        row["can_manage"] = manage
        row["can_edit"] = manage or row["assigned_to"] == user["id"]
    return rows


def _ensure_assignee(project_id: int, assigned_to: int | None) -> None:
    if assigned_to is None:
        return
    row = db.query_one(
        """SELECT u.id FROM project_members pm JOIN users u ON u.id = pm.user_id
           WHERE pm.project_id = %s AND pm.user_id = %s AND u.is_active = 1""",
        (project_id, assigned_to),
    )
    if not row:
        raise ValidationError("The assignee must be an active member of this project.")


def _validate_dependency_ids(project_id: int, task_id: int | None, raw_ids) -> list[int]:
    if raw_ids in (None, []):
        return []
    if not isinstance(raw_ids, list):
        raise ValidationError("dependency_ids must be a list.")
    try:
        ids = {int(value) for value in raw_ids}
    except (TypeError, ValueError):
        raise ValidationError("Dependency ids must be whole numbers.") from None
    if task_id is not None and task_id in ids:
        raise ValidationError("A task cannot depend on itself.")
    placeholders = ",".join(["%s"] * len(ids))
    rows = db.query_all(
        f"SELECT id FROM tasks WHERE project_id = %s AND id IN ({placeholders})",
        (project_id, *ids),
    )
    if {row["id"] for row in rows} != ids:
        raise ValidationError("Dependencies must be tasks in the same project.")
    if task_id is not None and proposed_dependency_cycle(project_id, task_id, ids):
        raise ValidationError(
            "That dependency set would create a circular dependency. Choose another task."
        )
    return sorted(ids)


def _dep_blockers(dep_ids: list[int]) -> list[dict]:
    if not dep_ids:
        return []
    placeholders = ",".join(["%s"] * len(dep_ids))
    return db.query_all(
        f"""SELECT id, title, status, due_date FROM tasks
            WHERE id IN ({placeholders}) AND status <> 'completed'
            ORDER BY due_date IS NULL, due_date""",
        tuple(dep_ids),
    )


def _replace_dependencies(conn, task_id: int, dependency_ids: list[int]) -> None:
    db.execute(
        "DELETE FROM task_dependencies WHERE task_id = %s", (task_id,), conn=conn, commit=False
    )
    for dependency_id in dependency_ids:
        db.execute(
            """INSERT INTO task_dependencies (task_id, depends_on_task_id)
               VALUES (%s, %s)""",
            (task_id, dependency_id),
            conn=conn,
            commit=False,
        )


def _task_activity(task_id: int, limit: int = 12) -> list[dict]:
    return db.query_all(
        """SELECT a.id, a.action, a.details, a.created_at, u.name AS user_name,
                  u.avatar_color
           FROM activity_logs a LEFT JOIN users u ON u.id = a.user_id
           WHERE a.task_id = %s ORDER BY a.created_at DESC LIMIT %s""",
        (task_id, limit),
    )


@tasks_bp.get("/api/tasks")
@login_required
def api_list_tasks():
    user = get_current_user()
    project_id = parse_int(request.args.get("project_id"), "Project")
    if project_id and not can_view_project(user, project_id):
        return jsonify({"error": "You do not have access to this project."}), 403
    status = request.args.get("status")
    priority = request.args.get("priority")
    if status and status not in TASK_STATUSES:
        raise ValidationError("Unknown task status.")
    if priority and priority not in PRIORITIES:
        raise ValidationError("Unknown priority.")
    assigned_to = parse_int(request.args.get("assigned_to"), "Assignee")
    if request.args.get("mine") == "1":
        assigned_to = user["id"]

    rows = list_tasks(
        accessible_ids=accessible_project_ids(user),
        project_id=project_id,
        status=status,
        priority=priority,
        assigned_to=assigned_to,
        search=(request.args.get("q") or "").strip() or None,
        overdue_only=request.args.get("overdue") == "1",
        sort=request.args.get("sort"),
    )
    _attach_permissions(user, rows)
    return jsonify({"tasks": rows, "count": len(rows)})


@tasks_bp.get("/api/tasks/<int:task_id>")
@login_required
def api_task_detail(task_id: int):
    user = get_current_user()
    task = get_task(task_id)
    if not task:
        return jsonify({"error": "Task not found."}), 404
    project, error = require_view(user, task["project_id"])
    if error:
        return error
    manage = can_manage_project(user, project)
    task["can_manage"] = manage
    task["can_edit"] = manage or task["assigned_to"] == user["id"]
    return jsonify({
        "task": task,
        "project": {"id": project["id"], "name": project["name"], "deadline": project["deadline"]},
        "dependencies": get_dependencies(task_id),
        "dependents": get_dependents(task_id),
        "blockers": open_blockers(task_id),
        "comments": get_comments(task_id),
        "activity": _task_activity(task_id),
    })


@tasks_bp.post("/api/tasks")
@login_required
def create_task():
    user = get_current_user()
    payload = require_json()
    project_id = parse_int(payload.get("project_id"), "Project", required=True)
    project, error = require_manage(user, project_id)
    if error:
        return error
    title = clean_text(payload.get("title"), "Task title", required=True, max_len=200)
    description = clean_text(payload.get("description"), "Description", max_len=5000) or ""
    assigned_to = parse_int(payload.get("assigned_to"), "Assignee")
    priority = one_of(payload.get("priority", "medium"), PRIORITIES, "Priority")
    status = one_of(payload.get("status", "todo"), TASK_STATUSES, "Status")
    start_date = parse_date(payload.get("start_date"), "Start date")
    due_date = parse_date(payload.get("due_date"), "Due date")
    estimated_hours = parse_float(payload.get("estimated_hours") or 0, "Estimated hours",
                                  minimum=0, maximum=10000)
    actual_hours = parse_float(payload.get("actual_hours"), "Actual hours",
                               minimum=0, maximum=10000)
    if start_date and due_date and due_date < start_date:
        raise ValidationError("Due date must be on or after the start date.")
    _ensure_assignee(project_id, assigned_to)
    dependency_ids = _validate_dependency_ids(project_id, None, payload.get("dependency_ids"))
    if status == "completed":
        blockers = _dep_blockers(dependency_ids)
        if blockers:
            return jsonify({
                "error": "This task cannot be completed while its dependencies are unfinished.",
                "blockers": blockers,
            }), 409

    with db.transaction() as conn:
        task_id, _ = db.execute(
            """INSERT INTO tasks (project_id, title, description, assigned_to, priority,
                       status, start_date, due_date, estimated_hours, actual_hours, created_by)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (project_id, title, description, assigned_to, priority, status,
             start_date, due_date, estimated_hours, actual_hours, user["id"]),
            conn=conn,
            commit=False,
        )
        for dependency_id in dependency_ids:
            db.execute(
                """INSERT INTO task_dependencies (task_id, depends_on_task_id)
                   VALUES (%s, %s)""",
                (task_id, dependency_id),
                conn=conn,
                commit=False,
            )
        log_activity(
            conn, project_id=project_id, task_id=task_id, user_id=user["id"],
            action="task.created", details=f"{user['name']} created task '{title}'.",
        )
        if assigned_to and assigned_to != user["id"]:
            notify_user(
                conn, user_id=assigned_to,
                title="New task assigned",
                message=f"{user['name']} assigned you '{title}' in {project['name']}.",
                link=f"/tasks?task={task_id}",
            )
    task = get_task(task_id)
    _attach_permissions(user, [task])
    return jsonify({"message": "Task created.", "task": task}), 201


@tasks_bp.put("/api/tasks/<int:task_id>")
@login_required
def update_task(task_id: int):
    user = get_current_user()
    task = get_task(task_id)
    if not task:
        return jsonify({"error": "Task not found."}), 404
    project, error = require_view(user, task["project_id"])
    if error:
        return error
    manage = can_manage_project(user, project)
    if not can_edit_task(user, project, task):
        return jsonify({"error": "You can only edit tasks assigned to you."}), 403

    payload = require_json()
    if not manage:
        extra_fields = set(payload) - {"status", "actual_hours"}
        if extra_fields:
            return jsonify({
                "error": "Team members may only update the status or actual effort of their own tasks."
            }), 403

    title = clean_text(payload.get("title", task["title"]), "Task title",
                       required=True, max_len=200)
    description = clean_text(payload.get("description", task["description"]),
                            "Description", max_len=5000) or ""
    assigned_to = parse_int(payload.get("assigned_to", task["assigned_to"]), "Assignee")
    priority = one_of(payload.get("priority", task["priority"]), PRIORITIES, "Priority")
    status = one_of(payload.get("status", task["status"]), TASK_STATUSES, "Status")
    start_date = parse_date(payload.get("start_date", task["start_date"]), "Start date")
    due_date = parse_date(payload.get("due_date", task["due_date"]), "Due date")
    estimated_hours = parse_float(
        payload.get("estimated_hours", task["estimated_hours"]), "Estimated hours",
        minimum=0, maximum=10000,
    )
    actual_hours = parse_float(
        payload.get("actual_hours", task["actual_hours"]), "Actual hours",
        minimum=0, maximum=10000,
    )
    if start_date and due_date and due_date < start_date:
        raise ValidationError("Due date must be on or after the start date.")
    _ensure_assignee(task["project_id"], assigned_to)

    if "dependency_ids" in payload:
        if not manage:
            return jsonify({"error": "Only project managers can change dependencies."}), 403
        dependency_ids = _validate_dependency_ids(
            task["project_id"], task_id, payload.get("dependency_ids")
        )
    else:
        dependency_ids = [row["id"] for row in get_dependencies(task_id)]

    if status == "completed":
        blockers = _dep_blockers(dependency_ids)
        if blockers:
            return jsonify({
                "error": "This task cannot be completed while its dependencies are unfinished.",
                "blockers": blockers,
            }), 409

    with db.transaction() as conn:
        db.execute(
            """UPDATE tasks SET title = %s, description = %s, assigned_to = %s,
                      priority = %s, status = %s, start_date = %s, due_date = %s,
                      estimated_hours = %s, actual_hours = %s
               WHERE id = %s""",
            (title, description, assigned_to, priority, status, start_date, due_date,
             estimated_hours, actual_hours, task_id),
            conn=conn,
            commit=False,
        )
        if "dependency_ids" in payload:
            _replace_dependencies(conn, task_id, dependency_ids)
        if task["status"] != status:
            log_activity(
                conn, project_id=task["project_id"], task_id=task_id, user_id=user["id"],
                action="task.status_changed",
                details=(f"{user['name']} moved '{title}' from "
                         f"{TASK_STATUS_LABELS[task['status']]} to {TASK_STATUS_LABELS[status]}."),
            )
            if status == "completed" and project["manager_id"] != user["id"]:
                notify_user(
                    conn, user_id=project["manager_id"],
                    title="Task completed",
                    message=f"{user['name']} completed '{title}' in {project['name']}.",
                    link=f"/tasks?task={task_id}",
                )
        else:
            log_activity(
                conn, project_id=task["project_id"], task_id=task_id, user_id=user["id"],
                action="task.updated", details=f"{user['name']} updated '{title}'.",
            )
        if assigned_to and assigned_to != task["assigned_to"]:
            notify_user(
                conn, user_id=assigned_to, title="Task reassigned",
                message=f"{user['name']} assigned '{title}' to you in {project['name']}.",
                link=f"/tasks?task={task_id}",
            )
    updated = get_task(task_id)
    _attach_permissions(user, [updated])
    return jsonify({"message": "Task updated.", "task": updated})


@tasks_bp.patch("/api/tasks/<int:task_id>/status")
@login_required
def update_task_status(task_id: int):
    user = get_current_user()
    task = get_task(task_id)
    if not task:
        return jsonify({"error": "Task not found."}), 404
    project, error = require_view(user, task["project_id"])
    if error:
        return error
    if not can_edit_task(user, project, task):
        return jsonify({"error": "You can only move tasks assigned to you."}), 403
    payload = require_json()
    status = one_of(payload.get("status"), TASK_STATUSES, "Status", required=True)
    blockers = open_blockers(task_id)
    if status == "completed" and blockers:
        return jsonify({
            "error": "Blocked tasks cannot be completed before their dependencies.",
            "blockers": blockers,
        }), 409
    with db.transaction() as conn:
        db.execute(
            "UPDATE tasks SET status = %s WHERE id = %s", (status, task_id),
            conn=conn, commit=False,
        )
        log_activity(
            conn, project_id=task["project_id"], task_id=task_id, user_id=user["id"],
            action="task.status_changed",
            details=(f"{user['name']} moved '{task['title']}' from "
                     f"{TASK_STATUS_LABELS[task['status']]} to {TASK_STATUS_LABELS[status]}."),
        )
        if status == "completed" and project["manager_id"] != user["id"]:
            notify_user(
                conn, user_id=project["manager_id"], title="Task completed",
                message=f"{user['name']} completed '{task['title']}' in {project['name']}.",
                link=f"/tasks?task={task_id}",
            )
    updated = get_task(task_id)
    _attach_permissions(user, [updated])
    return jsonify({"message": "Task status updated.", "task": updated})


@tasks_bp.delete("/api/tasks/<int:task_id>")
@login_required
def delete_task(task_id: int):
    user = get_current_user()
    task = get_task(task_id)
    if not task:
        return jsonify({"error": "Task not found."}), 404
    project, error = require_manage(user, task["project_id"])
    if error:
        return error
    dependents = get_dependents(task_id)
    if dependents:
        return jsonify({
            "error": "Remove this task's dependencies from other tasks before deleting it.",
            "dependents": dependents,
        }), 409
    with db.transaction() as conn:
        db.execute("DELETE FROM tasks WHERE id = %s", (task_id,), conn=conn, commit=False)
        log_activity(
            conn, project_id=task["project_id"], task_id=None, user_id=user["id"],
            action="task.deleted", details=f"{user['name']} deleted task '{task['title']}'.",
        )
    return jsonify({"message": "Task deleted."})


@tasks_bp.get("/api/tasks/<int:task_id>/comments")
@login_required
def task_comments(task_id: int):
    user = get_current_user()
    task = get_task(task_id)
    if not task:
        return jsonify({"error": "Task not found."}), 404
    _, error = require_view(user, task["project_id"])
    if error:
        return error
    return jsonify({"comments": get_comments(task_id)})


@tasks_bp.post("/api/tasks/<int:task_id>/comments")
@login_required
def add_comment(task_id: int):
    user = get_current_user()
    task = get_task(task_id)
    if not task:
        return jsonify({"error": "Task not found."}), 404
    project, error = require_view(user, task["project_id"])
    if error:
        return error
    payload = require_json()
    body = clean_text(payload.get("body"), "Comment", required=True, max_len=2000)
    with db.transaction() as conn:
        comment_id, _ = db.execute(
            "INSERT INTO task_comments (task_id, user_id, body) VALUES (%s, %s, %s)",
            (task_id, user["id"], body), conn=conn, commit=False,
        )
        log_activity(
            conn, project_id=task["project_id"], task_id=task_id, user_id=user["id"],
            action="comment.added", details=f"{user['name']} commented on '{task['title']}'.",
        )
        recipients = {task["assigned_to"], project["manager_id"]} - {None, user["id"]}
        for recipient in recipients:
            notify_user(
                conn, user_id=recipient, title="New comment",
                message=f"{user['name']} commented on '{task['title']}'.",
                link=f"/tasks?task={task_id}",
            )
    return jsonify({
        "message": "Comment added.",
        "comment": db.query_one(
            """SELECT c.id, c.body, c.created_at, u.id AS user_id, u.name, u.avatar_color
               FROM task_comments c JOIN users u ON u.id = c.user_id WHERE c.id = %s""",
            (comment_id,),
        ),
    }), 201


@tasks_bp.post("/api/tasks/<int:task_id>/dependencies")
@login_required
def add_dependency(task_id: int):
    user = get_current_user()
    task = get_task(task_id)
    if not task:
        return jsonify({"error": "Task not found."}), 404
    project, error = require_manage(user, task["project_id"])
    if error:
        return error
    payload = require_json()
    dependency_id = parse_int(payload.get("depends_on_task_id"), "Dependency", required=True)
    if dependency_id == task_id:
        raise ValidationError("A task cannot depend on itself.")
    dependency = get_task(dependency_id)
    if not dependency or dependency["project_id"] != task["project_id"]:
        raise ValidationError("Dependencies must be tasks in the same project.")
    exists = db.query_one(
        """SELECT id FROM task_dependencies
           WHERE task_id = %s AND depends_on_task_id = %s""",
        (task_id, dependency_id),
    )
    if exists:
        return jsonify({"error": "That dependency already exists."}), 409
    if would_create_cycle(task_id, dependency_id):
        return jsonify({
            "error": "That dependency would create a circular dependency."
        }), 400
    with db.transaction() as conn:
        db.execute(
            """INSERT INTO task_dependencies (task_id, depends_on_task_id)
               VALUES (%s, %s)""",
            (task_id, dependency_id), conn=conn, commit=False,
        )
        log_activity(
            conn, project_id=task["project_id"], task_id=task_id, user_id=user["id"],
            action="dependency.added",
            details=f"{user['name']} added '{dependency['title']}' as a dependency of '{task['title']}'.",
        )
    return jsonify({"message": "Dependency added.", "dependencies": get_dependencies(task_id)}), 201


@tasks_bp.delete("/api/tasks/<int:task_id>/dependencies/<int:dependency_id>")
@login_required
def remove_dependency(task_id: int, dependency_id: int):
    user = get_current_user()
    task = get_task(task_id)
    if not task:
        return jsonify({"error": "Task not found."}), 404
    project, error = require_manage(user, task["project_id"])
    if error:
        return error
    _, count = db.execute(
        """DELETE FROM task_dependencies
           WHERE task_id = %s AND depends_on_task_id = %s""",
        (task_id, dependency_id),
    )
    if not count:
        return jsonify({"error": "Dependency not found."}), 404
    db.execute(
        """INSERT INTO activity_logs (project_id, task_id, user_id, action, details)
           VALUES (%s, %s, %s, 'dependency.removed', %s)""",
        (task["project_id"], task_id, user["id"],
         f"{user['name']} removed a dependency from '{task['title']}'."),
    )
    return jsonify({"message": "Dependency removed.", "dependencies": get_dependencies(task_id)})
