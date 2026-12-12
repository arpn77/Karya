"""Karya Pulse API: workload, dependencies, risk and read-only simulation."""
from __future__ import annotations

from flask import Blueprint, jsonify, render_template, request

from ..security import get_current_user, login_required
from ..services.dependencies import dependency_graph
from ..services.permissions import can_manage_project, require_manage, require_view
from ..services.risk import compute_project_risk
from ..services.simulator import simulate
from ..services.workload import project_workload
from ..utils import (
    ValidationError,
    parse_date,
    parse_float,
    parse_int,
    require_json,
)

pulse_bp = Blueprint("pulse", __name__)


@pulse_bp.get("/pulse")
@login_required
def pulse_page():
    return render_template("pulse.html", page_title="Karya Pulse", active_page="pulse")


def _project_arg() -> int:
    project_id = parse_int(request.args.get("project_id"), "Project", required=True)
    return project_id


def _capacity_arg() -> float | None:
    raw = request.args.get("capacity")
    if raw in (None, ""):
        return None
    return parse_float(raw, "Weekly capacity", required=True, minimum=1, maximum=168)


@pulse_bp.get("/api/pulse/workload")
@login_required
def workload():
    user = get_current_user()
    project_id = _project_arg()
    project, error = require_view(user, project_id)
    if error:
        return error
    capacity = _capacity_arg()
    result = project_workload(project_id, capacity_override=capacity)
    return jsonify({
        "project": {"id": project["id"], "name": project["name"]},
        "capacity_override": capacity,
        "capacity_note": (
            f"Using a shared planning capacity of {capacity:g}h/week."
            if capacity is not None
            else "Using each member's saved weekly capacity."
        ),
        **result,
    })


@pulse_bp.get("/api/pulse/dependencies")
@login_required
def dependencies():
    user = get_current_user()
    project_id = _project_arg()
    project, error = require_view(user, project_id)
    if error:
        return error
    graph = dependency_graph(project_id)
    return jsonify({
        "project": {"id": project["id"], "name": project["name"]},
        "graph": graph,
        "legend": {
            "blocked": "A task with at least one unfinished dependency",
            "blocking": "An unfinished task that prevents downstream work",
        },
    })


@pulse_bp.get("/api/pulse/risk")
@login_required
def risk():
    user = get_current_user()
    project_id = _project_arg()
    project, error = require_view(user, project_id)
    if error:
        return error
    return jsonify({
        "project": {"id": project["id"], "name": project["name"]},
        "risk": compute_project_risk(project_id),
    })


@pulse_bp.post("/api/pulse/simulate")
@login_required
def simulate_scenario():
    """Run a hypothetical schedule calculation. This handler writes nothing."""
    user = get_current_user()
    payload = require_json()
    project_id = parse_int(payload.get("project_id"), "Project", required=True)
    project, error = require_manage(user, project_id)
    if error:
        return error
    if not can_manage_project(user, project):
        return jsonify({"error": "Only project managers can run simulations."}), 403

    scenario_type = payload.get("scenario_type")
    task_id = parse_int(payload.get("task_id"), "Task", required=True)
    capacity = None
    if payload.get("capacity") not in (None, ""):
        capacity = parse_float(payload.get("capacity"), "Weekly capacity",
                               required=True, minimum=1, maximum=168)
    days = payload.get("days")
    extra_hours = payload.get("extra_hours")
    new_deadline = None
    if scenario_type == "change_deadline":
        new_deadline = parse_date(payload.get("new_deadline"), "New deadline", required=True)
    new_assignee_id = parse_int(payload.get("new_assignee_id"), "New assignee")

    result = simulate(
        project,
        scenario_type,
        task_id,
        days=int(days) if days not in (None, "") else None,
        new_deadline=new_deadline,
        new_assignee_id=new_assignee_id,
        extra_hours=float(extra_hours) if extra_hours not in (None, "") else None,
        capacity_override=capacity,
    )
    return jsonify({"simulation": result})
