"""Verify every real AWS service used by the lab, one by one."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.aws_clients import client, session  # noqa: E402
from src.config import settings  # noqa: E402


def main() -> int:
    errors = settings.validate()
    if errors:
        print("Config errors:", *errors, sep="\n- ")
        return 2

    identity = client("sts").get_caller_identity()
    print(f"OK STS account={identity['Account']} region={settings.region}")

    kb = client("bedrock-agent").get_knowledge_base(
        knowledgeBaseId=settings.knowledge_base_id
    )["knowledgeBase"]
    print(f"OK Knowledge Base status={kb.get('status')} name={kb.get('name')}")

    retrieved = client("bedrock-agent-runtime").retrieve(
        knowledgeBaseId=settings.knowledge_base_id,
        retrievalQuery={"text": "escalation rule deadline 48 hours progress below 70%"},
        retrievalConfiguration={"vectorSearchConfiguration": {"numberOfResults": 3}},
    )
    results = retrieved.get("retrievalResults", [])
    print(f"OK KB Retrieve results={len(results)}")
    for item in results:
        uri = ((item.get("location") or {}).get("s3Location") or {}).get("uri", "")
        print(f"   score={item.get('score')} source={uri}")

    payload = {"action": "get_project_tasks", "params": {}, "demo_date": settings.demo_date}
    response = client("lambda").invoke(
        FunctionName=settings.lambda_function_name,
        Payload=json.dumps(payload).encode("utf-8"),
    )
    body = json.loads(response["Payload"].read().decode("utf-8"))
    print(f"OK Lambda summary={body['data']['summary']}")

    for label, prompt_id, version in [
        ("supervisor", settings.supervisor_prompt_id, settings.supervisor_prompt_version),
        ("knowledge", settings.knowledge_prompt_id, settings.knowledge_prompt_version),
        ("project_data", settings.project_prompt_id, settings.project_prompt_version),
    ]:
        prompt = client("bedrock-agent").get_prompt(
            promptIdentifier=prompt_id, promptVersion=version
        )
        print(f"OK Prompt {label} name={prompt.get('name')} version={version}")

    guardrail = client("bedrock-runtime").apply_guardrail(
        guardrailIdentifier=settings.guardrail_id,
        guardrailVersion=settings.guardrail_version,
        source="INPUT",
        content=[{"text": {"text": "Kiểm tra tình hình dự án tuần này"}}],
    )
    print(f"OK Guardrails action={guardrail.get('action')}")

    models = session().client("bedrock").list_foundation_models(
        byProvider="Anthropic"
    ).get("modelSummaries", [])
    print(f"OK Bedrock Anthropic models visible={len(models)}")
    print(f"   supervisor_model={settings.supervisor_model_id}")
    print(f"   specialist_model={settings.specialist_model_id}")
    print("All service checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
