"""Central definitions shared by APIs, services and CSV reports."""
from __future__ import annotations

PRIORITIES = ("low", "medium", "high", "urgent")
PRIORITY_LABELS = {
    "low": "Low",
    "medium": "Medium",
    "high": "High",
    "urgent": "Urgent",
}

TASK_STATUSES = ("todo", "in_progress", "in_review", "completed")
TASK_STATUS_LABELS = {
    "todo": "To Do",
    "in_progress": "In Progress",
    "in_review": "In Review",
    "completed": "Completed",
}

PROJECT_STATUSES = ("planning", "active", "on_hold", "completed")
PROJECT_STATUS_LABELS = {
    "planning": "Planning",
    "active": "Active",
    "on_hold": "On Hold",
    "completed": "Completed",
}

RISK_LEVELS = ("low", "medium", "high")
