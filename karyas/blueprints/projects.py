"""Project CRUD, membership management and project detail APIs."""
from __future__ import annotations

import pymysql
from flask import Blueprint, jsonify, render_template, request

from .. import db
from ..constants import PROJECT_STATUSES
from ..security import get_current_user, login_required, manager_required
from ..services.activity import log_activity, notify_user
from ..services.permissions import (
    accessible_project_ids,
    can_manage_project,
    can_view_project,
    require_manage,
    require_view,
)
from ..services.projects import (
    get_members,
    get_project,
    list_projects,
    project_activity,
)
from ..services.risk import compute_project_risk
from ..services.tasks import task_counts
from ..utils import (
    ValidationError,
    clean_text,
    one_of,
    parse_date,
    parse_int,
    require_json,
)

projects_bp = Blueprint("projects", __name__)


@projects_bp.get("/projects")
@login_required
def projects_page():
    return render_template("projects.html", page_title="Projects", active_page="projects")


@projects_bp.get("/projects/<int:project_id>")
@login_required
def project_detail_page(project_id: int):
    user = get_current_user()
    if not can_view_project(user, project_id):
        return render_template(
            "error.html", code=403, message="You do not have access to this project."
        ), 403
    project = get_project(project_id)
    if not project:
        return render_template("error.html", code=404, message="Project not found."), 404
    return render_template(
        "project_detail.html",
        page_title=project["name"],
        active_page="projects",
        project=project,
        can_manage=can_manage_project(user, project),
    )


@projects_bp.get("/api/projects")
@login_required
def api_list_projects():
    user = get_current_user()
    status = request.args.get("status")
    if status and status not in PROJECT_STATUSES:
        raise ValidationError("Unknown project status.")
    projects = list_projects(
        accessible_ids=accessible_project_ids(user),
        status=status,
        search=(request.args.get("q") or "").strip() or None,
        sort=request.args.get("sort"),
    )
    for project in projects:
        project["can_manage"] = can_manage_project(user, project)
    return jsonify({"projects": projects})


@projects_bp.post("/api/projects")
@manager_required
def create_project():
    payload = require_json()
    user = get_current_user()
    name = clean_text(payload.get("name"), "Project name", required=True, max_len=160)
    description = clean_text(payload.get("description"), "Description", max_len=5000) or ""
    start_date = parse_date(payload.get("start_date"), "Start date", required=True)
    deadline = parse_date(payload.get("deadline"), "Deadline", required=True)
    status = one_of(payload.get("status", "planning"), PROJECT_STATUSES, "Status", default="planning")
    if status == "completed":
        raise ValidationError("A new project cannot start as completed.")
    if deadline < start_date:
        raise ValidationError("Deadline must be on or after the start date.")
    member_ids = payload.get("member_ids") or []
    if not isinstance(member_ids, list):
        raise ValidationError("Member ids must be a list.")
    member_ids = [int(value) for value in member_ids if str(value).isdigit()]
    member_ids = [member_id for member_id in member_ids if member_id != user["id"]]

    if member_ids:
        placeholders = ",".join(["%s"] * len(member_ids))
        valid = db.query_all(
            f"SELECT id FROM users WHERE id IN ({placeholders}) AND is_active = 1",
            tuple(member_ids),
        )
        valid_ids = {row["id"] for row in valid}
        if set(member_ids) != valid_ids:
            raise ValidationError("One or more selected team members are unavailable.")

    try:
        with db.transaction() as conn:
            project_id, _ = db.execute(
                """INSERT INTO projects (name, description, start_date, deadline, status, manager_id)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                (name, description, start_date, deadline, status, user["id"]),
                conn=conn,
                commit=False,
            )
            db.execute(
                """INSERT INTO project_members (project_id, user_id, role)
                   VALUES (%s, %s, 'manager')""",
                (project_id, user["id"]),
                conn=conn,
                commit=False,
            )
            for member_id in member_ids:
                db.execute(
                    """INSERT INTO project_members (project_id, user_id, role)
                       VALUES (%s, %s, 'member')""",
                    (project_id, member_id),
                    conn=conn,
                    commit=False,
                )
                notify_user(
                    conn,
                    user_id=member_id,
                    title="Added to a project",
                    message=f"{user['name']} added you to {name}.",
                    link=f"/projects/{project_id}",
                )
            log_activity(
                conn,
                project_id=project_id,
                task_id=None,
                user_id=user["id"],
                action="project.created",
                details=f"{user['name']} created project {name}.",
            )
    except pymysql.err.IntegrityError:
        return jsonify({"error": "Could not create the project due to a data conflict."}), 409

    project = get_project(project_id)
    return jsonify({"message": "Project created.", "project": project}), 201


@projects_bp.get("/api/projects/<int:project_id>")
@login_required
def api_project_detail(project_id: int):
    user = get_current_user()
    project, error = require_view(user, project_id)
    if error:
        return error
    status_rows = db.query_all(
        "SELECT status, COUNT(*) AS count FROM tasks WHERE project_id = %s GROUP BY status",
        (project_id,),
    )
    by_status = {row["status"]: int(row["count"]) for row in status_rows}
    return jsonify({
        "project": get_project(project_id),
        "members": get_members(project_id),
        "can_manage": can_manage_project(user, project),
        "task_counts": task_counts(project_id),
        "tasks_by_status": by_status,
        "risk": compute_project_risk(project_id),
        "activity": project_activity(project_id, 10),
    })


@projects_bp.put("/api/projects/<int:project_id>")
@login_required
def update_project(project_id: int):
    user = get_current_user()
    project, error = require_manage(user, project_id)
    if error:
        return error
    payload = require_json()
    name = clean_text(payload.get("name", project["name"]), "Project name",
                      required=True, max_len=160)
    description = clean_text(payload.get("description", project["description"]),
                            "Description", max_len=5000) or ""
    start_date = parse_date(payload.get("start_date", project["start_date"]),
                            "Start date", required=True)
    deadline = parse_date(payload.get("deadline", project["deadline"]),
                          "Deadline", required=True)
    status = one_of(payload.get("status", project["status"]), PROJECT_STATUSES, "Status")
    if deadline < start_date:
        raise ValidationError("Deadline must be on or after the start date.")
    if status == "completed":
        open_tasks = db.query_one(
            "SELECT COUNT(*) AS count FROM tasks WHERE project_id = %s AND status <> 'completed'",
            (project_id,),
        )
        if int(open_tasks["count"] or 0) > 0:
            return jsonify({
                "error": "Complete all tasks before marking the project complete."
            }), 409

    with db.transaction() as conn:
        db.execute(
            """UPDATE projects SET name = %s, description = %s, start_date = %s,
                      deadline = %s, status = %s WHERE id = %s""",
            (name, description, start_date, deadline, status, project_id),
            conn=conn,
            commit=False,
        )
        log_activity(
            conn,
            project_id=project_id,
            task_id=None,
            user_id=user["id"],
            action="project.updated",
            details=f"{user['name']} updated project {name}.",
        )
    return jsonify({"message": "Project updated.", "project": get_project(project_id)})


@projects_bp.delete("/api/projects/<int:project_id>")
@login_required
def delete_project(project_id: int):
    user = get_current_user()
    project, error = require_manage(user, project_id)
    if error:
        return error
    payload = request.get_json(silent=True) or {}
    has_tasks = db.query_one(
        "SELECT COUNT(*) AS count FROM tasks WHERE project_id = %s", (project_id,)
    )
    if int(has_tasks["count"] or 0) > 0:
        if (payload.get("confirm_name") or "").strip() != project["name"]:
            return jsonify({
                "error": "Type the exact project name to confirm deletion of a project with tasks.",
                "requires_confirmation": True,
            }), 409
    db.execute("DELETE FROM projects WHERE id = %s", (project_id,))
    return jsonify({"message": f"Project '{project['name']}' deleted."})


@projects_bp.get("/api/projects/<int:project_id>/members")
@login_required
def project_members(project_id: int):
    user = get_current_user()
    _, error = require_view(user, project_id)
    if error:
        return error
    return jsonify({"members": get_members(project_id)})


@projects_bp.put("/api/projects/<int:project_id>/members")
@login_required
def update_project_members(project_id: int):
    user = get_current_user()
    project, error = require_manage(user, project_id)
    if error:
        return error
    payload = require_json()
    raw_ids = payload.get("member_ids")
    if not isinstance(raw_ids, list):
        raise ValidationError("member_ids must be a list.")
    try:
        member_ids = {int(value) for value in raw_ids}
    except (TypeError, ValueError):
        raise ValidationError("Member ids must be whole numbers.") from None
    member_ids.add(project["manager_id"])

    existing = {row["user_id"]: row for row in db.query_all(
        "SELECT user_id, role FROM project_members WHERE project_id = %s", (project_id,)
    )}
    current_ids = set(existing)
    removed = current_ids - member_ids
    if removed:
        placeholders = ",".join(["%s"] * len(removed))
        assigned = db.query_all(
            f"""SELECT t.id, t.title, u.name FROM tasks t
                JOIN users u ON u.id = t.assigned_to
                WHERE t.project_id = %s AND t.status <> 'completed'
                  AND t.assigned_to IN ({placeholders})""",
            (project_id, *removed),
        )
        if assigned:
            return jsonify({
                "error": "Reassign or complete the active tasks owned by the members you are removing.",
                "blocking_tasks": assigned,
            }), 409

    placeholders = ",".join(["%s"] * len(member_ids))
    valid = db.query_all(
        f"SELECT id FROM users WHERE id IN ({placeholders}) AND is_active = 1",
        tuple(member_ids),
    )
    if {row["id"] for row in valid} != member_ids:
        raise ValidationError("One or more selected team members are unavailable.")

    with db.transaction() as conn:
        if removed:
            remove_placeholders = ",".join(["%s"] * len(removed))
            db.execute(
                f"DELETE FROM project_members WHERE project_id = %s AND user_id IN ({remove_placeholders})",
                (project_id, *removed),
                conn=conn,
                commit=False,
            )
        for member_id in member_ids:
            role = "manager" if member_id == project["manager_id"] else "member"
            db.execute(
                """INSERT INTO project_members (project_id, user_id, role)
                   VALUES (%s, %s, %s)
                   ON DUPLICATE KEY UPDATE role = VALUES(role)""",
                (project_id, member_id, role),
                conn=conn,
                commit=False,
            )
            if member_id not in existing and member_id != user["id"]:
                notify_user(
                    conn,
                    user_id=member_id,
                    title="Added to a project",
                    message=f"{user['name']} added you to {project['name']}.",
                    link=f"/projects/{project_id}",
                )
        log_activity(
            conn,
            project_id=project_id,
            task_id=None,
            user_id=user["id"],
            action="project.members_updated",
            details=f"{user['name']} updated the project team.",
        )
    return jsonify({"message": "Project team updated.", "members": get_members(project_id)})


@projects_bp.post("/api/projects/<int:project_id>/members")
@login_required
def add_project_member(project_id: int):
    user = get_current_user()
    project, error = require_manage(user, project_id)
    if error:
        return error
    payload = require_json()
    member_id = parse_int(payload.get("user_id"), "Member", required=True)
    member = db.query_one(
        "SELECT id, name FROM users WHERE id = %s AND is_active = 1", (member_id,)
    )
    if not member:
        raise ValidationError("Select an active team member.")
    db.execute(
        """INSERT INTO project_members (project_id, user_id, role) VALUES (%s, %s, 'member')
           ON DUPLICATE KEY UPDATE role = 'member'""",
        (project_id, member_id),
    )
    db.execute(
        """INSERT INTO activity_logs (project_id, task_id, user_id, action, details)
           VALUES (%s, NULL, %s, 'project.member_added', %s)""",
        (project_id, user["id"], f"{user['name']} added {member['name']} to the project."),
    )
    return jsonify({"message": "Member added.", "members": get_members(project_id)}), 201


@projects_bp.delete("/api/projects/<int:project_id>/members/<int:member_id>")
@login_required
def remove_project_member(project_id: int, member_id: int):
    user = get_current_user()
    project, error = require_manage(user, project_id)
    if error:
        return error
    if member_id == project["manager_id"]:
        return jsonify({"error": "The project manager cannot be removed from the project."}), 409
    open_tasks = db.query_one(
        """SELECT COUNT(*) AS count FROM tasks
           WHERE project_id = %s AND assigned_to = %s AND status <> 'completed'""",
        (project_id, member_id),
    )
    if int(open_tasks["count"] or 0) > 0:
        return jsonify({
            "error": "Reassign this member's open tasks before removing them from the project."
        }), 409
    _, count = db.execute(
        "DELETE FROM project_members WHERE project_id = %s AND user_id = %s",
        (project_id, member_id),
    )
    if not count:
        return jsonify({"error": "That member is not on this project."}), 404
    return jsonify({"message": "Member removed.", "members": get_members(project_id)})
