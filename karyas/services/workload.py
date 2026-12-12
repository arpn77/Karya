"""Karya Pulse - Workload Intelligence.

Active workload = sum of estimated_hours for unfinished tasks. Completed
tasks are excluded. Utilization is active_hours / weekly_capacity.
Classification: >100% overloaded, 60-100% balanced, <60% underutilized.
Reassignment suggestions only consider current project members whose real
remaining capacity can absorb the task.
"""
from __future__ import annotations

from .. import db


def _classify(utilization: float, capacity: float, active_hours: float) -> str:
    if capacity <= 0:
        return "overloaded" if active_hours > 0 else "underutilized"
    if utilization > 100:
        return "overloaded"
    if utilization >= 60:
        return "balanced"
    return "underutilized"


def project_members(project_id: int) -> list[dict]:
    return db.query_all(
        """SELECT u.id, u.name, u.email, u.job_title, u.avatar_color,
                  u.weekly_capacity, pm.role AS project_role
           FROM project_members pm JOIN users u ON u.id = pm.user_id
           WHERE pm.project_id = %s AND u.is_active = 1
           ORDER BY u.name""",
        (project_id,),
    )


def active_tasks(project_id: int) -> list[dict]:
    return db.query_all(
        """SELECT t.id, t.title, t.status, t.priority, t.assigned_to,
                  t.estimated_hours, t.due_date
           FROM tasks t
           WHERE t.project_id = %s AND t.status <> 'completed'
           ORDER BY t.estimated_hours DESC, t.id""",
        (project_id,),
    )


def calculate_workload(members: list[dict], tasks: list[dict],
                       capacity_override: float | None = None,
                       generate_suggestions: bool = True) -> dict:
    grouped: dict[int, list[dict]] = {member["id"]: [] for member in members}
    unassigned = []
    for task in tasks:
        if task.get("assigned_to") in grouped:
            grouped[task["assigned_to"]].append(task)
        elif not task.get("assigned_to"):
            unassigned.append(task)

    analysis = []
    for member in members:
        capacity = (
            float(capacity_override)
            if capacity_override not in (None, "")
            else float(member["weekly_capacity"] or 0)
        )
        member_tasks = grouped.get(member["id"], [])
        active_hours = round(sum(float(t["estimated_hours"] or 0) for t in member_tasks), 1)
        utilization = round(active_hours / capacity * 100, 1) if capacity > 0 else (
            0.0 if active_hours == 0 else 100.0
        )
        analysis.append({
            "id": member["id"],
            "name": member["name"],
            "email": member.get("email"),
            "job_title": member.get("job_title"),
            "avatar_color": member.get("avatar_color"),
            "project_role": member.get("project_role"),
            "capacity": round(capacity, 1),
            "active_hours": active_hours,
            "task_count": len(member_tasks),
            "utilization": utilization,
            "remaining_hours": round(capacity - active_hours, 1),
            "status": _classify(utilization, capacity, active_hours),
            "tasks": [
                {
                    "id": task["id"],
                    "title": task["title"],
                    "estimated_hours": float(task["estimated_hours"] or 0),
                    "priority": task["priority"],
                    "status": task["status"],
                    "due_date": task["due_date"],
                }
                for task in sorted(
                    member_tasks,
                    key=lambda item: (-float(item["estimated_hours"] or 0), item["id"]),
                )
            ],
        })

    analysis.sort(key=lambda row: row["utilization"], reverse=True)
    suggestions = (
        _build_suggestions(analysis)
        if generate_suggestions
        else []
    )
    return {
        "members": analysis,
        "suggestions": suggestions,
        "unassigned_tasks": [
            {
                "id": task["id"],
                "title": task["title"],
                "estimated_hours": float(task["estimated_hours"] or 0),
                "due_date": task["due_date"],
            }
            for task in unassigned
        ],
        "summary": {
            "member_count": len(analysis),
            "overloaded": sum(1 for row in analysis if row["status"] == "overloaded"),
            "balanced": sum(1 for row in analysis if row["status"] == "balanced"),
            "underutilized": sum(1 for row in analysis if row["status"] == "underutilized"),
            "total_capacity": round(sum(row["capacity"] for row in analysis), 1),
            "total_active_hours": round(sum(row["active_hours"] for row in analysis), 1),
            "capacity_override": capacity_override,
        },
    }


def _build_suggestions(analysis: list[dict]) -> list[dict]:
    """Suggest capacity-backed moves for overloaded members.

    A candidate must be a current project member, must not already be
    overloaded, and must have enough remaining hours for the exact task.
    Among valid candidates we pick the lowest resulting utilization so the
    recommendation genuinely balances the team.
    """
    overloaded = [row for row in analysis if row["status"] == "overloaded"]
    suggestions = []
    for source in overloaded:
        for task in sorted(source["tasks"], key=lambda item: -item["estimated_hours"]):
            candidates = []
            for candidate in analysis:
                if candidate["id"] == source["id"]:
                    continue
                # Project managers coordinate delivery rather than absorbing
                # execution work, so they are not offered as reassignment targets.
                if candidate.get("project_role") == "manager":
                    continue
                if candidate["capacity"] <= 0:
                    continue
                if candidate["status"] == "overloaded":
                    continue
                if candidate["remaining_hours"] < task["estimated_hours"]:
                    continue
                new_hours = candidate["active_hours"] + task["estimated_hours"]
                projected = round(new_hours / candidate["capacity"] * 100, 1)
                if projected > 100:
                    continue
                candidates.append({
                    "member": candidate,
                    "projected_hours": round(new_hours, 1),
                    "projected_utilization": projected,
                    "projected_remaining": round(candidate["remaining_hours"] - task["estimated_hours"], 1),
                })
            if not candidates:
                continue
            best = min(candidates, key=lambda c: (c["projected_utilization"], c["projected_remaining"]))
            after_source = round(source["active_hours"] - task["estimated_hours"], 1)
            after_source_util = round(after_source / source["capacity"] * 100, 1) if source["capacity"] else 0
            best_member = best["member"]
            suggestions.append({
                "task_id": task["id"],
                "task_title": task["title"],
                "task_hours": task["estimated_hours"],
                "from_member": {
                    "id": source["id"], "name": source["name"],
                    "utilization": source["utilization"], "active_hours": source["active_hours"],
                    "capacity": source["capacity"],
                },
                "to_member": {
                    "id": best_member["id"], "name": best_member["name"],
                    "utilization": best_member["utilization"],
                    "active_hours": best_member["active_hours"],
                    "capacity": best_member["capacity"],
                },
                "after": {
                    "from_utilization": after_source_util,
                    "from_hours": after_source,
                    "to_utilization": best["projected_utilization"],
                    "to_hours": best["projected_hours"],
                    "to_remaining": best["projected_remaining"],
                },
                "reason": (
                    f"Moving '{task['title']}' ({task['estimated_hours']:g}h) from "
                    f"{source['name']} to {best_member['name']} reduces {source['name'].split()[0]} "
                    f"from {source['utilization']:g}% to {after_source_util:g}% while "
                    f"{best_member['name'].split()[0]} rises from {best_member['utilization']:g}% "
                    f"to {best['projected_utilization']:g}% with "
                    f"{best['projected_remaining']:g}h still available. "
                    f"{best_member['name'].split()[0]} is an active project member with enough capacity."
                ),
            })
            break
    return suggestions


def project_workload(project_id: int, capacity_override: float | None = None) -> dict:
    return calculate_workload(
        project_members(project_id),
        active_tasks(project_id),
        capacity_override=capacity_override,
    )
