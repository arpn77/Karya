"""Kanban moves: status persistence and dependency-blocked completion."""
from __future__ import annotations

from conftest import sign_in


def test_kanban_status_change_persists(client, login_as):
    login_as()
    response = client.patch("/api/tasks/6/status", json={"status": "in_progress"})
    assert response.status_code == 200
    assert response.get_json()["task"]["status"] == "in_progress"

    listed = client.get("/api/tasks?project_id=1&status=in_progress").get_json()["tasks"]
    assert 6 in {task["id"] for task in listed}

    invalid = client.patch("/api/tasks/6/status", json={"status": "done"})
    assert invalid.status_code == 400


def test_blocked_card_cannot_be_dropped_into_completed(client, login_as):
    login_as()
    detail = client.get("/api/tasks/10").get_json()
    assert detail["blockers"], "fixture expects task 10 to be blocked"

    rejected = client.patch("/api/tasks/10/status", json={"status": "completed"})
    assert rejected.status_code == 409
    assert rejected.get_json()["blockers"]

    unchanged = client.get("/api/tasks/10").get_json()["task"]
    assert unchanged["status"] == "todo"


def test_members_can_only_move_their_own_cards(app):
    emma = app.test_client()
    sign_in(emma, "emma.collins@karya.app")
    assert emma.patch("/api/tasks/8/status", json={"status": "in_review"}).status_code == 200
    assert emma.patch("/api/tasks/11/status", json={"status": "in_progress"}).status_code == 200
    assert emma.patch("/api/tasks/4/status", json={"status": "completed"}).status_code == 403
