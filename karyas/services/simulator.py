"""Karya Pulse - What-if Project Simulator (read-only).

Scheduling model (documented in README and returned as assumptions):

* Task duration = ceil(estimated_hours / 8) calendar days, minimum 1.
* A task starts no earlier than max(project start, today, task start date)
  and the day after its latest dependency finishes.
* A task's finish is the later of its effort-based finish and its due date
  (the due date is treated as a committed target date).
* Projected completion is the latest finish among unfinished tasks.
* Reassignment never speeds work up. It only applies a capacity penalty
  when the new owner ends up over 100% utilization:
      duration * (1 + 0.25 * overload_ratio)
* Weekends and holidays are not modelled; all days are calendar days.

No INSERT/UPDATE/DELETE is executed anywhere in this module.
"""
from __future__ import annotations

import copy
import math
from datetime import date, timedelta

from .. import db
from ..utils import ValidationError
from .dependencies import downstream_ids, project_edges, topological_order
from .workload import calculate_workload, project_members

HOURS_PER_DAY = 8
OVERLOAD_PENALTY = 0.25
LATE_HIGH_DAYS = 7


def _load_tasks(project_id: int) -> list[dict]:
    rows = db.query_all(
        """SELECT t.id, t.title, t.status, t.priority, t.start_date, t.due_date,
                  t.estimated_hours, t.actual_hours, t.assigned_to, t.updated_at
           FROM tasks t WHERE t.project_id = %s ORDER BY t.id""",
        (project_id,),
    )
    for row in rows:
        row["estimated_hours"] = float(row["estimated_hours"] or 0)
    return rows


def _dep_map(project_id: int) -> dict[int, set[int]]:
    mapping: dict[int, set[int]] = {}
    for edge in project_edges(project_id):
        mapping.setdefault(edge["task_id"], set()).add(edge["depends_on_task_id"])
    return mapping


def _build_dependents(dep_map: dict[int, set[int]]) -> dict[int, set[int]]:
    dependents: dict[int, set[int]] = {}
    for task_id, prereqs in dep_map.items():
        for prereq in prereqs:
            dependents.setdefault(prereq, set()).add(task_id)
    return dependents


def _schedule(project: dict, tasks: list[dict], dep_map: dict[int, set[int]],
              members_by_id: dict[int, dict], capacity_override: float | None,
              reassigned_task_id: int | None = None) -> dict:
    """Return per-task scheduled dates and project completion for a task list."""
    order = topological_order(tasks, dep_map)
    if order is None:
        raise ValidationError("Dependency cycle detected; fix the graph before simulating.")

    today = date.today()
    started = project["start_date"]
    by_id = {task["id"]: task for task in tasks}

    # Utilization after the hypothetical change, used only for the
    # reassignment capacity penalty. Completed tasks are excluded.
    active_hours: dict[int, float] = {}
    for task in tasks:
        if task["status"] != "completed" and task.get("assigned_to"):
            active_hours[task["assigned_to"]] = (
                active_hours.get(task["assigned_to"], 0.0) + float(task["estimated_hours"] or 0)
            )

    schedule: dict[int, dict] = {}
    for task_id in order:
        task = by_id[task_id]
        due = task.get("due_date")
        if task["status"] == "completed":
            finish = due or (task["updated_at"].date() if task.get("updated_at") else today)
            schedule[task_id] = {
                "id": task_id,
                "start": task.get("start_date") or finish,
                "finish": finish,
                "duration_days": 0,
            }
            continue

        duration = max(1, math.ceil(float(task["estimated_hours"] or 0) / HOURS_PER_DAY))
        if task_id == reassigned_task_id and task.get("assigned_to"):
            member = members_by_id.get(task["assigned_to"])
            if member:
                capacity = (
                    float(capacity_override)
                    if capacity_override not in (None, "")
                    else float(member["weekly_capacity"] or 0)
                )
                utilization = (
                    active_hours.get(task["assigned_to"], 0.0) / capacity * 100
                    if capacity > 0 else 100
                )
                if utilization > 100:
                    duration = max(1, math.ceil(duration * (1 + OVERLOAD_PENALTY * (utilization / 100 - 1))))

        earliest = max(started, today, task.get("start_date") or started)
        for prereq in dep_map.get(task_id, ()):
            prereq_finish = schedule.get(prereq, {}).get("finish")
            if prereq_finish:
                earliest = max(earliest, prereq_finish + timedelta(days=1))
        effort_finish = earliest + timedelta(days=duration - 1)
        finish = max(effort_finish, due) if due else effort_finish
        schedule[task_id] = {
            "id": task_id,
            "start": earliest,
            "effort_finish": effort_finish,
            "finish": finish,
            "duration_days": duration,
        }

    open_finishes = [
        schedule[task["id"]]["finish"]
        for task in tasks
        if task["status"] != "completed" and task["id"] in schedule
    ]
    completion = max(open_finishes) if open_finishes else (
        project["deadline"] if project["status"] != "completed" else None
    )
    return {"tasks": schedule, "completion": completion}


def _workload_snapshot(project_id: int, tasks: list[dict], capacity_override: float | None) -> dict:
    members = project_members(project_id)
    active = [
        {
            "id": task["id"],
            "title": task["title"],
            "status": task["status"],
            "priority": task["priority"],
            "assigned_to": task.get("assigned_to"),
            "estimated_hours": float(task["estimated_hours"] or 0),
            "due_date": task.get("due_date"),
        }
        for task in tasks if task["status"] != "completed"
    ]
    result = calculate_workload(
        members, active, capacity_override=capacity_override, generate_suggestions=False
    )
    return {row["id"]: row for row in result["members"]}


def simulate(project: dict, scenario_type: str, task_id: int, *,
             days: int | None = None, new_deadline: date | None = None,
             new_assignee_id: int | None = None, extra_hours: float | None = None,
             capacity_override: float | None = None) -> dict:
    tasks = _load_tasks(project["id"])
    by_id = {task["id"]: task for task in tasks}
    target = by_id.get(task_id)
    if not target:
        raise ValidationError("Select a task that belongs to this project.")
    if target["status"] == "completed":
        raise ValidationError("Completed tasks cannot be used in a simulation.")

    dep_map = _dep_map(project["id"])
    members = project_members(project["id"])
    members_by_id = {member["id"]: member for member in members}
    labels = {
        "delay_task": "Delay a task",
        "change_deadline": "Change a deadline",
        "reassign_task": "Reassign a task",
        "increase_duration": "Increase estimated duration",
    }
    if scenario_type not in labels:
        raise ValidationError("Choose a valid simulation scenario.")

    if scenario_type in {"delay_task", "change_deadline"} and not target["due_date"]:
        raise ValidationError("This task needs a due date before its deadline can be simulated.")

    simulated_tasks = copy.deepcopy(tasks)
    simulated_target = next(task for task in simulated_tasks if task["id"] == task_id)
    details = []

    if scenario_type == "delay_task":
        days = int(days or 0)
        if days < 1 or days > 365:
            raise ValidationError("Delay must be between 1 and 365 days.")
        simulated_target["due_date"] = target["due_date"] + timedelta(days=days)
        if target.get("start_date"):
            simulated_target["start_date"] = target["start_date"] + timedelta(days=days)
        details.append(f"'{target['title']}' slips by {days} day(s).")

    elif scenario_type == "change_deadline":
        if not new_deadline:
            raise ValidationError("Choose a new deadline.")
        if target.get("start_date") and new_deadline < target["start_date"]:
            raise ValidationError("The new deadline cannot be before the task start date.")
        simulated_target["due_date"] = new_deadline
        delta = (new_deadline - target["due_date"]).days
        details.append(
            f"'{target['title']}' deadline moves from {target['due_date']} to {new_deadline} "
            f"({delta:+d} days)."
        )

    elif scenario_type == "reassign_task":
        if not new_assignee_id:
            raise ValidationError("Choose a new assignee.")
        if new_assignee_id == target.get("assigned_to"):
            raise ValidationError("Choose a different team member for the reassignment.")
        if new_assignee_id not in members_by_id:
            raise ValidationError("The new assignee must be an active member of this project.")
        simulated_target["assigned_to"] = new_assignee_id
        details.append(
            f"'{target['title']}' moves from "
            f"{_member_name(target.get('assigned_to'), members_by_id)} to "
            f"{members_by_id[new_assignee_id]['name']}."
        )

    else:  # increase_duration
        extra_hours = float(extra_hours or 0)
        if extra_hours <= 0 or extra_hours > 500:
            raise ValidationError("Additional effort must be between 1 and 500 hours.")
        simulated_target["estimated_hours"] = float(target["estimated_hours"]) + extra_hours
        details.append(
            f"'{target['title']}' estimate grows from {target['estimated_hours']:g}h to "
            f"{simulated_target['estimated_hours']:g}h."
        )

    baseline = _schedule(project, tasks, dep_map, members_by_id, capacity_override)
    simulated = _schedule(
        project, simulated_tasks, dep_map, members_by_id, capacity_override,
        reassigned_task_id=task_id if scenario_type == "reassign_task" else None,
    )

    dependents_map = _build_dependents(dep_map)
    affected_ids = sorted(downstream_ids(task_id, dependents_map))
    affected = []
    for affected_id in affected_ids:
        base_finish = baseline["tasks"].get(affected_id, {}).get("finish")
        sim_finish = simulated["tasks"].get(affected_id, {}).get("finish")
        affected.append({
            "id": affected_id,
            "title": by_id[affected_id]["title"],
            "status": by_id[affected_id]["status"],
            "assigned_to": by_id[affected_id].get("assigned_to"),
            "original_finish": base_finish,
            "simulated_finish": sim_finish,
            "slippage_days": (sim_finish - base_finish).days if base_finish and sim_finish else 0,
        })

    baseline_completion = baseline["completion"]
    simulated_completion = simulated["completion"]
    impact_days = (
        (simulated_completion - baseline_completion).days
        if baseline_completion and simulated_completion else 0
    )
    deadline_late_days = (
        max(0, (simulated_completion - project["deadline"]).days)
        if simulated_completion else 0
    )
    if impact_days >= LATE_HIGH_DAYS or deadline_late_days >= LATE_HIGH_DAYS:
        risk_level = "high"
    elif impact_days > 0 or deadline_late_days > 0:
        risk_level = "medium"
    else:
        risk_level = "low"

    before_workload = _workload_snapshot(project["id"], tasks, capacity_override)
    after_workload = _workload_snapshot(project["id"], simulated_tasks, capacity_override)
    workload_changes = []
    for member_id, before in before_workload.items():
        after = after_workload.get(member_id)
        if not after:
            continue
        if (before["active_hours"] != after["active_hours"]
                or before["utilization"] != after["utilization"]):
            workload_changes.append({
                "member": before["name"],
                "before_hours": before["active_hours"],
                "after_hours": after["active_hours"],
                "before_utilization": before["utilization"],
                "after_utilization": after["utilization"],
                "capacity": before["capacity"],
            })

    task_before_finish = baseline["tasks"].get(task_id, {}).get("finish")
    task_after_finish = simulated["tasks"].get(task_id, {}).get("finish")
    buffer_before = (project["deadline"] - baseline_completion).days if baseline_completion else None
    buffer_after = (project["deadline"] - simulated_completion).days if simulated_completion else None
    affected_changed = [item for item in affected if item["slippage_days"] != 0]

    if impact_days == 0 and not affected_changed:
        impact_text = "No deadline or dependency impact under this scenario."
    else:
        impact_text = (
            f"The projected project completion moves by {impact_days:+d} day(s)"
            + (f", affecting {len(affected_changed)} dependent task(s)." if affected_changed else ".")
        )

    explanation = " ".join(details + [impact_text])
    if buffer_after is not None:
        if buffer_after >= 0:
            explanation += f" The project remains {buffer_after} day(s) inside its deadline."
        else:
            explanation += f" The project runs {abs(buffer_after)} day(s) past its deadline."
    if workload_changes:
        biggest = max(
            workload_changes,
            key=lambda row: abs(row["after_utilization"] - row["before_utilization"]),
        )
        explanation += (
            f" {biggest['member']} changes from {biggest['before_utilization']:g}% to "
            f"{biggest['after_utilization']:g}% utilization."
        )

    return {
        "scenario": {
            "type": scenario_type,
            "label": labels[scenario_type],
            "task_id": task_id,
            "task_title": target["title"],
            "capacity_override": capacity_override,
        },
        "task": {
            "id": target["id"],
            "title": target["title"],
            "assignee": _member_name(target.get("assigned_to"), members_by_id),
            "original_due_date": target["due_date"],
            "simulated_due_date": simulated_target["due_date"],
            "original_estimate": float(target["estimated_hours"]),
            "simulated_estimate": float(simulated_target["estimated_hours"]),
            "original_projected_finish": task_before_finish,
            "simulated_projected_finish": task_after_finish,
        },
        "original_projected_completion": baseline_completion,
        "simulated_projected_completion": simulated_completion,
        "completion_impact_days": impact_days,
        "deadline_buffer_before": buffer_before,
        "deadline_buffer_after": buffer_after,
        "affected_tasks": affected,
        "workload_changes": workload_changes,
        "risk_level": risk_level,
        "explanation": explanation,
        "read_only": True,
        "assumptions": [
            "Durations use 8 working hours per calendar day (ceil, minimum 1 day).",
            "Weekends and public holidays are not excluded.",
            "Tasks cannot start before the project start, today, their own start date, or their dependencies' finish.",
            "A due date acts as the committed finish target; effort can push the finish later.",
            "Reassignment does not speed work up and adds 25% duration per full 100% of new-owner overload.",
            "Projected completion is the latest finish among unfinished tasks.",
            "This simulation never writes to the database.",
        ],
        "baseline_snapshot": [
            {
                "id": task["id"],
                "title": task["title"],
                "status": task["status"],
                "finish": baseline["tasks"].get(task["id"], {}).get("finish"),
            }
            for task in tasks
        ],
    }


def _member_name(member_id, members_by_id):
    if not member_id:
        return "Unassigned"
    row = members_by_id.get(member_id)
    return row["name"] if row else "Unknown member"
