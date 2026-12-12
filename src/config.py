from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")
# An empty AWS_PROFILE in .env makes botocore look for a profile named ""
# even when profile_name=None is passed explicitly. Drop empty values.
for _name in ("AWS_PROFILE", "AWS_REGION"):
    if not (os.getenv(_name) or "").strip():
        os.environ.pop(_name, None)


def _bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    region: str = os.getenv("AWS_REGION", "us-east-1")
    profile: str | None = (os.getenv("AWS_PROFILE") or "").strip() or None
    # Legacy single-model setting. SUPERVISOR_MODEL_ID / SPECIALIST_MODEL_ID
    # override it per agent role; defaults are the economical lab pairing:
    # Claude Haiku 4.5 supervises, Amazon Nova 2 Lite runs the specialists.
    model_id: str = os.getenv(
        "BEDROCK_MODEL_ID", "global.anthropic.claude-haiku-4-5-20251001-v1:0"
    )
    supervisor_model_id: str = os.getenv("SUPERVISOR_MODEL_ID") or os.getenv(
        "BEDROCK_MODEL_ID", "global.anthropic.claude-haiku-4-5-20251001-v1:0"
    )
    specialist_model_id: str = os.getenv("SPECIALIST_MODEL_ID") or os.getenv(
        "BEDROCK_MODEL_ID", "global.amazon.nova-2-lite-v1:0"
    )
    knowledge_base_id: str = os.getenv("KNOWLEDGE_BASE_ID", "")
    lambda_function_name: str = os.getenv(
        "LAMBDA_FUNCTION_NAME", "brse-lab-project-tools"
    )
    prompt_source: str = os.getenv("PROMPT_SOURCE", "bedrock").lower()
    supervisor_prompt_id: str = os.getenv("SUPERVISOR_PROMPT_ID", "")
    supervisor_prompt_version: str = os.getenv("SUPERVISOR_PROMPT_VERSION", "1")
    knowledge_prompt_id: str = os.getenv("KNOWLEDGE_PROMPT_ID", "")
    knowledge_prompt_version: str = os.getenv("KNOWLEDGE_PROMPT_VERSION", "1")
    project_prompt_id: str = os.getenv("PROJECT_PROMPT_ID", "")
    project_prompt_version: str = os.getenv("PROJECT_PROMPT_VERSION", "1")
    guardrails_enabled: bool = _bool("GUARDRAILS_ENABLED", True)
    guardrail_id: str = os.getenv("GUARDRAIL_ID", "")
    guardrail_version: str = os.getenv("GUARDRAIL_VERSION", "1")
    demo_date: str = os.getenv("DEMO_DATE", "2026-12-11")
    prompt_cache_ttl: int = int(os.getenv("PROMPT_CACHE_TTL_SECONDS", "300"))
    knowledge_cache_ttl: int = int(os.getenv("KNOWLEDGE_CACHE_TTL_SECONDS", "600"))
    lambda_cache_ttl: int = int(os.getenv("LAMBDA_CACHE_TTL_SECONDS", "60"))

    def validate(self) -> list[str]:
        errors: list[str] = []
        try:
            date.fromisoformat(self.demo_date)
        except ValueError:
            errors.append("DEMO_DATE must use YYYY-MM-DD")
        if not self.knowledge_base_id:
            errors.append("KNOWLEDGE_BASE_ID is missing")
        if not self.lambda_function_name:
            errors.append("LAMBDA_FUNCTION_NAME is missing")
        if self.prompt_source not in {"bedrock", "local"}:
            errors.append("PROMPT_SOURCE must be 'bedrock' or 'local'")
        if self.prompt_source == "bedrock":
            for label, value in [
                ("SUPERVISOR_PROMPT_ID", self.supervisor_prompt_id),
                ("KNOWLEDGE_PROMPT_ID", self.knowledge_prompt_id),
                ("PROJECT_PROMPT_ID", self.project_prompt_id),
            ]:
                if not value:
                    errors.append(f"{label} is missing (or set PROMPT_SOURCE=local)")
        if self.guardrails_enabled and not self.guardrail_id:
            errors.append("GUARDRAIL_ID is missing (or set GUARDRAILS_ENABLED=false)")
        return errors


settings = Settings()
