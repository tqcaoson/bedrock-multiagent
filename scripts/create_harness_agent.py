"""Create the Quick-create (AgentCore Harness) version of the assistant.

This is the current, Console-native path: one managed-harness agent whose
tools come from AgentCore Gateway. The Gateway fronts the existing Lambda
`brse-lab-project-tools`, which exposes 5 tools: search_project_knowledge
(Knowledge Base retrieve) plus the 4 project task tools.

Run inside the project Docker container after provision_aws.py:

    docker compose run --rm app python scripts/provision_aws.py --region us-east-1
    docker compose run --rm app python scripts/create_harness_agent.py

The script is idempotent: IAM roles, Gateway, Gateway target and Harness
are reused by name and updated in place. Afterwards the agent appears on
the AWS Console Agents page, where it can be chatted with and edited
(Quick create / Customize a harness) in the browser.
"""

from __future__ import annotations

import json
import secrets
import sys
import time
from pathlib import Path

import boto3
from botocore.exceptions import ClientError
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
HARNESS_NAME = "brse_assistant"
GATEWAY_NAME = "brse-tools-gateway"
TARGET_NAME = "brse-tools"
MODEL_ID = "global.amazon.nova-2-lite-v1:0"


def ensure_role(iam, name: str, policy: dict) -> str:
    trust = {
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow",
            "Principal": {"Service": "bedrock-agentcore.amazonaws.com"},
            "Action": "sts:AssumeRole",
        }],
    }
    try:
        arn = iam.get_role(RoleName=name)["Role"]["Arn"]
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "NoSuchEntity":
            raise
        arn = iam.create_role(
            RoleName=name,
            AssumeRolePolicyDocument=json.dumps(trust),
            Description="BRSE assistant AgentCore role",
        )["Role"]["Arn"]
        print(f"[harness] Created IAM role: {name}")
        time.sleep(10)
    iam.put_role_policy(
        RoleName=name,
        PolicyName="brse-assistant-access",
        PolicyDocument=json.dumps(policy),
    )
    return arn


def main() -> int:
    env = {k: v for k, v in dotenv_values(ROOT / ".env").items() if v}
    if not env.get("KNOWLEDGE_BASE_ID"):
        print("Chưa có .env hợp lệ. Hãy chạy scripts/provision_aws.py trước.",
              file=sys.stderr)
        return 2
    region = env.get("AWS_REGION", "us-east-1")
    session = boto3.Session(region_name=region)
    account_id = session.client("sts").get_caller_identity()["Account"]
    iam = session.client("iam")
    control = session.client("bedrock-agentcore-control")
    lambda_name = env.get("LAMBDA_FUNCTION_NAME", "brse-lab-project-tools")
    lambda_arn = f"arn:aws:lambda:{region}:{account_id}:function:{lambda_name}"
    print(f"[harness] Account={account_id} Region={region}")

    gateway_role_arn = ensure_role(iam, "brse-lab-gateway-role", {
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow",
            "Action": ["lambda:InvokeFunction"],
            "Resource": [lambda_arn],
        }],
    })

    gateway = None
    for item in control.list_gateways(maxResults=100).get("items", []):
        if item.get("name") == GATEWAY_NAME:
            gateway = item
    if gateway is None:
        gateway = control.create_gateway(
            name=GATEWAY_NAME,
            description="BRSE project tools for the harness agent",
            roleArn=gateway_role_arn,
            authorizerType="AWS_IAM",
            protocolType="MCP",
        )
        print(f"[harness] Created Gateway: {gateway['gatewayId']}")
    else:
        print(f"[harness] Gateway exists: {gateway['gatewayId']}")
    gateway_id = gateway["gatewayId"]
    # Gateway creation is async: targets can only be added once READY.
    for _ in range(60):
        current = control.get_gateway(gatewayIdentifier=gateway_id)
        status = current.get("status")
        print(f"[harness] Gateway status: {status}")
        if status == "READY":
            gateway = current
            break
        if status in {"FAILED", "DELETING"}:
            raise RuntimeError(f"Gateway failed with status {status}")
        time.sleep(5)
    gateway_arn = gateway.get("gatewayArn") or control.get_gateway(
        gatewayIdentifier=gateway_id
    )["gatewayArn"]

    tool_schema = json.loads(
        (ROOT / "harness" / "tool-schema.json").read_text(encoding="utf-8")
    )
    target_config = {
        "mcp": {
            "lambda": {
                "lambdaArn": lambda_arn,
                "toolSchema": {"inlinePayload": tool_schema},
            }
        }
    }
    target = None
    for item in control.list_gateway_targets(
        gatewayIdentifier=gateway_id, maxResults=100
    ).get("items", []):
        if item.get("name") == TARGET_NAME:
            target = item
    if target is None:
        created = control.create_gateway_target(
            gatewayIdentifier=gateway_id,
            name=TARGET_NAME,
            description="Knowledge search and project task tools",
            targetConfiguration=target_config,
            credentialProviderConfigurations=[
                {"credentialProviderType": "GATEWAY_IAM_ROLE"}
            ],
        )
        target_id = created["targetId"]
        print(f"[harness] Created Gateway target: {target_id}")
    else:
        control.update_gateway_target(
            gatewayIdentifier=gateway_id,
            targetId=target["targetId"],
            name=TARGET_NAME,
            description="Knowledge search and project task tools",
            targetConfiguration=target_config,
            credentialProviderConfigurations=[
                {"credentialProviderType": "GATEWAY_IAM_ROLE"}
            ],
        )
        target_id = target["targetId"]
        print(f"[harness] Updated Gateway target: {target_id}")

    for _ in range(60):
        current = control.get_gateway_target(
            gatewayIdentifier=gateway_id, targetId=target_id
        )
        status = current.get("status")
        print(f"[harness] Gateway target status: {status}")
        if status == "READY":
            break
        if status in {"FAILED", "DELETING"}:
            raise RuntimeError(f"Gateway target failed with status {status}")
        time.sleep(5)

    harness_role_arn = ensure_role(iam, "brse-lab-harness-role", {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "BedrockModel",
                "Effect": "Allow",
                "Action": [
                    "bedrock:InvokeModel",
                    "bedrock:InvokeModelWithResponseStream",
                    "bedrock:Converse",
                    "bedrock:ConverseStream",
                ],
                "Resource": [
                    "arn:aws:bedrock:*::foundation-model/*",
                    f"arn:aws:bedrock:*:{account_id}:inference-profile/*",
                ],
            },
            {
                "Sid": "GatewayTools",
                "Effect": "Allow",
                "Action": ["bedrock-agentcore:InvokeGateway"],
                "Resource": [gateway_arn],
            },
            {
                "Sid": "Guardrail",
                "Effect": "Allow",
                "Action": ["bedrock:ApplyGuardrail"],
                "Resource": [f"arn:aws:bedrock:{region}:{account_id}:guardrail/{env.get('GUARDRAIL_ID','*')}"],
            },
            {
                "Sid": "Logs",
                "Effect": "Allow",
                "Action": [
                    "logs:CreateLogGroup",
                    "logs:CreateLogStream",
                    "logs:PutLogEvents",
                ],
                "Resource": [f"arn:aws:logs:{region}:{account_id}:*"],
            },
        ],
    })

    system_prompt = (ROOT / "harness" / "system-prompt.md").read_text(
        encoding="utf-8"
    )
    config = {
        "executionRoleArn": harness_role_arn,
        "model": {
            "bedrockModelConfig": {
                "modelId": MODEL_ID,
                "maxTokens": 16384,
                "additionalParams": {"guardrailConfig": {
                    "guardrailIdentifier": env["GUARDRAIL_ID"],
                    "guardrailVersion": env.get("GUARDRAIL_VERSION", "1"),
                    "trace": "enabled"}},
            }
        },
        "systemPrompt": [{"text": system_prompt}],
        "tools": [{
            "type": "agentcore_gateway",
            "name": "brse-tools",
            "config": {
                "agentCoreGateway": {
                    "gatewayArn": gateway_arn,
                    "outboundAuth": {"awsIam": {}},
                }
            },
        }],
        "environment": {"agentCoreRuntimeEnvironment": {
            "lifecycleConfiguration": {
                "idleRuntimeSessionTimeout": 60,
                "maxLifetime": 3600}}},
        "allowedTools": ["*"],
        "memory": {"disabled": {}},
        "maxIterations": 20,
        "timeoutSeconds": 600,
    }

    existing = None
    for item in control.list_harnesses(maxResults=100).get("harnesses", []):
        if item.get("harnessName") == HARNESS_NAME:
            existing = item
    if existing is None:
        created = control.create_harness(
            harnessName=HARNESS_NAME,
            clientToken=secrets.token_hex(20),
            **config,
        )
        harness_id = created["harness"]["harnessId"]
        print(f"[harness] Created harness agent: {HARNESS_NAME} id={harness_id}")
    else:
        harness_id = existing["harnessId"]
        current = control.get_harness(harnessId=harness_id)["harness"]
        cur_model = current.get("model", {}).get("bedrockModelConfig", {})
        cur_prompt = (current.get("systemPrompt") or [{}])[0].get("text", "")
        cur_tools = current.get("tools") or []
        cur_gw = ""
        if cur_tools:
            cur_gw = (cur_tools[0].get("config", {}).get("agentCoreGateway", {})
                      .get("gatewayArn", ""))
        cur_guard = (cur_model.get("additionalParams", {})
                     .get("guardrailConfig", {}))
        desired_guard = config["model"]["bedrockModelConfig"]["additionalParams"]["guardrailConfig"]
        unchanged = (
            cur_model.get("modelId") == MODEL_ID
            and cur_model.get("maxTokens") == 16384
            and cur_prompt == system_prompt
            and cur_gw == gateway_arn
            and cur_guard.get("guardrailIdentifier") == desired_guard["guardrailIdentifier"]
            and str(cur_guard.get("guardrailVersion")) == str(desired_guard["guardrailVersion"])
            and current.get("status") == "READY")
        if unchanged:
            print("[harness] Agent unchanged; skip update")
            return 0
        update_config = dict(config)
        # UpdateHarness wraps memory in optionalValue, unlike CreateHarness.
        update_config["memory"] = {"optionalValue": config["memory"]}
        for attempt in range(30):
            status = control.get_harness(harnessId=harness_id)["harness"].get("status")
            if status not in {"CREATING", "UPDATING"}:
                break
            print(f"[harness] Agent {status}; waiting...")
            time.sleep(10)
        control.update_harness(
            harnessId=harness_id,
            clientToken=secrets.token_hex(20),
            **update_config,
        )
        print(f"[harness] Updated harness agent: {HARNESS_NAME} id={harness_id}")

    for _ in range(60):
        harness = control.get_harness(harnessId=harness_id)["harness"]
        status = harness.get("status")
        print(f"[harness] Status: {status}")
        if status in {"READY", "CREATE_FAILED", "UPDATE_FAILED"}:
            break
        time.sleep(5)

    print("[harness] Mở AWS Console > Amazon Bedrock > Agents, chọn "
          f"{HARNESS_NAME} để chat test và chỉnh sửa trên Console.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
