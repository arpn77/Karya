"""Team directory metrics and manager-only member administration."""
from __future__ import annotations

from conftest import sign_in


def test_team_directory_exposes_real_workload(client, login_as):
    login_as()
    data = client.get("/api/team").get_json()
    assert data["can_manage"] is True
    assert data["summary"]["total"] == 8
    assert data["summary"]["active"] == 8
    assert data["summary"]["managers"] == 2
    assert data["summary"]["overloaded"] == 6
    assert len(data["members"]) == 8

    for member in data["members"]:
        expected = (
            "overloaded"
            if member["utilization"] > 100
            else "balanced"
            if member["utilization"] >= 60
            else "underutilized"
        )
        assert member["workload_status"] == expected
        if member["workload_status"] == "overloaded":
            assert member["active_hours"] > member["weekly_capacity"]


def test_member_directory_is_read_only(app):
    emma = app.test_client()
    sign_in(emma, "emma.collins@karya.app")
    assert emma.get("/api/team").get_json()["can_manage"] is False
    response = emma.post(
        "/api/team",
        json={
            "name": "Unauthorized",
            "email": "unauthorized@example.com",
            "password": "Strong123",
            "role": "member",
        },
    )
    assert response.status_code == 403


def test_manager_can_create_update_and_deactivate_a_member(client, login_as):
    login_as()
    created = client.post(
        "/api/team",
        json={
            "name": "Test Hire",
            "email": "test.hire@example.com",
            "password": "Strong123",
            "role": "member",
            "job_title": "Analyst",
            "weekly_capacity": 32,
        },
    )
    assert created.status_code == 201
    member = created.get_json()["member"]
    assert member["weekly_capacity"] == 32

    duplicate = client.post(
        "/api/team",
        json={
            "name": "Duplicate",
            "email": "test.hire@example.com",
            "password": "Strong123",
        },
    )
    assert duplicate.status_code == 409

    updated = client.put(
        f"/api/team/{member['id']}",
        json={"weekly_capacity": 36, "job_title": "Senior Analyst"},
    )
    assert updated.status_code == 200
    assert updated.get_json()["member"]["weekly_capacity"] == 36

    invalid = client.put(f"/api/team/{member['id']}", json={"weekly_capacity": 200})
    assert invalid.status_code == 400

    deactivated = client.delete(f"/api/team/{member['id']}")
    assert deactivated.status_code == 200

    fresh = client.application.test_client()
    login = fresh.post(
        "/api/auth/login",
        json={"email": "test.hire@example.com", "password": "Strong123"},
    )
    assert login.status_code == 401


def test_member_administration_guards(client, login_as, app):
    login_as()
    assert client.delete("/api/team/1").status_code == 409  # cannot deactivate yourself
    assert client.delete("/api/team/3").status_code == 409  # Daniel owns open tasks
    assert client.put("/api/team/1", json={"role": "member"}).status_code == 409
    assert client.put("/api/team/2", json={"role": "member"}).status_code == 409  # Priya manages projects

    # A manager can promote a member without open-work restrictions.
    promoted = client.put("/api/team/8", json={"role": "manager"})
    assert promoted.status_code == 200
    assert promoted.get_json()["member"]["role"] == "manager"

    emma = app.test_client()
    sign_in(emma, "emma.collins@karya.app")
    assert emma.put("/api/team/8", json={"job_title": "Nope"}).status_code == 403
