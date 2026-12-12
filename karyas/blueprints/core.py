"""Shared endpoints: navigation search, notifications, metadata, settings page."""
from __future__ import annotations

from flask import Blueprint, jsonify, render_template, request

from .. import db
from ..security import get_current_user, login_required
from ..services.permissions import accessible_project_ids, can_view_project
from ..utils import ValidationError, parse_int

core_bp = Blueprint("core", __name__)


@core_bp.get("/settings")
@login_required
def settings_page():
    return render_template("settings.html", page_title="Settings", active_page="settings")


@core_bp.get("/api/search")
@login_required
def search():
    user = get_current_user()
    term = (request.args.get("q") or "").strip()
    if len(term) < 2:
        return jsonify({"projects": [], "tasks": [], "members": []})
    like = f"%{term}%"
    accessible = accessible_project_ids(user)

    project_clause = ""
    params: list = [like, like]
    if accessible is not None:
        if not accessible:
            return jsonify({"projects": [], "tasks": [], "members": []})
        project_clause = f" AND p.id IN ({','.join(['%s'] * len(accessible))})"
        params.extend(accessible)
    projects = db.query_all(
        f"""SELECT p.id, p.name, p.status FROM projects p
            WHERE (p.name LIKE %s OR p.description LIKE %s){project_clause}
            ORDER BY p.updated_at DESC LIMIT 5""",
        tuple(params),
    )

    task_params: list = [like, like]
    task_clause = ""
    if accessible is not None:
        if not accessible:
            return jsonify({"projects": projects, "tasks": [], "members": []})
        task_clause = f" AND t.project_id IN ({','.join(['%s'] * len(accessible))})"
        task_params.extend(accessible)
    tasks = db.query_all(
        f"""SELECT t.id, t.title, t.status, t.priority, t.project_id, p.name AS project_name
            FROM tasks t JOIN projects p ON p.id = t.project_id
            WHERE (t.title LIKE %s OR t.description LIKE %s){task_clause}
            ORDER BY t.updated_at DESC LIMIT 6""",
        tuple(task_params),
    )
    members = db.query_all(
        """SELECT id, name, email, job_title, avatar_color, role
           FROM users WHERE is_active = 1 AND (name LIKE %s OR email LIKE %s OR job_title LIKE %s)
           ORDER BY name LIMIT 5""",
        (like, like, like),
    )
    return jsonify({"projects": projects, "tasks": tasks, "members": members})


@core_bp.get("/api/notifications")
@login_required
def notifications():
    user = get_current_user()
    rows = db.query_all(
        """SELECT id, title, message, link, is_read, created_at
           FROM notifications WHERE user_id = %s ORDER BY created_at DESC LIMIT 30""",
        (user["id"],),
    )
    unread = db.query_one(
        "SELECT COUNT(*) AS count FROM notifications WHERE user_id = %s AND is_read = 0",
        (user["id"],),
    )
    return jsonify({"notifications": rows, "unread": int(unread["count"] or 0)})


@core_bp.post("/api/notifications/<int:notification_id>/read")
@login_required
def read_notification(notification_id: int):
    user = get_current_user()
    _, count = db.execute(
        "UPDATE notifications SET is_read = 1 WHERE id = %s AND user_id = %s",
        (notification_id, user["id"]),
    )
    if not count:
        return jsonify({"error": "Notification not found."}), 404
    return jsonify({"message": "Notification marked as read."})


@core_bp.post("/api/notifications/read-all")
@login_required
def read_all_notifications():
    user = get_current_user()
    db.execute(
        "UPDATE notifications SET is_read = 1 WHERE user_id = %s AND is_read = 0",
        (user["id"],),
    )
    return jsonify({"message": "All notifications marked as read."})


@core_bp.get("/api/meta")
@login_required
def meta():
    user = get_current_user()
    accessible = accessible_project_ids(user)
    project_params: list = []
    clause = ""
    projects = []
    if accessible is None:
        projects = db.query_all(
            "SELECT id, name, status, deadline FROM projects ORDER BY updated_at DESC"
        )
    elif accessible:
        clause = f" WHERE id IN ({','.join(['%s'] * len(accessible))})"
        project_params.extend(accessible)
        projects = db.query_all(
            f"SELECT id, name, status, deadline FROM projects{clause} ORDER BY updated_at DESC",
            tuple(project_params),
        )
    managers = db.query_all(
        "SELECT id, name, email FROM users WHERE role = 'manager' AND is_active = 1 ORDER BY name"
    )
    users = db.query_all(
        """SELECT id, name, email, role, job_title, avatar_color, weekly_capacity
           FROM users WHERE is_active = 1 ORDER BY name"""
    )
    return jsonify({"user": user, "projects": projects, "managers": managers, "users": users})


@core_bp.get("/api/users")
@login_required
def users():
    user = get_current_user()
    project_id = parse_int(request.args.get("project_id"), "Project")
    if project_id:
        if not can_view_project(user, project_id):
            return jsonify({"error": "You do not have access to this project."}), 403
        rows = db.query_all(
            """SELECT u.id, u.name, u.email, u.role, u.job_title, u.avatar_color,
                      u.weekly_capacity, pm.role AS project_role
               FROM project_members pm JOIN users u ON u.id = pm.user_id
               WHERE pm.project_id = %s AND u.is_active = 1 ORDER BY u.name""",
            (project_id,),
        )
    else:
        rows = db.query_all(
            """SELECT id, name, email, role, job_title, avatar_color, weekly_capacity
               FROM users WHERE is_active = 1 ORDER BY name"""
        )
    return jsonify({"users": rows})


@core_bp.get("/api/activity")
@login_required
def activity():
    user = get_current_user()
    accessible = accessible_project_ids(user)
    limit = parse_int(request.args.get("limit") or 20, "Limit", minimum=1, maximum=100)
    params: list = []
    clause = ""
    if accessible is not None:
        if not accessible:
            return jsonify({"activity": []})
        clause = f" WHERE a.project_id IN ({','.join(['%s'] * len(accessible))})"
        params.extend(accessible)
    rows = db.query_all(
        f"""SELECT a.id, a.action, a.details, a.created_at, a.project_id, a.task_id,
                   u.name AS user_name, u.avatar_color, p.name AS project_name,
                   t.title AS task_title
            FROM activity_logs a
            LEFT JOIN users u ON u.id = a.user_id
            LEFT JOIN projects p ON p.id = a.project_id
            LEFT JOIN tasks t ON t.id = a.task_id
            {clause} ORDER BY a.created_at DESC LIMIT %s""",
        tuple(params + [limit]),
    )
    return jsonify({"activity": rows})
