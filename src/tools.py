from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import unquote, urlparse

from strands import tool

from .aws_clients import client
from .cache import NamedTTLCache
from .config import settings

_kb_cache = NamedTTLCache("knowledge_base", settings.knowledge_cache_ttl)
_lambda_cache = NamedTTLCache("lambda", settings.lambda_cache_ttl)


def _source_name(uri: str) -> str:
    path = urlparse(uri).path
    return unquote(path.rsplit("/", 1)[-1]) if path else uri


def _retrieve(query: str, max_results: int) -> dict[str, Any]:
    response = client("bedrock-agent-runtime").retrieve(
        knowledgeBaseId=settings.knowledge_base_id,
        retrievalQuery={"text": query},
        retrievalConfiguration={
            "vectorSearchConfiguration": {"numberOfResults": max_results}
        },
    )
    results = []
    for item in response.get("retrievalResults", []):
        location = item.get("location") or {}
        s3_location = location.get("s3Location") or {}
        uri = s3_location.get("uri", "")
        results.append({
            "content": (item.get("content") or {}).get("text", ""),
            "source_file": _source_name(uri) if uri else "unknown",
            "source_uri": uri,
            "score": item.get("score"),
        })
    return {"query": query, "results": results}


@tool
def search_project_knowledge(query: str, max_results: int = 5) -> str:
    """Search project documents in the Bedrock Knowledge Base.

    Use for project overview, development rules, testing guidelines, offshore
    management SOP, escalation rules, and report format rules.

    Args:
        query: Specific search question, for example "escalation rule when a
            task is due within 48 hours and progress is below 70%".
        max_results: Number of document chunks to return, from 1 to 10.
    """
    bounded = max(1, min(max_results, 10))
    normalized = re.sub(r"\s+", " ", query.strip().lower())
    result = _kb_cache.get_or_set(
        (normalized, bounded), lambda: _retrieve(query, bounded)
    )
    return json.dumps(result, ensure_ascii=False)


def _invoke_lambda(action: str, params: dict[str, Any]) -> dict[str, Any]:
    payload = {"action": action, "params": params, "demo_date": settings.demo_date}
    response = client("lambda").invoke(
        FunctionName=settings.lambda_function_name,
        InvocationType="RequestResponse",
        Payload=json.dumps(payload).encode("utf-8"),
    )
    raw = response["Payload"].read().decode("utf-8")
    if response.get("FunctionError"):
        return {"ok": False, "error": {"code": "LAMBDA_FUNCTION_ERROR", "message": raw}}
    return json.loads(raw)


def _lambda_tool(action: str, params: dict[str, Any]) -> str:
    key = (action, json.dumps(params, sort_keys=True), settings.demo_date)
    result = _lambda_cache.get_or_set(key, lambda: _invoke_lambda(action, params))
    return json.dumps(result, ensure_ascii=False)


@tool
def get_project_tasks(status: str = "", assignee: str = "") -> str:
    """Get project summary and task list from the Lambda project tool.

    Use first for weekly reports, project health, delay risk, and blocker
    analysis. Summary counts and risk levels are calculated by Lambda code.

    Args:
        status: Optional filter, DONE or IN_PROGRESS. Empty means all tasks.
        assignee: Optional team member name filter. Empty means all members.
    """
    params: dict[str, Any] = {}
    if status:
        params["status"] = status
    if assignee:
        params["assignee"] = assignee
    return _lambda_tool("get_project_tasks", params)


@tool
def get_task_details(task_id: str) -> str:
    """Get full details and risk reasons for one task from Lambda.

    Args:
        task_id: Task ID such as TASK-012 or TASK-018.
    """
    return _lambda_tool("get_task_details", {"task_id": task_id})


@tool
def get_team_progress() -> str:
    """Get task progress, overdue count, and risk count by team member."""
    return _lambda_tool("get_team_progress", {})


@tool
def get_overdue_tasks() -> str:
    """Get only overdue tasks, most overdue first, from Lambda."""
    return _lambda_tool("get_overdue_tasks", {})


def tool_cache_stats() -> dict[str, dict[str, int]]:
    return {"knowledge_base": _kb_cache.stats(), "lambda": _lambda_cache.stats()}
