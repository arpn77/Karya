"""Activity logging and in-app notification helpers (always transactional)."""
from __future__ import annotations

from .. import db


def log_activity(conn, *, project_id, task_id, user_id, action, details=None):
    db.execute(
        """INSERT INTO activity_logs (project_id, task_id, user_id, action, details)
           VALUES (%s, %s, %s, %s, %s)""",
        (project_id, task_id, user_id, action, details),
        conn=conn,
        commit=False,
    )


def notify_user(conn, *, user_id, title, message, link=None):
    if not user_id:
        return
    db.execute(
        """INSERT INTO notifications (user_id, title, message, link)
           VALUES (%s, %s, %s, %s)""",
        (user_id, title[:160], message[:500], link),
        conn=conn,
        commit=False,
    )
