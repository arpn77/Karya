"""Karya Pulse - Rule-based Project Risk Analysis.

Transparent scoring (0-100), documented in README and shown in the UI:

  overdue component   (40%)  min(100, overdue_ratio   * 200)
  blocked component   (35%)  min(100, blocked_ratio   * 250)
  workload component  (25%)  min(100, overload_ratio  * 200)

Ratios use open (unfinished) tasks for overdue/blocked and members with
active work for workload. Saturation multipliers make severe but small
teams register honestly. Categories: Low < 35, Medium < 65, High >= 65.

This is a rule-based decision-support engine; it is not AI/ML.
"""
from __future__ import annotations

from .dependencies import dependency_graph
from .workload import active_tasks, calculate_workload, project_members

WEIGHTS = {"overdue": 0.40, "blocked": 0.35, "workload": 0.25}


def _level(score: float) -> str:
    if score >= 65:
        return "high"
    if score >= 35:
        return "medium"
    return "low"


def compute_project_risk(project_id: int) -> dict:
    graph = dependency_graph(project_id)
    nodes = graph["nodes"]
    open_nodes = [node for node in nodes if node["status"] != "completed"]
    overdue = [node for node in open_nodes if node["due_date"] and node["due_date"] < _today()]
    blocked = [node for node in open_nodes if node["is_blocked"]]

    workload = calculate_workload(
        project_members(project_id),
        active_tasks(project_id),
        generate_suggestions=False,
    )
    members_with_work = [row for row in workload["members"] if row["task_count"] > 0]
    overloaded = [row for row in members_with_work if row["status"] == "overloaded"]

    open_count = len(open_nodes)
    overdue_ratio = len(overdue) / open_count if open_count else 0.0
    blocked_ratio = len(blocked) / open_count if open_count else 0.0
    overload_ratio = len(overloaded) / len(members_with_work) if members_with_work else 0.0

    overdue_score = min(100.0, overdue_ratio * 100 * 2.0)
    blocked_score = min(100.0, blocked_ratio * 100 * 2.5)
    workload_score = min(100.0, overload_ratio * 100 * 2.0)

    score = round(
        overdue_score * WEIGHTS["overdue"]
        + blocked_score * WEIGHTS["blocked"]
        + workload_score * WEIGHTS["workload"],
        1,
    )
    level = _level(score)

    reasons = [
        (
            f"{len(overdue)} of {open_count} open tasks ({overdue_ratio * 100:.0f}%) are past due."
            if overdue else "No open tasks are past due."
        ),
        (
            f"{len(blocked)} of {open_count} open tasks ({blocked_ratio * 100:.0f}%) are blocked by "
            f"unfinished dependencies."
            if blocked else "No open tasks are blocked by dependencies."
        ),
        (
            f"{len(overloaded)} of {len(members_with_work)} members with active work are over "
            f"capacity ({', '.join(f'{row['name']} {row['utilization']:.0f}%' for row in overloaded)})."
            if overloaded else "No team member is over their weekly capacity."
        ),
    ]

    factors = [
        {
            "key": "overdue",
            "label": "Overdue tasks",
            "weight": WEIGHTS["overdue"] * 100,
            "ratio": round(overdue_ratio * 100, 1),
            "points": round(overdue_score * WEIGHTS["overdue"], 1),
            "detail": f"{len(overdue)} overdue / {open_count} open tasks",
        },
        {
            "key": "blocked",
            "label": "Blocked tasks",
            "weight": WEIGHTS["blocked"] * 100,
            "ratio": round(blocked_ratio * 100, 1),
            "points": round(blocked_score * WEIGHTS["blocked"], 1),
            "detail": f"{len(blocked)} blocked / {open_count} open tasks",
        },
        {
            "key": "workload",
            "label": "Workload overload",
            "weight": WEIGHTS["workload"] * 100,
            "ratio": round(overload_ratio * 100, 1),
            "points": round(workload_score * WEIGHTS["workload"], 1),
            "detail": f"{len(overloaded)} overloaded / {len(members_with_work)} active members",
        },
    ]

    contributing_tasks = []
    for node in overdue:
        contributing_tasks.append({
            "id": node["id"],
            "title": node["title"],
            "assignee_name": node["assignee_name"],
            "due_date": node["due_date"],
            "status": node["status"],
            "reasons": ["Overdue"],
            "is_blocked": node["is_blocked"],
        })
    overdue_ids = {node["id"] for node in overdue}
    for node in blocked:
        if node["id"] in overdue_ids:
            for item in contributing_tasks:
                if item["id"] == node["id"]:
                    item["reasons"].append("Blocked")
            continue
        contributing_tasks.append({
            "id": node["id"],
            "title": node["title"],
            "assignee_name": node["assignee_name"],
            "due_date": node["due_date"],
            "status": node["status"],
            "reasons": ["Blocked"],
            "is_blocked": True,
        })

    actions = []
    if overdue:
        actions.append(
            f"Rebaseline or reassign the {len(overdue)} overdue task(s), starting with the highest-priority item."
        )
    if blocked:
        actions.append(
            f"Resolve {len(blocked)} blocked task(s): review their unfinished dependencies and owners."
        )
    if overloaded:
        actions.append(
            f"Rebalance {len(overloaded)} overloaded member(s) using Karya Pulse workload suggestions."
        )
    if blocked and overdue:
        actions.append("Hold completion of dependent tasks until their blockers are closed.")
    if not actions:
        actions.append("Maintain the current plan and review risk again at the next weekly checkpoint.")

    return {
        "project_id": project_id,
        "score": score,
        "level": level,
        "label": {"low": "Low Risk", "medium": "Medium Risk", "high": "High Risk"}[level],
        "reasons": reasons,
        "factors": factors,
        "contributing_tasks": contributing_tasks,
        "recommended_actions": actions,
        "metrics": {
            "open_tasks": open_count,
            "total_tasks": len(nodes),
            "overdue_tasks": len(overdue),
            "blocked_tasks": len(blocked),
            "members_with_work": len(members_with_work),
            "overloaded_members": len(overloaded),
        },
        "weights": WEIGHTS,
    }


def _today():
    from datetime import date
    return date.today()
