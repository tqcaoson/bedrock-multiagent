import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PROMPT_SOURCE", "local")

from src.cache import NamedTTLCache  # noqa: E402
from src.prompts import _extract_text_template, load_prompt  # noqa: E402


def test_ttl_cache_hit():
    cache = NamedTTLCache("test", ttl_seconds=60)
    calls = []
    assert cache.get_or_set("k", lambda: calls.append(1) or "v") == "v"
    assert cache.get_or_set("k", lambda: calls.append(1) or "v2") == "v"
    assert calls == [1]
    assert cache.stats() == {"hits": 1, "misses": 1}


def test_local_prompt_rendering():
    prompt = load_prompt("supervisor", language="Japanese")
    assert "Japanese" in prompt
    assert "{{language}}" not in prompt
    assert "{{current_date}}" not in prompt


def test_extract_bedrock_text_prompt():
    response = {"variants": [{"templateConfiguration": {"text": {"text": "hello"}}}]}
    assert _extract_text_template(response) == "hello"
