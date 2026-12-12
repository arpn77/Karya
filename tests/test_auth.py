"""Authentication, registration, profile and CSRF behaviour."""
from __future__ import annotations

import re

from conftest import sign_in


def test_login_success_and_session(client):
    sign_in(client)
    me = client.get("/api/auth/me").get_json()["user"]
    assert me["email"] == "demo@karya.app"
    assert me["role"] == "manager"
    assert "password_hash" not in me


def test_all_seeded_personas_share_the_demo_password(app):
    for email, role in (
        ("emma.collins@karya.app", "member"),
        ("priya.sharma@karya.app", "manager"),
        ("alex.morgan@karya.app", "member"),
    ):
        fresh = app.test_client()
        user = sign_in(fresh, email)
        assert user["role"] == role


def test_login_rejects_bad_credentials(client):
    response = client.post(
        "/api/auth/login", json={"email": "demo@karya.app", "password": "wrongpass1"}
    )
    assert response.status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_anonymous_pages_redirect_and_apis_return_401(client):
    page = client.get("/")
    assert page.status_code == 302
    assert page.headers["Location"].startswith("/login?")
    assert "next=" in page.headers["Location"]

    followed = client.get("/", follow_redirects=True)
    assert followed.status_code == 200
    assert "Sign in to your workspace" in followed.get_data(as_text=True)

    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/tasks").status_code == 401


def test_register_logs_in_as_member_and_rejects_duplicates(client):
    payload = {
        "name": "New Teammate",
        "email": "new.teammate@example.com",
        "password": "Strong123",
        "job_title": "Analyst",
    }
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 201
    user = response.get_json()["user"]
    assert user["role"] == "member"
    assert client.get("/api/auth/me").get_json()["user"]["id"] == user["id"]

    duplicate = client.post("/api/auth/register", json=payload)
    assert duplicate.status_code == 409


def test_registration_validation(client):
    response = client.post(
        "/api/auth/register", json={"name": "A", "email": "not-an-email", "password": "short"}
    )
    assert response.status_code == 400
    weak = client.post(
        "/api/auth/register",
        json={"name": "Valid Name", "email": "valid@example.com", "password": "onlyletters"},
    )
    assert weak.status_code == 400


def test_logout_clears_the_session(client, login_as):
    login_as()
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_browser_logout_link_clears_the_session(client, login_as):
    login_as()
    response = client.get("/logout")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    assert client.get("/api/auth/me").status_code == 401


def test_method_errors_distinguish_api_calls_from_browser_navigation(client, login_as):
    login_as()
    api = client.get("/api/auth/logout")
    assert api.status_code == 405
    assert api.mimetype == "application/json"
    assert "POST" in api.get_json()["error"]
    assert "POST" in api.headers["Allow"]

    browser = client.get(
        "/api/auth/logout", headers={"Accept": "text/html,application/xhtml+xml"}
    )
    assert browser.status_code == 405
    assert browser.mimetype == "text/html"
    body = browser.get_data(as_text=True)
    assert "405" in body
    assert "accepts POST" in body


def test_profile_update_and_password_change(client, login_as):
    login_as()
    response = client.put(
        "/api/auth/profile",
        json={
            "name": "Aarav Mehta",
            "job_title": "Director of Engineering",
            "weekly_capacity": 32,
            "avatar_color": "#123456",
        },
    )
    assert response.status_code == 200
    user = response.get_json()["user"]
    assert user["weekly_capacity"] == 32
    assert user["job_title"] == "Director of Engineering"

    invalid_color = client.put("/api/auth/profile", json={"avatar_color": "purple"})
    assert invalid_color.status_code == 400
    invalid_capacity = client.put("/api/auth/profile", json={"weekly_capacity": 200})
    assert invalid_capacity.status_code == 400

    wrong = client.post(
        "/api/auth/password",
        json={"current_password": "Nope12345", "new_password": "NewPass123"},
    )
    assert wrong.status_code == 400
    changed = client.post(
        "/api/auth/password",
        json={"current_password": "Demo@123", "new_password": "NewPass123"},
    )
    assert changed.status_code == 200

    client.post("/api/auth/logout")
    old = client.post(
        "/api/auth/login", json={"email": "demo@karya.app", "password": "Demo@123"}
    )
    assert old.status_code == 401
    new = client.post(
        "/api/auth/login", json={"email": "demo@karya.app", "password": "NewPass123"}
    )
    assert new.status_code == 200


def test_csrf_is_enforced_when_enabled(app, client):
    app.config["CSRF_ENABLED"] = True
    page = client.get("/login")
    match = re.search(r'name="csrf-token" content="([^"]+)"', page.get_data(as_text=True))
    assert match, "login page must expose a CSRF meta token"
    token = match.group(1)

    missing = client.post(
        "/api/auth/login", json={"email": "demo@karya.app", "password": "Demo@123"}
    )
    assert missing.status_code == 400

    allowed = client.post(
        "/api/auth/login",
        json={"email": "demo@karya.app", "password": "Demo@123"},
        headers={"X-CSRF-Token": token},
    )
    assert allowed.status_code == 200


def test_pages_render_for_a_signed_in_user(client, login_as):
    login_as()
    pages = {
        "/": 'id="stat-grid"',
        "/projects": 'id="project-grid"',
        "/projects/1": 'id="detail-hero"',
        "/tasks": 'id="task-table-body"',
        "/kanban": 'id="kanban-board"',
        "/team": 'id="team-grid"',
        "/pulse": 'id="dependency-canvas"',
        "/reports": 'id="report-table"',
        "/settings": 'id="profile-form"',
    }
    for path, marker in pages.items():
        response = client.get(path)
        body = response.get_data(as_text=True)
        assert response.status_code == 200, path
        assert marker in body, f"{path} is missing {marker}"
        assert "Internal Server Error" not in body
