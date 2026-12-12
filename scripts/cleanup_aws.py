"""Delete lab AWS resources recorded in aws-outputs.json.

Dry-run by default. Pass --yes to actually delete.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yes", action="store_true", help="Actually delete resources")
    args = parser.parse_args()
    outputs = json.loads((ROOT / "aws-outputs.json").read_text(encoding="utf-8"))
    region = outputs.get("AWS_REGION", "us-east-1")
    profile = outputs.get("AWS_PROFILE") or None
    session = boto3.Session(profile_name=profile, region_name=region)
    prefix = outputs.get("PREFIX", "brse-lab")

    plan = [
        f"Knowledge Base {outputs.get('KNOWLEDGE_BASE_ID')}",
        f"Lambda {outputs.get('LAMBDA_FUNCTION_NAME')}",
        "3 Prompt Management prompts",
        f"Guardrail {outputs.get('GUARDRAIL_ID')}",
        f"S3 document bucket {outputs.get('DOC_BUCKET')}",
        f"S3 Vectors index {outputs.get('VECTOR_INDEX')} and bucket {outputs.get('VECTOR_BUCKET')}",
        f"IAM roles {prefix}-kb-role and {prefix}-lambda-role",
    ]
    print("Resources to delete:")
    for item in plan:
        print(f"- {item}")
    if not args.yes:
        print("\nDry-run only. Re-run with --yes to delete.")
        return 0

    def ignore(fn, *a, **kw):
        try:
            return fn(*a, **kw)
        except ClientError as exc:
            print(f"Skip: {exc.response.get('Error', {}).get('Code')}: {exc}")

    bedrock_agent = session.client("bedrock-agent")
    if outputs.get("KNOWLEDGE_BASE_ID"):
        ignore(bedrock_agent.delete_knowledge_base,
               knowledgeBaseId=outputs["KNOWLEDGE_BASE_ID"])
    ignore(session.client("lambda").delete_function,
           FunctionName=outputs.get("LAMBDA_FUNCTION_NAME", ""))
    for key in ["SUPERVISOR_PROMPT_ID", "KNOWLEDGE_PROMPT_ID", "PROJECT_PROMPT_ID"]:
        if outputs.get(key):
            ignore(bedrock_agent.delete_prompt, promptIdentifier=outputs[key])
    if outputs.get("GUARDRAIL_ID"):
        ignore(session.client("bedrock").delete_guardrail,
               guardrailIdentifier=outputs["GUARDRAIL_ID"])

    s3 = session.client("s3")
    bucket = outputs.get("DOC_BUCKET")
    if bucket:
        paginator = s3.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=bucket):
            objects = [{"Key": o["Key"]} for o in page.get("Contents", [])]
            if objects:
                s3.delete_objects(Bucket=bucket, Delete={"Objects": objects})
        ignore(s3.delete_bucket, Bucket=bucket)

    s3vectors = session.client("s3vectors")
    if outputs.get("VECTOR_BUCKET"):
        ignore(s3vectors.delete_index,
               vectorBucketName=outputs["VECTOR_BUCKET"],
               indexName=outputs.get("VECTOR_INDEX", "project-docs-index"))
        ignore(s3vectors.delete_vector_bucket,
               vectorBucketName=outputs["VECTOR_BUCKET"])

    iam = session.client("iam")
    for role, policy in [(f"{prefix}-kb-role", "kb-access")]:
        ignore(iam.delete_role_policy, RoleName=role, PolicyName=policy)
        ignore(iam.delete_role, RoleName=role)
    ignore(iam.detach_role_policy, RoleName=f"{prefix}-lambda-role",
           PolicyArn="arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole")
    ignore(iam.delete_role, RoleName=f"{prefix}-lambda-role")
    print("Cleanup requested. Knowledge Base deletion may take a few minutes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
