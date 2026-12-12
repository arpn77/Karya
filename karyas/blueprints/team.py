"""Team directory and member administration (manager-only writes)."""
from __future__ import annotations

import pymysql
from flask import Blueprint, jsonify, render_template, request
from werkzeug.security import generate_password_hash

from .. import db
from ..security import get_current_user, login_required, manager_required
from ..services.permissions import accessible_project_ids
from ..utils import (
    ValidationError,
    clean_text,
    one_of,
    parse_float,
    parse_int,
    require_json,
    validate_email,
    validate_password,
)

team_bp = Blueprint("team", __name__)


@team_bp.get("/team")
@login_required
def team_page():
    return render_template("team.html", page_title="Team", active_page="team")


def _active_task_stats(accessible: list[int] | None) -> dict[int, dict]:
    clause = ""
    params: tuple = ()
    if accessible is not None:
        if not accessible:
            return {}
        placeholders = ",".join(["%s"] * len(accessible))
        clause = f" AND t.project_id IN ({placeholders})"
        params = tuple(accessible)
    rows = db.query_all(
        f"""SELECT t.assigned_to, COUNT(*) AS task_count,
                   COALESCE(SUM(t.estimated_hours), 0) AS active_hours
            FROM tasks t JOIN projects p ON p.id = t.project_id
            WHERE t.status <> 'completed' AND t.assigned_to IS NOT NULL{clause}
            GROUP BY t.assigned_to""",
        params,
    )
    return {
        row["assigned_to"]: {
            "task_count": int(row["task_count"]),
            "active_hours": float(row["active_hours"] or 0),
        }
        for row in rows
    }


def _project_counts(accessible: list[int] | None) -> dict[int, int]:
    clause = ""
    params: tuple = ()
    if accessible is not None:
        if not accessible:
            return {}
        placeholders = ",".join(["%s"] * len(accessible))
        clause = f" AND pm.project_id IN ({placeholders})"
        params = tuple(accessible)
    rows = db.query_all(
        f"""SELECT pm.user_id, COUNT(*) AS project_count
            FROM project_members pm JOIN users u ON u.id = pm.user_id
            WHERE u.is_active = 1{clause} GROUP BY pm.user_id""",
        params,
    )
    return {row["user_id"]: int(row["project_count"]) for row in rows}


@team_bp.get("/api/team")
@login_required
def api_team():
    user = get_current_user()
    accessible = accessible_project_ids(user)
    users = db.query_all(
        """SELECT id, name, email, role, job_title, avatar_color, weekly_capacity,
                  is_active, created_at
           FROM users ORDER BY is_active DESC, name"""
    )
    task_stats = _active_task_stats(accessible)
    project_counts = _project_counts(accessible)
    members = []
    for row in users:
        stats = task_stats.get(row["id"], {"task_count": 0, "active_hours": 0.0})
        capacity = float(row["weekly_capacity"] or 0)
        utilization = round(stats["active_hours"] / capacity * 100, 1) if capacity else 0
        members.append({
            **row,
            "weekly_capacity": capacity,
            "active_task_count": stats["task_count"],
            "active_hours": round(stats["active_hours"], 1),
            "utilization": utilization,
            "project_count": project_counts.get(row["id"], 0),
            "workload_status": (
                "overloaded" if utilization > 100
                else "balanced" if utilization >= 60
                else "underutilized"
            ),
        })
    return jsonify({
        "members": members,
        "can_manage": user["role"] == "manager",
        "summary": {
            "total": len(users),
            "active": sum(1 for row in users if row["is_active"]),
            "managers": sum(1 for row in users if row["role"] == "manager"),
            "overloaded": sum(1 for row in members if row["workload_status"] == "overloaded"),
        },
    })


@team_bp.post("/api/team")
@manager_required
def create_member():
    admin = get_current_user()
    payload = require_json()
    name = clean_text(payload.get("name"), "Name", required=True, max_len=120)
    email = validate_email(payload.get("email"))
    password = validate_password(payload.get("password"))
    role = one_of(payload.get("role", "member"), {"manager", "member"}, "Role")
    job_title = clean_text(payload.get("job_title"), "Job title", max_len=120) or "Team Member"
    capacity = parse_float(payload.get("weekly_capacity", 40), "Weekly capacity",
                           required=True, minimum=0, maximum=168)
    try:
        member_id, _ = db.execute(
            """INSERT INTO users (name, email, password_hash, role, job_title, weekly_capacity)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (name, email, generate_password_hash(password), role, job_title, capacity),
        )
    except pymysql.err.IntegrityError:
        return jsonify({"error": "A team member with that email already exists."}), 409
    db.execute(
        "INSERT INTO notifications (user_id, title, message, link) VALUES (%s, %s, %s, %s)",
        (member_id, "Welcome to Karya",
         f"{admin['name']} added you to the workspace. Update your profile in Settings.",
         "/settings"),
    )
    member = db.query_one(
        """SELECT id, name, email, role, job_title, avatar_color, weekly_capacity, is_active, created_at
           FROM users WHERE id = %s""",
        (member_id,),
    )
    return jsonify({"message": "Team member created.", "member": member}), 201


@team_bp.put("/api/team/<int:member_id>")
@manager_required
def update_member(member_id: int):
    admin = get_current_user()
    member = db.query_one("SELECT * FROM users WHERE id = %s", (member_id,))
    if not member:
        return jsonify({"error": "Team member not found."}), 404
    payload = require_json()

    name = clean_text(payload.get("name", member["name"]), "Name", required=True, max_len=120)
    email = validate_email(payload.get("email", member["email"]))
    job_title = clean_text(payload.get("job_title", member["job_title"]),
                           "Job title", max_len=120) or "Team Member"
    role = one_of(payload.get("role", member["role"]), {"manager", "member"}, "Role")
    capacity = parse_float(payload.get("weekly_capacity", member["weekly_capacity"]),
                           "Weekly capacity", required=True, minimum=0, maximum=168)
    is_active = 1 if payload.get("is_active", member["is_active"]) in (True, 1, "1", "true") else 0

    if member_id == admin["id"]:
        if not is_active:
            return jsonify({"error": "You cannot deactivate your own account."}), 409
        if role != member["role"]:
            return jsonify({"error": "You cannot change your own workspace role."}), 409

    if member["role"] == "manager" and role != "manager":
        managed = db.query_one(
            "SELECT COUNT(*) AS count FROM projects WHERE manager_id = %s", (member_id,)
        )
        if int(managed["count"] or 0) > 0:
            return jsonify({
                "error": "Transfer their projects to another manager before changing the role."
            }), 409

    if member["is_active"] and not is_active:
        managed = db.query_one(
            "SELECT COUNT(*) AS count FROM projects WHERE manager_id = %s", (member_id,)
        )
        if int(managed["count"] or 0) > 0:
            return jsonify({
                "error": "This member manages projects. Transfer those projects before deactivating."
            }), 409
        assigned = db.query_one(
            """SELECT COUNT(*) AS count FROM tasks
               WHERE assigned_to = %s AND status <> 'completed'""",
            (member_id,),
        )
        if int(assigned["count"] or 0) > 0:
            return jsonify({
                "error": "Reassign their open tasks before deactivating this member."
            }), 409

    password = payload.get("password")
    try:
        if password:
            new_hash = generate_password_hash(validate_password(password))
            db.execute(
                """UPDATE users SET name = %s, email = %s, job_title = %s, role = %s,
                          weekly_capacity = %s, is_active = %s, password_hash = %s
                   WHERE id = %s""",
                (name, email, job_title, role, capacity, is_active, new_hash, member_id),
            )
        else:
            db.execute(
                """UPDATE users SET name = %s, email = %s, job_title = %s, role = %s,
                          weekly_capacity = %s, is_active = %s WHERE id = %s""",
                (name, email, job_title, role, capacity, is_active, member_id),
            )
    except pymysql.err.IntegrityError:
        return jsonify({"error": "That email is already used by another account."}), 409

    updated = db.query_one(
        """SELECT id, name, email, role, job_title, avatar_color, weekly_capacity, is_active
           FROM users WHERE id = %s""",
        (member_id,),
    )
    return jsonify({"message": "Team member updated.", "member": updated})


@team_bp.delete("/api/team/<int:member_id>")
@manager_required
def deactivate_member(member_id: int):
    admin = get_current_user()
    if member_id == admin["id"]:
        return jsonify({"error": "You cannot deactivate your own account."}), 409
    member = db.query_one("SELECT id, name, is_active FROM users WHERE id = %s", (member_id,))
    if not member:
        return jsonify({"error": "Team member not found."}), 404
    managed = db.query_one(
        "SELECT COUNT(*) AS count FROM projects WHERE manager_id = %s", (member_id,)
    )
    if int(managed["count"] or 0) > 0:
        return jsonify({
            "error": "This member manages projects. Transfer those projects before deactivating."
        }), 409
    assigned = db.query_one(
        "SELECT COUNT(*) AS count FROM tasks WHERE assigned_to = %s AND status <> 'completed'",
        (member_id,),
    )
    if int(assigned["count"] or 0) > 0:
        return jsonify({
            "error": "Reassign their open tasks before deactivating this member."
        }), 409
    db.execute("UPDATE users SET is_active = 0 WHERE id = %s", (member_id,))
    return jsonify({"message": f"{member['name']} has been deactivated."})
