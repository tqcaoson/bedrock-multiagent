"""Create the 3-agent multi-agent version on the AWS Console.

Supervisor (brse_assistant, Haiku 4.5) delegates to Knowledge Agent and
Project Data Agent (Nova 2 Lite) through a bridge Lambda that calls
InvokeHarness. Specialists keep only their own Gateway tools.

Run after provision_aws.py and create_harness_agent.py:

    docker compose run --rm app python scripts/create_multi_agent_console.py

Idempotent: gateway, targets, bridge Lambda, roles and harnesses are
reused by name and updated in place.
"""

from __future__ import annotations

import io
import json
import secrets
import sys
import time
import zipfile
from pathlib import Path

import boto3
from botocore.exceptions import ClientError
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
GATEWAY_NAME = "brse-tools-gateway"
BRIDGE_NAME = "brse-lab-agent-bridge"
HAIKU = "global.anthropic.claude-haiku-4-5-20251001-v1:0"
NOVA = "global.amazon.nova-2-lite-v1:0"


def ensure_role(iam, name: str, service: str, policy: dict) -> str:
    trust = {"Version": "2012-10-17", "Statement": [{
        "Effect": "Allow", "Principal": {"Service": service},
        "Action": "sts:AssumeRole"}]}
    try:
        arn = iam.get_role(RoleName=name)["Role"]["Arn"]
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "NoSuchEntity":
            raise
        arn = iam.create_role(
            RoleName=name, AssumeRolePolicyDocument=json.dumps(trust),
            Description="BRSE multi-agent Console role")["Role"]["Arn"]
        print(f"[multi] Created IAM role: {name}")
        time.sleep(10)
    iam.put_role_policy(RoleName=name, PolicyName="brse-multi-access",
                        PolicyDocument=json.dumps(policy))
    return arn


def wait_gateway(control, gateway_id: str) -> dict:
    for _ in range(60):
        current = control.get_gateway(gatewayIdentifier=gateway_id)
        if current.get("status") == "READY":
            return current
        if current.get("status") in {"FAILED", "DELETING"}:
            raise RuntimeError(f"Gateway {current.get('status')}")
        time.sleep(5)
    raise TimeoutError("Gateway not READY")


def ensure_target(control, gateway_id, name, lambda_arn, tools):
    config = {"mcp": {"lambda": {"lambdaArn": lambda_arn,
              "toolSchema": {"inlinePayload": tools}}}}
    creds = [{"credentialProviderType": "GATEWAY_IAM_ROLE"}]
    existing = None
    for target in control.list_gateway_targets(
            gatewayIdentifier=gateway_id).get("items", []):
        if target.get("name") == name:
            existing = target
    if existing:
        control.update_gateway_target(
            gatewayIdentifier=gateway_id, targetId=existing["targetId"],
            name=name, description=name, targetConfiguration=config,
            credentialProviderConfigurations=creds)
        target_id = existing["targetId"]
        print(f"[multi] Updated target: {name}")
    else:
        # IAM policy changes propagate slowly; Gateway validates the
        # execution role at target creation, so retry briefly.
        for attempt in range(12):
            try:
                created = control.create_gateway_target(
                    gatewayIdentifier=gateway_id, name=name, description=name,
                    targetConfiguration=config,
                    credentialProviderConfigurations=creds)
                break
            except ClientError as exc:
                if "lacks permission" not in str(exc) or attempt == 11:
                    raise
                print(f"[multi] Waiting IAM propagation for {name}...")
                time.sleep(10)
        target_id = created["targetId"]
        print(f"[multi] Created target: {name}")
    for _ in range(60):
        status = control.get_gateway_target(
            gatewayIdentifier=gateway_id, targetId=target_id).get("status")
        if status == "READY":
            return target_id
        if status in {"FAILED", "DELETING"}:
            raise RuntimeError(f"Target {name} {status}")
        time.sleep(5)
    raise TimeoutError(f"Target {name} not READY")


def ensure_harness(control, name, model_id, prompt_file, gateway_arn,
                   tool_name, role_arn):
    prompt = (ROOT / prompt_file).read_text(encoding="utf-8")
    config = {
        "executionRoleArn": role_arn,
        "model": {"bedrockModelConfig": {
            "modelId": model_id, "temperature": 0.2, "maxTokens": 4096}},
        "systemPrompt": [{"text": prompt}],
        "tools": [{"type": "agentcore_gateway", "name": tool_name,
                   "config": {"agentCoreGateway": {
                       "gatewayArn": gateway_arn,
                       "outboundAuth": {"awsIam": {}}}}}],
        "allowedTools": ["*"],
        "memory": {"disabled": {}},
        "maxIterations": 20,
        "timeoutSeconds": 600,
    }
    existing = None
    for harness in control.list_harnesses().get("harnesses", []):
        if harness.get("harnessName") == name:
            existing = harness
    if existing:
        update = dict(config)
        update["memory"] = {"optionalValue": config["memory"]}
        control.update_harness(
            harnessId=existing["harnessId"],
            clientToken=secrets.token_hex(20), **update)
        harness_id = existing["harnessId"]
        print(f"[multi] Updated harness: {name}")
    else:
        created = control.create_harness(
            harnessName=name, clientToken=secrets.token_hex(20), **config)
        harness_id = created["harness"]["harnessId"]
        print(f"[multi] Created harness: {name}")
    for _ in range(60):
        current = control.get_harness(harnessId=harness_id)["harness"]
        if current.get("status") == "READY":
            print(f"[multi] Harness READY: {name}")
            return current["arn"]
        if current.get("status") in {"FAILED", "DELETING"}:
            raise RuntimeError(f"Harness {name} {current.get('status')}")
        time.sleep(5)
    raise TimeoutError(f"Harness {name} not READY")


def deploy_bridge(session, role_arn, env_vars):
    lam = session.client("lambda")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(ROOT / "lambda" / "agent_bridge.py", "agent_bridge.py")
    code = buffer.getvalue()
    try:
        lam.get_function(FunctionName=BRIDGE_NAME)
        lam.update_function_code(FunctionName=BRIDGE_NAME, ZipFile=code,
                                 Publish=True)
        lam.get_waiter("function_updated_v2").wait(FunctionName=BRIDGE_NAME)
        lam.update_function_configuration(
            FunctionName=BRIDGE_NAME, Role=role_arn, Timeout=300,
            MemorySize=256, Environment={"Variables": env_vars})
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ResourceNotFoundException":
            raise
        lam.create_function(
            FunctionName=BRIDGE_NAME, Runtime="python3.12", Role=role_arn,
            Handler="agent_bridge.lambda_handler", Code={"ZipFile": code},
            Timeout=300, MemorySize=256,
            Environment={"Variables": env_vars}, Publish=True)
    lam.get_waiter("function_active_v2").wait(FunctionName=BRIDGE_NAME)
    arn = lam.get_function(FunctionName=BRIDGE_NAME)["Configuration"]["FunctionArn"]
    print(f"[multi] Bridge Lambda ready: {BRIDGE_NAME}")
    return arn


def main() -> int:
    env = {k: v for k, v in dotenv_values(ROOT / ".env").items() if v}
    if not env.get("KNOWLEDGE_BASE_ID"):
        print("Hãy chạy provision_aws.py và create_harness_agent.py trước.",
              file=sys.stderr)
        return 2
    region = env.get("AWS_REGION", "us-east-1")
    session = boto3.Session(region_name=region)
    account_id = session.client("sts").get_caller_identity()["Account"]
    iam = session.client("iam")
    control = session.client("bedrock-agentcore-control")
    tools_lambda = env.get("LAMBDA_FUNCTION_NAME", "brse-lab-project-tools")
    tools_arn = f"arn:aws:lambda:{region}:{account_id}:function:{tools_lambda}"
    print(f"[multi] Account={account_id} Region={region}")

    gateway = None
    for item in control.list_gateways().get("items", []):
        if item.get("name") == GATEWAY_NAME:
            gateway = item
    if not gateway:
        print("Chưa có Gateway. Hãy chạy create_harness_agent.py trước.",
              file=sys.stderr)
        return 2
    gateway = wait_gateway(control, gateway["gatewayId"])
    gateway_id, gateway_arn = gateway["gatewayId"], gateway["gatewayArn"]

    all_tools = json.loads(
        (ROOT / "harness" / "tool-schema.json").read_text(encoding="utf-8"))
    knowledge_tools = [t for t in all_tools
                       if t["name"] == "search_project_knowledge"]
    project_tools = [t for t in all_tools
                     if t["name"] != "search_project_knowledge"]
    ensure_target(control, gateway_id, "brse-knowledge", tools_arn,
                  knowledge_tools)
    ensure_target(control, gateway_id, "brse-project-data", tools_arn,
                  project_tools)

    harness_role = ensure_role(
        iam, "brse-lab-harness-role", "bedrock-agentcore.amazonaws.com", {
            "Version": "2012-10-17", "Statement": [
                {"Effect": "Allow",
                 "Action": ["bedrock:InvokeModel",
                            "bedrock:InvokeModelWithResponseStream"],
                 "Resource": "*"},
                {"Effect": "Allow",
                 "Action": ["bedrock-agentcore:InvokeGateway"],
                 "Resource": gateway_arn},
                {"Effect": "Allow",
                 "Action": ["logs:CreateLogGroup", "logs:CreateLogStream",
                            "logs:PutLogEvents"],
                 "Resource": "arn:aws:logs:*:*:*"}]})

    knowledge_arn = ensure_harness(
        control, "knowledge_agent", NOVA,
        "harness/multi/knowledge-prompt.md", gateway_arn,
        "brse-knowledge", harness_role)
    project_arn = ensure_harness(
        control, "project_data_agent", NOVA,
        "harness/multi/project-data-prompt.md", gateway_arn,
        "brse-project-data", harness_role)

    bridge_role = ensure_role(
        iam, "brse-lab-bridge-role", "lambda.amazonaws.com", {
            "Version": "2012-10-17", "Statement": [
                {"Effect": "Allow",
                 "Action": ["bedrock-agentcore:InvokeHarness",
                            "bedrock-agentcore:InvokeAgentRuntime"],
                 "Resource": [knowledge_arn, project_arn]},
                {"Effect": "Allow",
                 "Action": ["logs:CreateLogGroup", "logs:CreateLogStream",
                            "logs:PutLogEvents"],
                 "Resource": "arn:aws:logs:*:*:*"}]})
    bridge_arn = deploy_bridge(session, bridge_role, {
        "KNOWLEDGE_AGENT_ARN": knowledge_arn,
        "PROJECT_DATA_AGENT_ARN": project_arn})

    # Gateway role must invoke both the tools Lambda and bridge Lambda.
    ensure_role(
        iam, "brse-lab-gateway-role", "bedrock-agentcore.amazonaws.com", {
            "Version": "2012-10-17", "Statement": [{
                "Effect": "Allow", "Action": ["lambda:InvokeFunction"],
                "Resource": [tools_arn, bridge_arn]}]})
    supervisor_tools = json.loads(
        (ROOT / "harness" / "multi" / "supervisor-tools.json")
        .read_text(encoding="utf-8"))
    ensure_target(control, gateway_id, "brse-supervisor", bridge_arn,
                  supervisor_tools)
    ensure_harness(
        control, "brse_assistant", HAIKU,
        "harness/multi/supervisor-prompt.md", gateway_arn,
        "brse-supervisor", harness_role)

    print("[multi] Xong. Mở Console > Agents: brse_assistant (Supervisor), "
          "knowledge_agent, project_data_agent.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
