"""Deploy the Strands 3-agent app to Amazon Bedrock AgentCore Runtime.

Run inside the project Docker container after provision_aws.py has written
.env:

    docker compose run --rm app python scripts/deploy_agentcore.py

This uses direct code deploy (no Docker build on the host), creates the
execution role, grants it exactly the permissions the flow needs
(Bedrock models, Knowledge Base retrieve, Prompt Management, Guardrails,
Lambda tool), and passes the .env configuration as runtime environment
variables. Afterwards the agent appears on the AWS Console Agents page,
where it can be tested in the browser.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import boto3
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
AGENT_NAME = "brse_assistant"


def main() -> int:
    env = {k: v for k, v in dotenv_values(ROOT / ".env").items() if v}
    if not env.get("KNOWLEDGE_BASE_ID"):
        print("Chưa có .env hợp lệ. Hãy chạy scripts/provision_aws.py trước.",
              file=sys.stderr)
        return 2
    region = env.get("AWS_REGION", "us-east-1")
    # The runtime uses its execution role; a local profile name is useless.
    env.pop("AWS_PROFILE", None)

    from bedrock_agentcore_starter_toolkit import Runtime

    runtime = Runtime()
    configured = runtime.configure(
        entrypoint=str(ROOT / "agentcore_app.py"),
        agent_name=AGENT_NAME,
        auto_create_execution_role=True,
        auto_create_ecr=False,
        deployment_type="direct_code_deploy",
        runtime_type="PYTHON_3_12",
        region=region,
        memory_mode="NO_MEMORY",
    )
    print(f"[agentcore] Account={configured.account_id} Region={region}")
    print(f"[agentcore] Execution role: {configured.execution_role}")

    # Grant the execution role the permissions this flow needs.
    account_id = configured.account_id
    role_name = configured.execution_role.rsplit("/", 1)[-1]
    policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "BedrockModelsPromptsGuardrails",
                "Effect": "Allow",
                "Action": [
                    "bedrock:InvokeModel",
                    "bedrock:InvokeModelWithResponseStream",
                    "bedrock:Converse",
                    "bedrock:ConverseStream",
                    "bedrock:GetPrompt",
                    "bedrock:ApplyGuardrail",
                ],
                "Resource": [
                    f"arn:aws:bedrock:{region}::foundation-model/*",
                    f"arn:aws:bedrock:*::foundation-model/*",
                    f"arn:aws:bedrock:{region}:{account_id}:inference-profile/*",
                    f"arn:aws:bedrock:*:{account_id}:inference-profile/*",
                    f"arn:aws:bedrock:{region}:{account_id}:prompt/*",
                    f"arn:aws:bedrock:{region}:{account_id}:guardrail/*",
                ],
            },
            {
                "Sid": "KnowledgeBaseRetrieve",
                "Effect": "Allow",
                "Action": ["bedrock:Retrieve"],
                "Resource": [
                    f"arn:aws:bedrock:{region}:{account_id}:"
                    f"knowledge-base/{env['KNOWLEDGE_BASE_ID']}"
                ],
            },
            {
                "Sid": "LambdaProjectTools",
                "Effect": "Allow",
                "Action": ["lambda:InvokeFunction"],
                "Resource": [
                    f"arn:aws:lambda:{region}:{account_id}:function:"
                    f"{env.get('LAMBDA_FUNCTION_NAME', 'brse-lab-project-tools')}"
                ],
            },
        ],
    }
    boto3.client("iam", region_name=region).put_role_policy(
        RoleName=role_name,
        PolicyName="brse-assistant-access",
        PolicyDocument=json.dumps(policy),
    )
    print("[agentcore] Đã gắn quyền Bedrock/KB/Prompt/Guardrail/Lambda cho role.")

    launched = runtime.launch(env_vars=env, auto_update_on_conflict=True)
    print(f"[agentcore] Launch mode: {launched.mode}")
    agent_arn = getattr(launched, "agent_arn", None)
    if agent_arn:
        print(f"[agentcore] Agent ARN: {agent_arn}")
    print("[agentcore] Mở AWS Console > Amazon Bedrock > Agents, chọn "
          f"{AGENT_NAME} để chat test trên Console.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
