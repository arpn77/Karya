"""Project visibility, CRUD permissions, membership and delete guards."""
from __future__ import annotations

from datetime import date, timedelta

from conftest import sign_in


def test_manager_sees_every_project_and_can_manage_own(client, login_as):
    login_as()
    projects = client.get("/api/projects").get_json()["projects"]
    assert len(projects) == 6
    manageable = {project["id"] for project in projects if project["can_manage"]}
    assert manageable == {1, 2, 6}


def test_member_only_sees_projects_they_belong_to(app):
    emma = app.test_client()
    sign_in(emma, "emma.collins@karya.app")
    projects = emma.get("/api/projects").get_json()["projects"]
    assert {project["id"] for project in projects} == {1, 2, 3, 4}
    assert not any(project["can_manage"] for project in projects)
    assert emma.get("/api/projects/5").status_code == 403
    assert emma.get("/projects/5").status_code == 403


def test_member_cannot_create_a_project(app):
    emma = app.test_client()
    sign_in(emma, "emma.collins@karya.app")
    response = emma.post(
        "/api/projects",
        json={
            "name": "Sneaky Project",
            "start_date": date.today().isoformat(),
            "deadline": (date.today() + timedelta(days=30)).isoformat(),
        },
    )
    assert response.status_code == 403


def test_manager_creates_project_with_members(client, login_as):
    login_as()
    payload = {
        "name": "Test Launch",
        "description": "A project created by the test suite.",
        "start_date": date.today().isoformat(),
        "deadline": (date.today() + timedelta(days=60)).isoformat(),
        "status": "planning",
        "member_ids": [3, 6],
    }
    response = client.post("/api/projects", json=payload)
    assert response.status_code == 201
    project = response.get_json()["project"]
    assert project["name"] == "Test Launch"

    detail = client.get(f"/api/projects/{project['id']}").get_json()
    assert detail["can_manage"] is True
    assert {member["id"] for member in detail["members"]} == {1, 3, 6}

    invalid = client.post(
        "/api/projects",
        json={"name": "Bad Dates", "start_date": "2026-02-01", "deadline": "2026-01-01"},
    )
    assert invalid.status_code == 400
    invalid_member = client.post(
        "/api/projects", json={**payload, "name": "Bad Member", "member_ids": [2, 999]}
    )
    assert invalid_member.status_code == 400


def test_project_write_permissions_are_project_specific(app, client, login_as):
    login_as()
    update = client.put("/api/projects/1", json={"description": "Updated description"})
    assert update.status_code == 200

    # Aarav is a global manager but not the manager of Helios (Priya owns it).
    forbidden = client.put("/api/projects/3", json={"description": "Should not work"})
    assert forbidden.status_code == 403

    emma = app.test_client()
    sign_in(emma, "emma.collins@karya.app")
    member_forbidden = emma.put("/api/projects/1", json={"description": "Member edit"})
    assert member_forbidden.status_code == 403

    priya = app.test_client()
    sign_in(priya, "priya.sharma@karya.app")
    assert priya.put("/api/projects/3", json={"description": "Priya edit"}).status_code == 200


def test_project_cannot_complete_while_tasks_are_open(client, login_as):
    login_as()
    response = client.put("/api/projects/1", json={"status": "completed"})
    assert response.status_code == 409


def test_project_delete_requires_exact_name_confirmation(client, login_as):
    login_as()
    project = client.post(
        "/api/projects",
        json={
            "name": "Deletion Drill",
            "start_date": date.today().isoformat(),
            "deadline": (date.today() + timedelta(days=20)).isoformat(),
        },
    ).get_json()["project"]

    task = client.post(
        "/api/tasks",
        json={"project_id": project["id"], "title": "Temporary task"},
    )
    assert task.status_code == 201

    missing = client.delete(f"/api/projects/{project['id']}")
    assert missing.status_code == 409
    assert missing.get_json()["requires_confirmation"] is True

    wrong = client.delete(
        f"/api/projects/{project['id']}", json={"confirm_name": "deletion drill"}
    )
    assert wrong.status_code == 409

    accepted = client.delete(
        f"/api/projects/{project['id']}", json={"confirm_name": "Deletion Drill"}
    )
    assert accepted.status_code == 200
    assert client.get(f"/api/projects/{project['id']}").status_code == 404


def test_membership_updates_block_removing_active_task_owners(client, login_as):
    login_as()
    current = client.get("/api/projects/1/members").get_json()["members"]
    current_ids = [member["id"] for member in current]
    assert set(current_ids) == {1, 3, 4, 6, 7}

    blocked = client.put(
        "/api/projects/1/members",
        json={"member_ids": [member_id for member_id in current_ids if member_id != 3]},
    )
    assert blocked.status_code == 409
    assert blocked.get_json()["blocking_tasks"]

    added = client.put("/api/projects/1/members", json={"member_ids": current_ids + [8]})
    assert added.status_code == 200
    assert 8 in {member["id"] for member in added.get_json()["members"]}

    removed = client.delete("/api/projects/1/members/8")
    assert removed.status_code == 200
    assert 8 not in {member["id"] for member in removed.get_json()["members"]}

    manager_removed = client.delete("/api/projects/1/members/1")
    assert manager_removed.status_code == 409

    busy_removed = client.delete("/api/projects/1/members/3")
    assert busy_removed.status_code == 409


def test_project_detail_aggregates_risk_and_counts(client, login_as):
    login_as()
    detail = client.get("/api/projects/1").get_json()
    assert detail["task_counts"]["total"] == 13
    assert detail["task_counts"]["completed"] == 2
    assert detail["tasks_by_status"]["in_progress"] == 2
    assert 0 <= detail["risk"]["score"] <= 100
    assert detail["risk"]["level"] == "high"
    assert len(detail["activity"]) > 0
