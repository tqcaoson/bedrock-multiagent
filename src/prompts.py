from __future__ import annotations

from .aws_clients import client
from .cache import NamedTTLCache
from .config import PROJECT_ROOT, settings

_prompt_cache = NamedTTLCache("prompt", settings.prompt_cache_ttl)

_LOCAL_FILES = {
    "supervisor": PROJECT_ROOT / "prompts" / "supervisor.md",
    "knowledge": PROJECT_ROOT / "prompts" / "knowledge.md",
    "project_data": PROJECT_ROOT / "prompts" / "project_data.md",
}
_BEDROCK_IDS = {
    "supervisor": (settings.supervisor_prompt_id, settings.supervisor_prompt_version),
    "knowledge": (settings.knowledge_prompt_id, settings.knowledge_prompt_version),
    "project_data": (settings.project_prompt_id, settings.project_prompt_version),
}


def _extract_text_template(response: dict) -> str:
    variants = response.get("variants") or []
    if not variants:
        raise ValueError("Prompt Management returned no variants")
    template = variants[0].get("templateConfiguration") or {}
    if "text" in template:
        return template["text"]["text"]
    if "chat" in template:
        # Chat prompts: join system + message texts into one system prompt.
        chat = template["chat"]
        parts: list[str] = []
        for block in chat.get("system") or []:
            if isinstance(block, dict) and block.get("text"):
                parts.append(block["text"])
        for message in chat.get("messages") or []:
            for block in message.get("content") or []:
                if isinstance(block, dict) and block.get("text"):
                    parts.append(block["text"])
        if parts:
            return "\n\n".join(parts)
    raise ValueError(f"Unsupported prompt template shape: {list(template.keys())}")


def _load_template(name: str) -> str:
    if settings.prompt_source == "local":
        return _LOCAL_FILES[name].read_text(encoding="utf-8")
    prompt_id, version = _BEDROCK_IDS[name]
    response = client("bedrock-agent").get_prompt(
        promptIdentifier=prompt_id,
        promptVersion=version,
    )
    return _extract_text_template(response)


def load_prompt(name: str, *, language: str) -> str:
    """Load a pinned prompt version and render {{language}} / {{current_date}}."""
    key = (settings.prompt_source, name, language, settings.demo_date)
    template = _prompt_cache.get_or_set(key, lambda: _load_template(name))
    return template.replace("{{language}}", language).replace(
        "{{current_date}}", settings.demo_date
    )


def prompt_cache_stats() -> dict[str, int]:
    return _prompt_cache.stats()
