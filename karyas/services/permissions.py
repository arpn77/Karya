"""Project visibility and permission rules.

Permissions are always checked in Flask; hiding a button in JavaScript is
treated as presentation only. Managers have read access to every project,
while members only see projects they belong to. Write access to a project
is limited to that project's manager (a global manager who owns the
project or has the manager membership role).
"""
from __future__ import annotations

from flask import abort, jsonify

from .. import db


def is_member(user_id: int, project_id: int) -> bool:
    row = db.query_one(
        "SELECT 1 AS ok FROM project_members WHERE user_id = %s AND project_id = %s",
        (user_id, project_id),
    )
    return row is not None


def project_member_role(user_id: int, project_id: int) -> str | None:
    row = db.query_one(
        "SELECT role FROM project_members WHERE user_id = %s AND project_id = %s",
        (user_id, project_id),
    )
    return row["role"] if row else None


def can_view_project(user, project_id: int) -> bool:
    if not user:
        return False
    if user["role"] == "manager":
        return True
    return is_member(user["id"], project_id)


def can_manage_project(user, project) -> bool:
    """True when the user may edit/delete a project and administer its tasks."""
    if not user or user["role"] != "manager":
        return False
    if project["manager_id"] == user["id"]:
        return True
    return project_member_role(user["id"], project["id"]) == "manager"


def accessible_project_ids(user) -> list[int] | None:
    """None means unrestricted (manager). Members receive their project ids."""
    if user and user["role"] == "manager":
        return None
    rows = db.query_all(
        "SELECT project_id FROM project_members WHERE user_id = %s", (user["id"],)
    )
    return [row["project_id"] for row in rows]


def load_project_or_404(project_id: int):
    project = db.query_one("SELECT * FROM projects WHERE id = %s", (project_id,))
    if not project:
        abort(404)
    return project


def require_view(user, project_id: int):
    project = load_project_or_404(project_id)
    if not can_view_project(user, project_id):
        return None, (jsonify({"error": "You do not have access to this project."}), 403)
    return project, None


def require_manage(user, project_id: int):
    project = load_project_or_404(project_id)
    if not can_view_project(user, project_id):
        return None, (jsonify({"error": "You do not have access to this project."}), 403)
    if not can_manage_project(user, project):
        return None, (jsonify({"error": "Only this project's manager can change it."}), 403)
    return project, None


def can_edit_task(user, project, task) -> bool:
    return can_manage_project(user, project) or task["assigned_to"] == user["id"]
