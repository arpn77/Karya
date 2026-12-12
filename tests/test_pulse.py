"""Karya Pulse: workload, dependencies, risk and read-only simulation."""
from __future__ import annotations

from datetime import date, timedelta

from conftest import sign_in


def test_workload_matches_seeded_capacity_pressure(client, login_as):
    login_as()
    data = client.get("/api/pulse/workload?project_id=1&capacity=40").get_json()
    assert data["summary"]["overloaded"] == 2
    assert data["summary"]["underutilized"] == 3
    assert data["summary"]["total_active_hours"] == 132
    assert data["capacity_note"].startswith("Using a shared planning capacity")

    members = {member["name"]: member for member in data["members"]}
    assert members["Sarah Kim"]["utilization"] == 135
    assert members["Sarah Kim"]["status"] == "overloaded"
    assert members["Daniel Carter"]["utilization"] == 110
    assert members["Alex Morgan"]["utilization"] == 45
    assert members["Aarav Mehta"]["utilization"] == 0

    suggestions = data["suggestions"]
    assert suggestions
    for suggestion in suggestions:
        assert suggestion["task_hours"] > 0
        assert suggestion["after"]["from_hours"] < suggestion["from_member"]["active_hours"]
        assert suggestion["after"]["to_remaining"] >= 0
        assert suggestion["from_member"]["utilization"] > 100
        assert suggestion["to_member"]["utilization"] < 100


def test_workload_capacity_override_changes_every_member(client, login_as):
    login_as()
    data = client.get("/api/pulse/workload?project_id=1&capacity=20").get_json()
    assert data["summary"]["capacity_override"] == 20
    assert all(member["capacity"] == 20 for member in data["members"])
    assert data["members"][0]["utilization"] >= 200
    assert client.get("/api/pulse/workload?project_id=1&capacity=0").status_code == 400


def test_member_cannot_read_pulse_for_an_unrelated_project(app):
    emma = app.test_client()
    sign_in(emma, "emma.collins@karya.app")
    assert emma.get("/api/pulse/workload?project_id=1").status_code == 200
    assert emma.get("/api/pulse/workload?project_id=5").status_code == 403
    assert emma.get("/api/pulse/risk?project_id=5").status_code == 403
    assert emma.get("/api/pulse/dependencies?project_id=5").status_code == 403


def test_dependency_graph_reports_blocked_and_downstream(client, login_as):
    login_as()
    data = client.get("/api/pulse/dependencies?project_id=1").get_json()["graph"]
    assert data["stats"]["total_tasks"] == 13
    assert data["stats"]["dependency_count"] == 6
    assert data["stats"]["blocked_count"] == 4
    assert data["stats"]["blocking_count"] == 3
    assert data["levels"] == 3
    assert data["cycle_detected"] is False
    assert {task["id"] for task in data["blocked_tasks"]} == {5, 9, 10, 11}

    edges = {(edge["from"], edge["to"]) for edge in data["edges"]}
    assert (3, 5) in edges and (5, 9) in edges and (4, 11) in edges

    blocking = {task["id"]: task for task in data["blocking_tasks"]}
    assert set(blocking) == {3, 4, 5}
    assert {row["id"] for row in blocking[5]["affected_tasks"]} == {9, 10}
    assert {row["id"] for row in blocking[3]["affected_tasks"]} >= {5}


def test_risk_score_is_transparent_and_consistent(client, login_as):
    login_as()
    risk = client.get("/api/pulse/risk?project_id=1").get_json()["risk"]
    assert 0 <= risk["score"] <= 100
    assert risk["level"] == "high"
    assert risk["label"] == "High Risk"
    assert [factor["key"] for factor in risk["factors"]] == ["overdue", "blocked", "workload"]
    assert [factor["weight"] for factor in risk["factors"]] == [40, 35, 25]
    assert risk["weights"] == {"overdue": 0.4, "blocked": 0.35, "workload": 0.25}

    points = sum(factor["points"] for factor in risk["factors"])
    assert abs(points - risk["score"]) <= 0.2

    assert risk["metrics"]["open_tasks"] == 11
    assert risk["metrics"]["overdue_tasks"] == 3
    assert risk["metrics"]["blocked_tasks"] == 4
    assert risk["metrics"]["overloaded_members"] == 2
    assert len(risk["reasons"]) == 3
    assert risk["recommended_actions"]
    assert risk["contributing_tasks"]

    low = client.get("/api/pulse/risk?project_id=4").get_json()["risk"]
    assert low["score"] < risk["score"]
    assert low["level"] in {"low", "medium"}


def test_delay_simulation_reports_baseline_and_impact(client, login_as):
    login_as()
    baseline = client.get("/api/projects/1").get_json()["risk"]
    assert baseline["score"] > 0
    response = client.post(
        "/api/pulse/simulate",
        json={"project_id": 1, "scenario_type": "delay_task", "task_id": 12, "days": 30},
    )
    assert response.status_code == 200
    result = response.get_json()["simulation"]
    assert result["scenario"]["type"] == "delay_task"
    assert result["scenario"]["task_title"] == "Promo code engine"
    assert result["completion_impact_days"] > 0
    assert result["simulated_projected_completion"] > result["original_projected_completion"]
    assert result["assumptions"]
    assert result["deadline_buffer_after"] == (
        result["deadline_buffer_before"] - result["completion_impact_days"]
    )

    impact = (
        date.fromisoformat(result["simulated_projected_completion"])
        - date.fromisoformat(result["original_projected_completion"])
    ).days
    assert impact == result["completion_impact_days"]


def test_deadline_and_duration_scenarios(client, login_as):
    login_as()
    new_deadline = (date.today() + timedelta(days=45)).isoformat()
    deadline = client.post(
        "/api/pulse/simulate",
        json={
            "project_id": 1,
            "scenario_type": "change_deadline",
            "task_id": 12,
            "new_deadline": new_deadline,
        },
    )
    assert deadline.status_code == 200
    deadline_result = deadline.get_json()["simulation"]
    assert deadline_result["completion_impact_days"] > 0
    assert deadline_result["task"]["simulated_projected_finish"] >= new_deadline

    duration = client.post(
        "/api/pulse/simulate",
        json={
            "project_id": 1,
            "scenario_type": "increase_duration",
            "task_id": 12,
            "extra_hours": 240,
        },
    )
    assert duration.status_code == 200
    duration_result = duration.get_json()["simulation"]
    assert duration_result["completion_impact_days"] > 0


def test_reassignment_scenario_reports_workload_changes(client, login_as):
    login_as()
    response = client.post(
        "/api/pulse/simulate",
        json={
            "project_id": 1,
            "scenario_type": "reassign_task",
            "task_id": 3,
            "new_assignee_id": 6,
        },
    )
    assert response.status_code == 200
    result = response.get_json()["simulation"]
    assert result["scenario"]["type"] == "reassign_task"
    rows = {row["member"]: row for row in result["workload_changes"]}
    assert "Emma Collins" in rows and "Daniel Carter" in rows
    assert rows["Emma Collins"]["after_hours"] > rows["Emma Collins"]["before_hours"]
    assert rows["Daniel Carter"]["after_hours"] < rows["Daniel Carter"]["before_hours"]


def test_simulation_rejects_invalid_requests(client, login_as):
    login_as()
    member = client.post(
        "/api/pulse/simulate",
        json={"project_id": 1, "scenario_type": "delay_task", "task_id": 12, "days": 5},
    )
    assert member.status_code == 200  # demo is the project manager

    bad_scenario = client.post(
        "/api/pulse/simulate",
        json={"project_id": 1, "scenario_type": "teleport", "task_id": 12},
    )
    assert bad_scenario.status_code == 400

    completed = client.post(
        "/api/pulse/simulate",
        json={"project_id": 1, "scenario_type": "delay_task", "task_id": 1, "days": 5},
    )
    assert completed.status_code == 400

    other_project_task = client.post(
        "/api/pulse/simulate",
        json={"project_id": 1, "scenario_type": "delay_task", "task_id": 14, "days": 5},
    )
    assert other_project_task.status_code == 400


def test_members_cannot_run_simulation(app):
    emma = app.test_client()
    sign_in(emma, "emma.collins@karya.app")
    response = emma.post(
        "/api/pulse/simulate",
        json={"project_id": 1, "scenario_type": "delay_task", "task_id": 12, "days": 5},
    )
    assert response.status_code == 403


def test_simulation_never_writes_to_the_database(client, login_as, snapshot):
    login_as()
    before = snapshot()
    scenarios = [
        {"scenario_type": "delay_task", "task_id": 12, "days": 14},
        {"scenario_type": "increase_duration", "task_id": 3, "extra_hours": 40},
        {
            "scenario_type": "reassign_task",
            "task_id": 4,
            "new_assignee_id": 6,
        },
        {
            "scenario_type": "change_deadline",
            "task_id": 6,
            "new_deadline": (date.today() + timedelta(days=25)).isoformat(),
        },
    ]
    for scenario in scenarios:
        response = client.post("/api/pulse/simulate", json={"project_id": 1, **scenario})
        assert response.status_code == 200, response.get_json()
    after = snapshot()
    assert before == after
