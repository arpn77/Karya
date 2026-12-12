"""Application factory and shared Flask configuration for Karya."""
from __future__ import annotations

import os
from datetime import date, datetime, time
from decimal import Decimal

from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session
from flask.json.provider import DefaultJSONProvider

from . import db
from .security import csrf_token, get_current_user, validate_csrf
from .utils import ValidationError


class KaryaJSONProvider(DefaultJSONProvider):
    """Serialize MySQL Decimal/date values into clean JSON primitives."""

    @staticmethod
    def default(value):
        if isinstance(value, Decimal):
            return float(value)
        if isinstance(value, (date, datetime)):
            return value.isoformat()
        if isinstance(value, time):
            return value.isoformat()
        return DefaultJSONProvider.default(value)


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def create_app(test_config: dict | None = None) -> Flask:
    """Create the Flask application.

    Blueprints are deliberately split by domain (auth, projects, tasks,
    team, pulse, reports) and heavy calculations live in services/ so the
    request handlers stay readable.
    """
    load_dotenv()

    app = Flask(__name__, template_folder="../templates", static_folder="../static")
    app.json = KaryaJSONProvider(app)

    app.config.from_mapping(
        SECRET_KEY=os.getenv("SECRET_KEY", "dev-only-change-me"),
        MYSQL={
            "host": os.getenv("MYSQL_HOST", "127.0.0.1"),
            "port": int(os.getenv("MYSQL_PORT", "3306")),
            "user": os.getenv("MYSQL_USER", "root"),
            "password": os.getenv("MYSQL_PASSWORD", ""),
            "database": os.getenv("MYSQL_DB", "task_manager_db"),
        },
        MYSQL_TEST_DB=os.getenv("MYSQL_TEST_DB", "task_manager_test_db"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=_env_bool("SESSION_COOKIE_SECURE", False),
        PERMANENT_SESSION_LIFETIME=60 * 60 * 8,
        CSRF_ENABLED=not _env_bool("TESTING", False),
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
    )

    if test_config:
        app.config.update(test_config)

    db.init_app(app)

    from .blueprints.auth import auth_bp
    from .blueprints.core import core_bp
    from .blueprints.dashboard import dashboard_bp
    from .blueprints.projects import projects_bp
    from .blueprints.pulse import pulse_bp
    from .blueprints.reports import reports_bp
    from .blueprints.tasks import tasks_bp
    from .blueprints.team import team_bp

    for blueprint in (
        auth_bp,
        core_bp,
        dashboard_bp,
        projects_bp,
        tasks_bp,
        team_bp,
        pulse_bp,
        reports_bp,
    ):
        app.register_blueprint(blueprint)

    @app.before_request
    def _csrf_protection():
        if not validate_csrf():
            return jsonify({"error": "Invalid or missing CSRF token."}), 400
        return None

    @app.context_processor
    def _inject_globals():
        user = get_current_user()
        notifications = []
        unread = 0
        if user:
            rows = db.query_all(
                """SELECT id, title, message, link, is_read, created_at
                   FROM notifications WHERE user_id = %s
                   ORDER BY created_at DESC LIMIT 8""",
                (user["id"],),
            )
            notifications = rows
            unread = sum(1 for row in rows if not row["is_read"])
        return {
            "current_user": user,
            "csrf_token": csrf_token(),
            "nav_notifications": notifications,
            "nav_unread": unread,
            "today": date.today(),
        }

    def _wants_json_error() -> bool:
        """API paths answer in JSON unless a browser tab navigated there."""
        if not request.path.startswith("/api/"):
            return False
        accept = (request.headers.get("Accept") or "").lower()
        return "text/html" not in accept or "application/json" in accept

    @app.errorhandler(ValidationError)
    def _validation_error(error):
        if _wants_json_error():
            return jsonify({"error": str(error)}), 400
        return render_template("error.html", code=400, message=str(error)), 400

    @app.errorhandler(404)
    def _not_found(error):
        if _wants_json_error():
            return jsonify({"error": "Not found."}), 404
        return render_template("error.html", code=404, message="We could not find that page."), 404

    @app.errorhandler(403)
    def _forbidden(error):
        if _wants_json_error():
            return jsonify({"error": "You do not have permission to do that."}), 403
        return render_template("error.html", code=403, message="You do not have access to this area."), 403

    @app.errorhandler(405)
    def _method_not_allowed(error):
        raw = sorted(getattr(error, "valid_methods", None) or [])
        allowed = ", ".join(m for m in raw if m not in {"OPTIONS", "HEAD"})
        if _wants_json_error():
            message = "Method not allowed."
            if allowed:
                message = f"Method not allowed. Use {allowed}."
            response = jsonify({"error": message})
            if raw:
                response.headers["Allow"] = ", ".join(raw)
            return response, 405
        message = "That request method is not supported"
        if allowed:
            message += f" — this endpoint accepts {allowed}"
        return render_template("error.html", code=405, message=message + "."), 405

    @app.errorhandler(500)
    def _server_error(error):
        app.logger.exception("Unhandled server error")
        if _wants_json_error():
            return jsonify({"error": "An unexpected server error occurred."}), 500
        return render_template("error.html", code=500, message="Something went wrong on our side."), 500

    @app.after_request
    def _security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    return app
