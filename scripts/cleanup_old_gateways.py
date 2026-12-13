"""Delete the 3 old multi-agent gateways and their targets.

Keeps brse-tools-gateway (used by the single agent) untouched.
Run inside the project Docker container:

    docker compose run --rm app python scripts/cleanup_old_gateways.py
"""

from __future__ import annotations

import time

import boto3
from dotenv import dotenv_values
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OLD_GATEWAYS = {
    "brse-supervisor-gateway",
    "brse-knowledge-gateway",
    "brse-project-data-gateway",
}


def main() -> int:
    env = {k: v for k, v in dotenv_values(ROOT / ".env").items() if v}
    region = env.get("AWS_REGION", "us-east-1")
    control = boto3.Session(region_name=region).client(
        "bedrock-agentcore-control")
    for gateway in control.list_gateways().get("items", []):
        name = gateway.get("name")
        if name not in OLD_GATEWAYS:
            continue
        gateway_id = gateway.get("gatewayIdentifier") or gateway["gatewayId"]
        for target in control.list_gateway_targets(
                gatewayIdentifier=gateway_id).get("items", []):
            print(f"Deleting target {target.get('name')} in {name}")
            control.delete_gateway_target(
                gatewayIdentifier=gateway_id, targetId=target["targetId"])
        for _ in range(30):
            remaining = control.list_gateway_targets(
                gatewayIdentifier=gateway_id).get("items", [])
            if not remaining:
                break
            print(f"Waiting targets deleted in {name}: {len(remaining)}")
            time.sleep(5)
        print(f"Deleting gateway {name}")
        control.delete_gateway(gatewayIdentifier=gateway_id)
    print("Done. brse-tools-gateway kept.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
