"""Project management tools for the BRSE Multi-Agent lab.

This file is deployed as one AWS Lambda function. It exposes four logical
operations through the ``action`` field so the lab stays small while the
Project Data Agent still sees four separate tools:

- get_project_tasks
- get_task_details
- get_team_progress
- get_overdue_tasks

Task data is intentionally hard-coded (no Jira / database in this MVP).
Deadlines are generated relative to ``demo_date`` so the demo result is
reproducible on any day.
"""

from __future__ import annotations

import json
import os
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

# task_id, title, assignee, status, progress, deadline_offset_days,
# priority, blocker, dependencies, last_updated_offset_days
_SEED: list[tuple[Any, ...]] = [
    ("TASK-001", "Requirement confirmation", "Minh", "DONE", 100, -20, "HIGH", None, [], -18),
    ("TASK-002", "Basic design", "Linh", "DONE", 100, -18, "HIGH", None, ["TASK-001"], -17),
    ("TASK-003", "Database schema design", "Tuan", "DONE", 100, -16, "HIGH", None, ["TASK-002"], -15),
    ("TASK-004", "UI wireframe", "Hoa", "DONE", 100, -15, "MEDIUM", None, ["TASK-002"], -14),
    ("TASK-005", "Login screen implementation", "Minh", "DONE", 100, -12, "HIGH", None, ["TASK-004"], -11),
    ("TASK-006", "User management API", "Tuan", "DONE", 100, -11, "HIGH", None, ["TASK-003"], -10),
    ("TASK-007", "Product list screen", "Hoa", "DONE", 100, -10, "MEDIUM", None, ["TASK-004"], -9),
    ("TASK-008", "Product search API", "Linh", "DONE", 100, -9, "MEDIUM", None, ["TASK-003"], -8),
    ("TASK-009", "Order creation API", "Minh", "IN_PROGRESS", 80, -2, "HIGH", "Waiting for payment specification confirmation", ["TASK-006"], -1),
    ("TASK-010", "Cart screen implementation", "Hoa", "DONE", 100, -7, "MEDIUM", None, ["TASK-007"], -6),
    ("TASK-011", "Unit tests for user module", "Tuan", "DONE", 100, -6, "MEDIUM", None, ["TASK-006"], -5),
    ("TASK-012", "API implementation", "Linh", "IN_PROGRESS", 60, 1, "HIGH", None, ["TASK-008"], 0),
    ("TASK-013", "Admin dashboard", "Hoa", "DONE", 100, -5, "LOW", None, ["TASK-007"], -4),
    ("TASK-014", "CSV export function", "Tuan", "DONE", 100, -4, "LOW", None, ["TASK-008"], -3),
    ("TASK-015", "Email notification batch", "Minh", "IN_PROGRESS", 70, -1, "MEDIUM", "SMTP test account is not ready", ["TASK-006"], -2),
    ("TASK-016", "Error handling standardization", "Linh", "DONE", 100, -3, "MEDIUM", None, [], -2),
    ("TASK-017", "API documentation", "Hoa", "DONE", 100, -2, "LOW", None, ["TASK-008"], -1),
    ("TASK-018", "Integration testing", "Tuan", "IN_PROGRESS", 30, 2, "HIGH", "Integration test environment is unstable", ["TASK-012"], 0),
    ("TASK-019", "Performance test preparation", "Minh", "IN_PROGRESS", 45, 5, "MEDIUM", None, ["TASK-012"], -4),
    ("TASK-020", "Security checklist review", "Linh", "DONE", 100, -1, "HIGH", None, [], 0),
    ("TASK-021", "Release notes draft", "Hoa", "DONE", 100, 0, "LOW", None, [], 0),
    ("TASK-022", "Operation manual draft", "Hoa", "IN_PROGRESS", 55, 6, "LOW", None, [], -1),
    ("TASK-023", "Data migration rehearsal", "Tuan", "DONE", 100, -1, "HIGH", None, ["TASK-003"], 0),
    ("TASK-024", "Customer review meeting preparation", "Minh", "DONE", 100, 0, "MEDIUM", None, [], 0),
    ("TASK-025", "Final acceptance test plan", "Linh", "IN_PROGRESS", 40, 7, "HIGH", None, ["TASK-018"], -1),
]


def _parse_date(value: str | None) -> date:
    if not value:
        return date.today()
    return date.fromisoformat(value)


def _risk(task: dict[str, Any], today: date) -> tuple[str, list[str]]:
    """Deterministic risk rules. The LLM must not recalculate these."""
    if task["status"] == "DONE":
        return "NONE", []

    deadline = date.fromisoformat(task["deadline"])
    days_left = (deadline - today).days
    reasons: list[str] = []

    if days_left < 0:
        reasons.append(f"Overdue by {abs(days_left)} day(s)")
        if task.get("blocker"):
            reasons.append(f"Blocker: {task['blocker']}")
        return "CRITICAL", reasons

    if days_left <= 2 and task["progress_percent"] < 70:
        reasons.append(
            f"Deadline in {days_left} day(s) but progress is {task['progress_percent']}%"
        )
    if task.get("blocker"):
        reasons.append(f"Blocker: {task['blocker']}")
    if reasons:
        return "HIGH", reasons

    last_updated = date.fromisoformat(task["last_updated_at"])
    stale_days = (today - last_updated).days
    if days_left <= 5 and task["progress_percent"] < 50:
        reasons.append(
            f"Deadline in {days_left} day(s) but progress is {task['progress_percent']}%"
        )
    if stale_days > 3:
        reasons.append(f"No progress update for {stale_days} day(s)")
    if reasons:
        return "MEDIUM", reasons

    return "LOW", []


def _tasks(today: date) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    for row in _SEED:
        (task_id, title, assignee, status, progress, deadline_offset,
         priority, blocker, dependencies, updated_offset) = row
        task = {
            "task_id": task_id,
            "title": title,
            "assignee": assignee,
            "status": status,
            "progress_percent": progress,
            "deadline": (today + timedelta(days=deadline_offset)).isoformat(),
            "priority": priority,
            "blocker": blocker,
            "dependency_task_ids": dependencies,
            "last_updated_at": (today + timedelta(days=updated_offset)).isoformat(),
        }
        task["days_left"] = deadline_offset
        task["is_overdue"] = status != "DONE" and deadline_offset < 0
        risk, reasons = _risk(task, today)
        task["risk_level"] = risk
        task["risk_reasons"] = reasons
        tasks.append(task)
    return tasks


def _summary(tasks: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "total_tasks": len(tasks),
        "completed": sum(1 for t in tasks if t["status"] == "DONE"),
        "in_progress": sum(1 for t in tasks if t["status"] == "IN_PROGRESS"),
        "overdue": sum(1 for t in tasks if t["is_overdue"]),
        "critical_risk": sum(1 for t in tasks if t["risk_level"] == "CRITICAL"),
        "high_risk": sum(1 for t in tasks if t["risk_level"] == "HIGH"),
        "medium_risk": sum(1 for t in tasks if t["risk_level"] == "MEDIUM"),
        "blocked": sum(1 for t in tasks if t.get("blocker") and t["status"] != "DONE"),
    }


def get_project_tasks(tasks: list[dict[str, Any]], params: dict[str, Any]) -> dict[str, Any]:
    status = params.get("status")
    assignee = params.get("assignee")
    filtered = tasks
    if status:
        filtered = [t for t in filtered if t["status"] == status]
    if assignee:
        filtered = [t for t in filtered if t["assignee"].lower() == str(assignee).lower()]
    # Summary always describes the whole project, not only the filter result.
    return {"summary": _summary(tasks), "tasks": filtered}


def get_task_details(tasks: list[dict[str, Any]], params: dict[str, Any]) -> dict[str, Any]:
    task_id = str(params.get("task_id", "")).upper()
    for task in tasks:
        if task["task_id"] == task_id:
            return {"task": task}
    return {"error": {"code": "TASK_NOT_FOUND", "message": f"Task {task_id} was not found"}}


def get_team_progress(tasks: list[dict[str, Any]], _params: dict[str, Any]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for task in tasks:
        grouped[task["assignee"]].append(task)

    members = []
    for name in sorted(grouped):
        own = grouped[name]
        active = [t for t in own if t["status"] != "DONE"]
        members.append({
            "assignee": name,
            "total_tasks": len(own),
            "completed": sum(1 for t in own if t["status"] == "DONE"),
            "in_progress": len(active),
            "overdue": sum(1 for t in own if t["is_overdue"]),
            "high_or_critical_risk": sum(
                1 for t in own if t["risk_level"] in {"HIGH", "CRITICAL"}
            ),
            "average_active_progress_percent": (
                round(sum(t["progress_percent"] for t in active) / len(active), 1)
                if active else 100.0
            ),
            "active_task_ids": [t["task_id"] for t in active],
        })
    return {"summary": _summary(tasks), "members": members}


def get_overdue_tasks(tasks: list[dict[str, Any]], _params: dict[str, Any]) -> dict[str, Any]:
    overdue = [t for t in tasks if t["is_overdue"]]
    overdue.sort(key=lambda t: t["days_left"])  # most overdue first
    return {"summary": _summary(tasks), "overdue_tasks": overdue}


def get_at_risk_tasks(tasks: list[dict[str, Any]], _params: dict[str, Any]) -> dict[str, Any]:
    """Only tasks needing attention, compact fields for the weekly report."""
    fields = ("task_id", "title", "assignee", "deadline", "days_left",
              "progress_percent", "risk_level", "blocker", "dependencies")
    risky = [t for t in tasks if t["risk_level"] in {"CRITICAL", "HIGH", "MEDIUM"}]
    risky.sort(key=lambda t: t["days_left"])
    return {"summary": _summary(tasks),
            "at_risk_tasks": [{k: t.get(k) for k in fields} for t in risky]}


def search_project_knowledge(query: str) -> dict[str, Any]:
    """Retrieve project documents from the Bedrock Knowledge Base.

    Used by the AgentCore Harness (Quick create) agent through AgentCore
    Gateway; the Strands app calls Retrieve directly instead.
    """
    import boto3

    kb_id = os.environ.get("KNOWLEDGE_BASE_ID", "")
    if not kb_id:
        return {"ok": False, "error": {"code": "KB_NOT_CONFIGURED",
                "message": "KNOWLEDGE_BASE_ID is not set on the Lambda"}}
    client = boto3.client("bedrock-agent-runtime")
    response = client.retrieve(
        knowledgeBaseId=kb_id,
        retrievalQuery={"text": query},
        retrievalConfiguration={
            "vectorSearchConfiguration": {"numberOfResults": 5}
        },
    )
    results = []
    for item in response.get("retrievalResults", []):
        location = item.get("location", {}).get("s3Location", {})
        results.append({
            "content": item.get("content", {}).get("text", ""),
            "source": location.get("uri", "").rsplit("/", 1)[-1],
            "score": item.get("score"),
        })
    return {"ok": True, "query": query, "results": results}


_ACTIONS = {
    "get_project_tasks": get_project_tasks,
    "get_task_details": get_task_details,
    "get_team_progress": get_team_progress,
    "get_overdue_tasks": get_overdue_tasks,
    "get_at_risk_tasks": get_at_risk_tasks,
}


def lambda_handler(event: dict[str, Any] | None, _context: Any = None) -> dict[str, Any]:
    event = event or {}
    # AgentCore Gateway (Harness / Quick create agent) passes the tool name
    # via Lambda context, arguments as the event body.
    ctx = getattr(_context, "client_context", None)
    custom = (getattr(ctx, "custom", None) or {}) if ctx else {}
    gateway_tool = custom.get("bedrockAgentCoreToolName", "")
    if gateway_tool:
        tool_name = gateway_tool.split("___", 1)[-1]
        if tool_name == "search_project_knowledge":
            return search_project_knowledge(str(event.get("query", "")))
        result = lambda_handler(
            {"action": tool_name, "params": event}, None
        )
        return result
    # Amazon Bedrock Agents (Console) action groups send a different event
    # shape: {"actionGroup": ..., "function": ..., "parameters": [...]} and
    # expect a functionResponse envelope back. Support both shapes so the
    # same Lambda serves the Strands SDK app and the Console agents.
    bedrock_agent_event = "function" in event and "actionGroup" in event
    if bedrock_agent_event:
        action = event.get("function", "get_project_tasks")
        params = {
            item.get("name"): item.get("value")
            for item in event.get("parameters") or []
            if item.get("name")
        }
    else:
        action = event.get("action", "get_project_tasks")
        params = event.get("params") or {}
    try:
        today = _parse_date(event.get("demo_date"))
    except ValueError:
        return {
            "ok": False,
            "error": {"code": "INVALID_DEMO_DATE", "message": "demo_date must be YYYY-MM-DD"},
        }

    handler = _ACTIONS.get(action)
    if handler is None:
        return {
            "ok": False,
            "error": {
                "code": "INVALID_ACTION",
                "message": f"Unknown action: {action}",
                "supported_actions": sorted(_ACTIONS),
            },
        }

    data = handler(_tasks(today), params)
    if "error" in data:
        result = {"ok": False, "action": action, "demo_date": today.isoformat(), **data}
    else:
        result = {"ok": True, "action": action,
                  "demo_date": today.isoformat(), "data": data}
    if bedrock_agent_event:
        return {
            "messageVersion": "1.0",
            "response": {
                "actionGroup": event.get("actionGroup", ""),
                "function": event.get("function", ""),
                "functionResponse": {
                    "responseBody": {
                        "TEXT": {"body": json.dumps(result, ensure_ascii=False)}
                    }
                },
            },
        }
    return result
