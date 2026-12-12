"""Reports: previews, scoping, summaries and CSV export."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from conftest import sign_in

REPORT_TYPES = (
    "project_completion",
    "task_status",
    "team_workload",
    "overdue_tasks",
    "project_risk",
)


@pytest.mark.parametrize("report_type", REPORT_TYPES)
def test_every_report_returns_structured_rows(client, login_as, report_type):
    login_as()
    response = client.get(f"/api/reports?type={report_type}")
    assert response.status_code == 200
    report = response.get_json()
    assert report["type"] == report_type
    assert report["title"]
    assert report["columns"] and all({"key", "label"} <= set(col) for col in report["columns"])
    assert isinstance(report["rows"], list)
    assert report["row_count"] == len(report["rows"])
    assert isinstance(report["summary"], dict)
    assert report["generated_at"]


def test_project_filter_narrows_the_report(client, login_as):
    login_as()
    report = client.get("/api/reports?type=project_risk&project_id=1").get_json()
    assert report["row_count"] == 1
    assert report["rows"][0]["project"] == "Nova Commerce Platform"
    assert report["rows"][0]["score"] > 0


def test_unknown_report_type_is_rejected(client, login_as):
    login_as()
    assert client.get("/api/reports?type=nonsense").status_code == 400


def test_member_reports_are_scoped_to_memberships(app):
    emma = app.test_client()
    sign_in(emma, "emma.collins@karya.app")
    report = emma.get("/api/reports?type=project_completion").get_json()
    names = {row["project"] for row in report["rows"]}
    assert names <= {
        "Nova Commerce Platform",
        "Atlas Mobile App",
        "Helios Design System",
        "Orion Analytics Suite",
    }
    assert "Vertex CRM Migration" not in names
    assert emma.get("/api/reports?type=project_completion&project_id=5").status_code == 403


def test_csv_export_matches_the_preview(client, login_as):
    login_as()
    preview = client.get("/api/reports?type=project_completion&project_id=1").get_json()
    response = client.get("/api/reports/export?type=project_completion&project_id=1")
    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    disposition = response.headers["Content-Disposition"]
    assert "attachment" in disposition
    assert "karya_project_completion_" in disposition

    text = response.get_data(as_text=True)
    assert text.startswith("\ufeff")
    lines = [line for line in text.splitlines() if line.strip()]
    assert len(lines) == preview["row_count"] + 1
    assert "Project" in lines[0]
    assert "Nova Commerce Platform" in text


def test_csv_export_escapes_formula_like_titles(client, login_as):
    login_as()
    created = client.post(
        "/api/tasks",
        json={
            "project_id": 1,
            "title": "=HYPERLINK(evil)",
            "due_date": (date.today() - timedelta(days=2)).isoformat(),
            "status": "todo",
        },
    )
    assert created.status_code == 201

    response = client.get("/api/reports/export?type=overdue_tasks&project_id=1")
    text = response.get_data(as_text=True)
    assert "'=HYPERLINK(evil)" in text
