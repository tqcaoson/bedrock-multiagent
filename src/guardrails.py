from __future__ import annotations

from dataclasses import dataclass

from .aws_clients import client
from .config import settings


@dataclass
class GuardrailResult:
    intervened: bool
    text: str
    action_reason: str = ""


def apply_guardrail(text: str, source: str) -> GuardrailResult:
    """Apply the real Bedrock Guardrail to INPUT or OUTPUT text."""
    if not settings.guardrails_enabled:
        return GuardrailResult(intervened=False, text=text)
    response = client("bedrock-runtime").apply_guardrail(
        guardrailIdentifier=settings.guardrail_id,
        guardrailVersion=settings.guardrail_version,
        source=source,
        content=[{"text": {"text": text}}],
        outputScope="INTERVENTIONS",
    )
    intervened = response.get("action") == "GUARDRAIL_INTERVENED"
    outputs = response.get("outputs") or []
    output_text = outputs[0].get("text", text) if outputs else text
    return GuardrailResult(
        intervened=intervened,
        text=output_text if intervened else text,
        action_reason=response.get("actionReason", ""),
    )
