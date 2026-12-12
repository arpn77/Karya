"""Dashboard aggregates, charts, scoping and shared search/notifications."""
from __future__ import annotations

from conftest import sign_in


def test_dashboard_stats_come_from_the_database(client, login_as):
    login_as()
    data = client.get("/api/dashboard").get_json()
    stats = data["stats"]
    assert stats["total_projects"] == 6
    assert stats["active_projects"] == 3
    assert stats["completed_projects"] == 1
    assert stats["planning_projects"] == 1
    assert stats["on_hold_projects"] == 1
    assert stats["total_tasks"] == 40
    assert stats["completed_tasks"] == 8
    assert stats["pending_tasks"] == 32
    assert stats["overdue_tasks"] == 6
    assert stats["team_size"] == 8
    assert stats["my_open_tasks"] == 0

    assert len(data["charts"]["status"]) == 4
    assert len(data["charts"]["priority"]) == 4
    assert len(data["charts"]["trend"]["labels"]) == 6
    assert len(data["projects"]) == 6
    assert data["risk_alerts"]
    assert data["risk_alerts"][0]["level"] in {"high", "medium"}
    assert data["workload"]
    assert data["recent_activity"]


def test_dashboard_project_scope(client, login_as):
    login_as()
    data = client.get("/api/dashboard?project_id=1").get_json()
    assert data["stats"]["total_projects"] == 1
    assert data["stats"]["total_tasks"] == 13
    assert data["stats"]["completed_tasks"] == 2
    assert data["stats"]["overdue_tasks"] == 3
    assert data["scope"]["project_id"] == 1


def test_member_dashboard_is_scoped_to_memberships(app):
    emma = app.test_client()
    sign_in(emma, "emma.collins@karya.app")
    data = emma.get("/api/dashboard").get_json()
    assert data["stats"]["total_projects"] == 4
    assert data["stats"]["my_open_tasks"] == 5
    assert {project["id"] for project in data["projects"]} <= {1, 2, 3, 4}
    assert emma.get("/api/dashboard?project_id=5").status_code == 403


def test_global_search_respects_access(app):
    manager = app.test_client()
    sign_in(manager)
    results = manager.get("/api/search?q=checkout").get_json()
    assert results["tasks"]
    assert any("checkout" in task["title"].lower() for task in results["tasks"])
    assert manager.get("/api/search?q=nova").get_json()["projects"]

    short = manager.get("/api/search?q=a").get_json()
    assert short == {"projects": [], "tasks": [], "members": []}

    emma = app.test_client()
    sign_in(emma, "emma.collins@karya.app")
    scoped = emma.get("/api/search?q=migration").get_json()
    for task in scoped["tasks"]:
        assert task["project_id"] in {1, 2, 3, 4}


def test_comment_notifications_and_mark_read(app, client, login_as):
    login_as()
    emma = app.test_client()
    sign_in(emma, "emma.collins@karya.app")

    before = emma.get("/api/notifications").get_json()
    before_unread = before["unread"]

    # Aarav comments on Emma's task; she should receive a notification.
    assert client.post("/api/tasks/11/comments", json={"body": "Please pick this up today."}).status_code == 201

    after = emma.get("/api/notifications").get_json()
    assert after["unread"] == before_unread + 1
    latest = after["notifications"][0]
    assert latest["title"] == "New comment"
    assert latest["is_read"] == 0

    marked = emma.post(f"/api/notifications/{latest['id']}/read")
    assert marked.status_code == 200
    assert emma.get("/api/notifications").get_json()["unread"] == before_unread

    assert emma.post("/api/notifications/read-all").status_code == 200
    assert emma.get("/api/notifications").get_json()["unread"] == 0
