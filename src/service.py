from __future__ import annotations

from .agents import build_supervisor
from .guardrails import apply_guardrail

LANGUAGES = {"vi": "Vietnamese", "ja": "Japanese", "en": "English"}


def answer_question(question: str, lang: str = "vi") -> str:
    """Run the full flow once: guardrail in, 3 agents, guardrail out."""
    input_check = apply_guardrail(question, "INPUT")
    if input_check.intervened:
        return input_check.text
    # Fresh Supervisor per question: no conversation history leaks, while
    # module-level TTL caches stay alive in this process.
    supervisor = build_supervisor(LANGUAGES.get(lang, "Vietnamese"))
    result = str(supervisor(question))
    return apply_guardrail(result, "OUTPUT").text
