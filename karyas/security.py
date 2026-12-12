"""Sessions, CSRF and authorization decorators."""
from __future__ import annotations

import hmac
import secrets
from functools import wraps

from flask import current_app, g, jsonify, redirect, request, session, url_for

from . import db


def get_current_user():
    """Return the signed-in user once per request, or None."""
    if "current_user" in g:
        return g.current_user
    user_id = session.get("user_id")
    if not user_id:
        g.current_user = None
        return None
    user = db.query_one(
        """SELECT id, name, email, role, job_title, avatar_color,
                  weekly_capacity, is_active, created_at
           FROM users WHERE id = %s AND is_active = 1""",
        (user_id,),
    )
    if user is None:
        session.clear()
    g.current_user = user
    return user


def login_user(user) -> None:
    """Start a fresh session to prevent session fixation."""
    session.clear()
    session.permanent = True
    session["user_id"] = user["id"]
    session["_csrf"] = secrets.token_urlsafe(32)


def logout_user() -> None:
    session.clear()


def csrf_token() -> str:
    token = session.get("_csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf"] = token
    return token


def validate_csrf() -> bool:
    if not current_app.config.get("CSRF_ENABLED", True):
        return True
    if request.method in {"GET", "HEAD", "OPTIONS", "TRACE"}:
        return True
    expected = session.get("_csrf")
    provided = request.headers.get("X-CSRF-Token") or request.form.get("_csrf")
    if not expected or not provided:
        return False
    return hmac.compare_digest(str(expected), str(provided))


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = get_current_user()
        if not user:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required."}), 401
            next_url = request.full_path if request.query_string else request.path
            return redirect(url_for("auth.login_page", next=next_url))
        return view(*args, **kwargs)

    return wrapped


def manager_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        user = get_current_user()
        if user["role"] != "manager":
            if request.path.startswith("/api/"):
                return jsonify({"error": "This action requires a project manager account."}), 403
            return redirect(url_for("dashboard.index"))
        return view(*args, **kwargs)

    return wrapped


def safe_next_url(value: str | None, fallback: str = "/") -> str:
    """Only allow local redirect targets."""
    if not value or not value.startswith("/") or value.startswith("//"):
        return fallback
    return value
