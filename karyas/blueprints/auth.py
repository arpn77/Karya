"""Registration, login, logout and self-service profile endpoints."""
from __future__ import annotations

import re

import pymysql
from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .. import db
from ..security import (
    csrf_token,
    get_current_user,
    login_required,
    login_user,
    logout_user,
    safe_next_url,
)
from ..utils import (
    ValidationError,
    clean_text,
    parse_float,
    require_json,
    validate_email,
    validate_password,
)

auth_bp = Blueprint("auth", __name__)
COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


@auth_bp.get("/login")
def login_page():
    if get_current_user():
        return redirect(url_for("dashboard.index"))
    return render_template(
        "login.html",
        page_title="Sign in",
        next_url=request.args.get("next", ""),
        csrf_token=csrf_token(),
    )


@auth_bp.get("/register")
def register_page():
    if get_current_user():
        return redirect(url_for("dashboard.index"))
    return render_template(
        "register.html",
        page_title="Create account",
        csrf_token=csrf_token(),
    )


@auth_bp.post("/api/auth/register")
def register():
    payload = require_json()
    name = clean_text(payload.get("name"), "Name", required=True, max_len=120)
    email = validate_email(payload.get("email"))
    password = validate_password(payload.get("password"))
    job_title = clean_text(payload.get("job_title"), "Job title", max_len=120) or "Team Member"

    if db.query_one("SELECT id FROM users WHERE email = %s", (email,)):
        return jsonify({"error": "An account with that email already exists."}), 409

    try:
        user_id, _ = db.execute(
            """INSERT INTO users (name, email, password_hash, role, job_title, weekly_capacity)
               VALUES (%s, %s, %s, 'member', %s, 40)""",
            (name, email, generate_password_hash(password), job_title),
        )
    except pymysql.err.IntegrityError:
        return jsonify({"error": "An account with that email already exists."}), 409

    user = db.query_one(
        """SELECT id, name, email, role, job_title, avatar_color, weekly_capacity
           FROM users WHERE id = %s""",
        (user_id,),
    )
    login_user(user)
    return jsonify({"message": "Account created.", "user": user}), 201


@auth_bp.post("/api/auth/login")
def login():
    payload = require_json()
    email = validate_email(payload.get("email"))
    password = payload.get("password") or ""
    user = db.query_one(
        """SELECT id, name, email, password_hash, role, job_title, avatar_color,
                  weekly_capacity, is_active
           FROM users WHERE email = %s""",
        (email,),
    )
    if not user or not user["is_active"] or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Incorrect email or password."}), 401
    login_user(user)
    session["user_id"] = user["id"]
    user.pop("password_hash", None)
    return jsonify({"message": "Welcome back.", "user": user})


@auth_bp.post("/api/auth/logout")
@login_required
def logout():
    logout_user()
    return jsonify({"message": "You have been signed out."})


@auth_bp.get("/logout")
def logout_page():
    """Browser-friendly sign out for bookmarks and direct visits."""
    logout_user()
    return redirect(url_for("auth.login_page"))


@auth_bp.get("/api/auth/me")
@login_required
def me():
    user = get_current_user()
    return jsonify({"user": user})


@auth_bp.put("/api/auth/profile")
@login_required
def update_profile():
    payload = require_json()
    current = get_current_user()
    name = clean_text(payload.get("name", current["name"]), "Name", required=True, max_len=120)
    job_title = clean_text(
        payload.get("job_title", current["job_title"]), "Job title", max_len=120
    ) or "Team Member"
    avatar_color = clean_text(
        payload.get("avatar_color", current["avatar_color"]), "Avatar color", max_len=7
    ) or current["avatar_color"]
    if not COLOR_RE.match(avatar_color):
        raise ValidationError("Avatar color must be a hex value such as #6D5EFC.")
    capacity = parse_float(
        payload.get("weekly_capacity", current["weekly_capacity"]),
        "Weekly capacity", required=True, minimum=0, maximum=168,
    )

    db.execute(
        """UPDATE users SET name = %s, job_title = %s, avatar_color = %s,
                  weekly_capacity = %s WHERE id = %s""",
        (name, job_title, avatar_color, capacity, current["id"]),
    )
    user = db.query_one(
        """SELECT id, name, email, role, job_title, avatar_color, weekly_capacity, created_at
           FROM users WHERE id = %s""",
        (current["id"],),
    )
    return jsonify({"message": "Profile updated.", "user": user})


@auth_bp.post("/api/auth/password")
@login_required
def change_password():
    payload = require_json()
    current = get_current_user()
    current_password = payload.get("current_password") or ""
    new_password = validate_password(payload.get("new_password"))
    row = db.query_one("SELECT password_hash FROM users WHERE id = %s", (current["id"],))
    if not check_password_hash(row["password_hash"], current_password):
        return jsonify({"error": "Your current password is incorrect."}), 400
    db.execute(
        "UPDATE users SET password_hash = %s WHERE id = %s",
        (generate_password_hash(new_password), current["id"]),
    )
    return jsonify({"message": "Password updated."})
