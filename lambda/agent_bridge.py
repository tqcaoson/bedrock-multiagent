"""Bridge Lambda: Supervisor tool calls -> specialist harness agents.

AgentCore Gateway invokes this Lambda for the Supervisor's two tools,
ask_knowledge_agent and ask_project_data_agent. Each call forwards the
task to the matching specialist harness via InvokeHarness and returns
its text answer, so the Supervisor can synthesize the final report.
"""

from __future__ import annotations

import os
import uuid

import boto3

_client = None

TOOL_TO_ENV = {
    "ask_knowledge_agent": "KNOWLEDGE_AGENT_ARN",
    "ask_project_data_agent": "PROJECT_DATA_AGENT_ARN",
}


def _agentcore():
    global _client
    if _client is None:
        _client = boto3.client("bedrock-agentcore")
    return _client


def invoke_specialist(harness_arn: str, task: str) -> str:
    response = _agentcore().invoke_harness(
        harnessArn=harness_arn,
        runtimeSessionId=f"brse-{uuid.uuid4().hex}",
        messages=[{"role": "user", "content": [{"text": task}]}],
    )
    parts: list[str] = []
    for event in response["stream"]:
        delta = event.get("contentBlockDelta", {}).get("delta", {})
        if delta.get("text"):
            parts.append(delta["text"])
        for key in ("internalServerException", "validationException",
                    "runtimeClientError"):
            if key in event:
                raise RuntimeError(event[key].get("message", key))
    return "".join(parts).strip()


def lambda_handler(event, context):
    tool_name = ""
    if context is not None and getattr(context, "client_context", None):
        custom = context.client_context.custom or {}
        tool_name = custom.get("bedrockAgentCoreToolName", "")
    tool = tool_name.split("___")[-1]
    env_key = TOOL_TO_ENV.get(tool)
    if not env_key:
        return {"error": f"Unknown tool: {tool or tool_name}"}
    task = (event or {}).get("task", "").strip()
    if not task:
        return {"error": "Thiếu tham số task"}
    harness_arn = os.environ.get(env_key, "")
    if not harness_arn:
        return {"error": f"Chưa cấu hình {env_key}"}
    answer = invoke_specialist(harness_arn, task)
    return {"agent": tool, "answer": answer}
