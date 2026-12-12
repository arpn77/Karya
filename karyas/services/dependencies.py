"""Task dependency graph analysis.

The graph direction used internally is  task -> prerequisite  (the same
direction stored in task_dependencies).  Downstream impact walks the reverse
map (prerequisite -> dependents).  Cycle checks use iterative DFS.
"""
from __future__ import annotations

from collections import defaultdict, deque

from .. import db


def project_tasks(project_id: int) -> list[dict]:
    rows = db.query_all(
        """SELECT t.id, t.title, t.status, t.priority, t.due_date, t.assigned_to,
                  t.estimated_hours, u.name AS assignee_name,
                  u.avatar_color AS assignee_color
           FROM tasks t LEFT JOIN users u ON u.id = t.assigned_to
           WHERE t.project_id = %s
           ORDER BY t.due_date IS NULL, t.due_date, t.id""",
        (project_id,),
    )
    for row in rows:
        row["estimated_hours"] = float(row["estimated_hours"] or 0)
    return rows


def project_edges(project_id: int) -> list[dict]:
    return db.query_all(
        """SELECT d.task_id, d.depends_on_task_id
           FROM task_dependencies d
           JOIN tasks t ON t.id = d.task_id
           JOIN tasks dep ON dep.id = d.depends_on_task_id
           WHERE t.project_id = %s AND dep.project_id = %s""",
        (project_id, project_id),
    )


def would_create_cycle(task_id: int, depends_on_task_id: int, conn=None) -> bool:
    """Return True if adding task -> depends_on would close a loop.

    Adding edge (task depends on prerequisite) is safe only when the
    prerequisite cannot already reach the task by following its own
    prerequisite chain.
    """
    if task_id == depends_on_task_id:
        return True
    edges = db.query_all(
        "SELECT task_id, depends_on_task_id FROM task_dependencies", conn=conn
    )
    adjacency = defaultdict(list)
    for edge in edges:
        adjacency[edge["task_id"]].append(edge["depends_on_task_id"])

    stack = [depends_on_task_id]
    visited = set()
    while stack:
        node = stack.pop()
        if node == task_id:
            return True
        if node in visited:
            continue
        visited.add(node)
        stack.extend(adjacency.get(node, []))
    return False


def _has_cycle(dep_map: dict[int, set[int]]) -> bool:
    """Iterative three-colour DFS over task -> prerequisite edges."""
    state: dict[int, int] = {}  # 1 = in progress, 2 = finished
    for start in dep_map:
        if state.get(start):
            continue
        state[start] = 1
        stack = [(start, iter(dep_map.get(start, ())))]
        while stack:
            node, children = stack[-1]
            advanced = False
            for child in children:
                if state.get(child) == 1:
                    return True
                if not state.get(child):
                    state[child] = 1
                    stack.append((child, iter(dep_map.get(child, ()))))
                    advanced = True
                    break
            if not advanced:
                state[node] = 2
                stack.pop()
    return False


def proposed_dependency_cycle(project_id: int, task_id: int,
                              proposed_ids: set[int]) -> bool:
    """Check a complete replacement dependency set before persisting it."""
    dep_map: dict[int, set[int]] = {}
    for edge in project_edges(project_id):
        dep_map.setdefault(edge["task_id"], set()).add(edge["depends_on_task_id"])
    dep_map[task_id] = set(proposed_ids)
    return _has_cycle(dep_map)


def downstream_ids(task_id: int, dependents_map: dict[int, set[int]]) -> set[int]:
    """All tasks transitively affected when `task_id` slips."""
    seen: set[int] = set()
    stack = list(dependents_map.get(task_id, ()))
    while stack:
        node = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        stack.extend(dependents_map.get(node, ()))
    return seen


def dependency_graph(project_id: int) -> dict:
    tasks = project_tasks(project_id)
    edges = project_edges(project_id)
    by_id = {task["id"]: task for task in tasks}

    dep_map: dict[int, set[int]] = {task["id"]: set() for task in tasks}
    dependents_map: dict[int, set[int]] = {task["id"]: set() for task in tasks}
    for edge in edges:
        task_id = edge["task_id"]
        prereq = edge["depends_on_task_id"]
        if task_id in dep_map and prereq in by_id:
            dep_map[task_id].add(prereq)
            dependents_map[prereq].add(task_id)

    # Longest-path levels make a readable layered graph. Kahn's algorithm
    # also doubles as a cycle detector.
    indegree = {task_id: len(deps) for task_id, deps in dep_map.items()}
    level = {task_id: 0 for task_id in dep_map}
    queue = deque(sorted([task_id for task_id, deg in indegree.items() if deg == 0]))
    processed = 0
    while queue:
        node = queue.popleft()
        processed += 1
        for dependent in dependents_map[node]:
            level[dependent] = max(level[dependent], level[node] + 1)
            indegree[dependent] -= 1
            if indegree[dependent] == 0:
                queue.append(dependent)
    cycle_detected = processed != len(dep_map)

    nodes = []
    blocked_tasks = []
    for task in tasks:
        task_id = task["id"]
        open_blockers = [
            by_id[dep] for dep in dep_map[task_id]
            if by_id[dep]["status"] != "completed"
        ]
        downstream = downstream_ids(task_id, dependents_map)
        node = {
            **task,
            "level": level.get(task_id, 0),
            "blocked_by": [
                {"id": blocker["id"], "title": blocker["title"], "status": blocker["status"]}
                for blocker in open_blockers
            ],
            "blocked_by_count": len(open_blockers),
            "downstream_count": len(downstream),
            "is_blocked": task["status"] != "completed" and bool(open_blockers),
        }
        nodes.append(node)
        if node["is_blocked"]:
            blocked_tasks.append(node)

    blocking_tasks = []
    for task in tasks:
        affected = {
            task_id for task_id in downstream_ids(task["id"], dependents_map)
            if by_id[task_id]["status"] != "completed"
        }
        if task["status"] != "completed" and affected:
            blocking_tasks.append({
                **task,
                "affected_count": len(affected),
                "affected_tasks": [
                    {"id": by_id[task_id]["id"], "title": by_id[task_id]["title"],
                     "status": by_id[task_id]["status"]}
                    for task_id in sorted(affected)
                ],
            })

    edges_out = [
        {"from": edge["depends_on_task_id"], "to": edge["task_id"]}
        for edge in edges
        if edge["task_id"] in by_id and edge["depends_on_task_id"] in by_id
    ]
    blocking_tasks.sort(key=lambda item: item["affected_count"], reverse=True)
    return {
        "project_id": project_id,
        "nodes": nodes,
        "edges": edges_out,
        "blocked_tasks": blocked_tasks,
        "blocking_tasks": blocking_tasks,
        "levels": (max(level.values()) + 1) if level else 0,
        "cycle_detected": cycle_detected,
        "stats": {
            "total_tasks": len(tasks),
            "blocked_count": len(blocked_tasks),
            "blocking_count": len(blocking_tasks),
            "dependency_count": len(edges_out),
        },
    }


def downstream_for_task(project_id: int, task_id: int) -> list[dict]:
    graph = dependency_graph(project_id)
    by_id = {node["id"]: node for node in graph["nodes"]}
    dependents_map: dict[int, set[int]] = defaultdict(set)
    for edge in graph["edges"]:
        dependents_map[edge["from"]].add(edge["to"])
    return [
        by_id[node_id] for node_id in sorted(downstream_ids(task_id, dependents_map))
        if node_id in by_id
    ]


def topological_order(tasks: list[dict], dep_map: dict[int, set[int]]) -> list[int] | None:
    """Return task ids in dependency order, or None when a cycle exists."""
    dependents: dict[int, list[int]] = defaultdict(list)
    indegree = {}
    for task in tasks:
        task_id = task["id"]
        indegree[task_id] = len(dep_map.get(task_id, ()))
        for prereq in dep_map.get(task_id, ()):
            dependents[prereq].append(task_id)
    queue = deque([tid for tid in indegree if indegree[tid] == 0])
    ordered = []
    while queue:
        node = queue.popleft()
        ordered.append(node)
        for dependent in dependents[node]:
            indegree[dependent] -= 1
            if indegree[dependent] == 0:
                queue.append(dependent)
    return ordered if len(ordered) == len(tasks) else None
