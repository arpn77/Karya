"""Task CRUD, filters, dependencies, permissions and completion guards."""
from __future__ import annotations

from datetime import date, timedelta

from conftest import sign_in


def test_task_filters_and_sorting(client, login_as):
    login_as()
    project_tasks = client.get("/api/tasks?project_id=1").get_json()
    assert project_tasks["count"] == 13

    todo = client.get("/api/tasks?project_id=1&status=todo").get_json()["tasks"]
    assert todo and all(task["status"] == "todo" for task in todo)

    overdue = client.get("/api/tasks?project_id=1&overdue=1").get_json()["tasks"]
    assert len(overdue) == 3
    assert all(task["is_overdue"] for task in overdue)

    matches = client.get("/api/tasks?q=checkout").get_json()["tasks"]
    assert matches and any(task["id"] == 5 for task in matches)
    assert len(matches) < project_tasks["count"]

    sorted_tasks = client.get("/api/tasks?project_id=1&sort=due").get_json()["tasks"]
    due_dates = [task["due_date"] for task in sorted_tasks if task["due_date"]]
    assert due_dates == sorted(due_dates)

    mine = client.get("/api/tasks?mine=1").get_json()
    assert mine["count"] == 0  # the demo manager owns no tasks
    assert client.get("/api/tasks?status=bogus").status_code == 400
    assert client.get("/api/tasks?sort=nope").status_code == 400


def test_member_task_scope_and_cross_project_access(app):
    emma = app.test_client()
    sign_in(emma, "emma.collins@karya.app")
    tasks = emma.get("/api/tasks").get_json()["tasks"]
    assert tasks
    assert {task["project_id"] for task in tasks} <= {1, 2, 3, 4}
    assert emma.get("/api/tasks?project_id=5").status_code == 403
    assert emma.get("/api/tasks/3").status_code == 200
    assert emma.get("/api/tasks/34").status_code == 403


def test_task_detail_includes_graph_and_discussion(client, login_as):
    login_as()
    detail = client.get("/api/tasks/5").get_json()
    task = detail["task"]
    assert task["title"] == "Checkout UI implementation"
    assert task["can_manage"] is True
    assert {row["id"] for row in detail["dependencies"]} == {1, 3}
    assert [row["id"] for row in detail["blockers"]] == [3]
    assert detail["comments"][0]["body"]
    assert detail["activity"]


def test_create_task_with_dependencies_notifies_assignee(app, client, login_as):
    login_as()
    due = (date.today() + timedelta(days=9)).isoformat()
    response = client.post(
        "/api/tasks",
        json={
            "project_id": 1,
            "title": "Regression: paid order confirmation",
            "description": "Created by tests.",
            "assigned_to": 6,
            "priority": "high",
            "status": "todo",
            "start_date": date.today().isoformat(),
            "due_date": due,
            "estimated_hours": 4,
            "dependency_ids": [1],
        },
    )
    assert response.status_code == 201
    task = response.get_json()["task"]
    assert task["open_blockers"] == 0  # task 1 is already completed
    detail = client.get(f"/api/tasks/{task['id']}").get_json()
    assert [row["id"] for row in detail["dependencies"]] == [1]

    emma = app.test_client()
    sign_in(emma, "emma.collins@karya.app")
    notifications = emma.get("/api/notifications").get_json()["notifications"]
    assert any(item["title"] == "New task assigned" for item in notifications)


def test_task_creation_validation(client, login_as):
    login_as()
    base = {"project_id": 1, "title": "Validation task"}
    assert client.post("/api/tasks", json={**base, "priority": "extreme"}).status_code == 400
    assert client.post("/api/tasks", json={**base, "assigned_to": 2}).status_code == 400
    assert (
        client.post(
            "/api/tasks",
            json={
                **base,
                "start_date": "2026-05-10",
                "due_date": "2026-05-01",
            },
        ).status_code
        == 400
    )
    assert (
        client.post("/api/tasks", json={**base, "dependency_ids": [14]}).status_code == 400
    )
    assert client.post("/api/tasks", json={**base, "title": ""}).status_code == 400


def test_cannot_create_a_completed_task_on_unfinished_dependencies(client, login_as):
    login_as()
    response = client.post(
        "/api/tasks",
        json={
            "project_id": 1,
            "title": "Premature completion",
            "status": "completed",
            "dependency_ids": [3],
        },
    )
    assert response.status_code == 409
    assert response.get_json()["blockers"]


def test_dependency_cycles_are_rejected(client, login_as):
    login_as()
    # Task 5 already depends on task 3, so making 3 depend on 5 closes a loop.
    response = client.put("/api/tasks/3", json={"dependency_ids": [5]})
    assert response.status_code == 400
    assert "circular" in response.get_json()["error"].lower()

    self_dependency = client.put("/api/tasks/3", json={"dependency_ids": [3]})
    assert self_dependency.status_code == 400


def test_member_can_only_move_their_own_tasks(app):
    emma = app.test_client()
    sign_in(emma, "emma.collins@karya.app")

    moved = emma.patch("/api/tasks/8/status", json={"status": "in_progress"})
    assert moved.status_code == 200
    assert moved.get_json()["task"]["status"] == "in_progress"

    other = emma.patch("/api/tasks/3/status", json={"status": "in_review"})
    assert other.status_code == 403

    title_edit = emma.put("/api/tasks/8", json={"title": "Renamed by member"})
    assert title_edit.status_code == 403

    hours = emma.put("/api/tasks/8", json={"actual_hours": 3})
    assert hours.status_code == 200
    assert hours.get_json()["task"]["actual_hours"] == 3


def test_manager_can_update_task_fields_and_assignment(client, login_as):
    login_as()
    due = (date.today() + timedelta(days=14)).isoformat()
    response = client.put(
        "/api/tasks/6",
        json={
            "priority": "urgent",
            "estimated_hours": 12,
            "assigned_to": 7,
            "due_date": due,
            "status": "todo",
        },
    )
    assert response.status_code == 200
    task = response.get_json()["task"]
    assert task["priority"] == "urgent"
    assert task["estimated_hours"] == 12
    assert task["assigned_to"] == 7
    assert task["due_date"] == due


def test_blocked_tasks_cannot_complete_until_dependencies_close(client, login_as):
    login_as()
    blocked = client.patch("/api/tasks/5/status", json={"status": "completed"})
    assert blocked.status_code == 409
    assert [row["id"] for row in blocked.get_json()["blockers"]] == [3]

    assert client.patch("/api/tasks/3/status", json={"status": "completed"}).status_code == 200
    now_allowed = client.patch("/api/tasks/5/status", json={"status": "completed"})
    assert now_allowed.status_code == 200
    assert now_allowed.get_json()["task"]["status"] == "completed"

    # Task 9 depended on 5, so it is unblocked as well.
    assert client.patch("/api/tasks/9/status", json={"status": "completed"}).status_code == 200


def test_delete_guards_and_success(client, login_as):
    login_as()
    blocked = client.delete("/api/tasks/5")
    assert blocked.status_code == 409
    assert blocked.get_json()["dependents"]

    removed = client.delete("/api/tasks/13")
    assert removed.status_code == 200
    assert client.get("/api/tasks/13").status_code == 404


def test_comments_and_activity_are_recorded(client, login_as):
    login_as()
    response = client.post("/api/tasks/6/comments", json={"body": "Please review before Friday."})
    assert response.status_code == 201
    comment = response.get_json()["comment"]
    assert comment["body"] == "Please review before Friday."

    comments = client.get("/api/tasks/6/comments").get_json()["comments"]
    assert comments[0]["id"] == comment["id"]

    activity = client.get("/api/activity?limit=30").get_json()["activity"]
    assert any(
        item["action"] == "comment.added" and item["task_id"] == 6 for item in activity
    )

    empty = client.post("/api/tasks/6/comments", json={"body": "   "})
    assert empty.status_code == 400
