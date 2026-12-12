from __future__ import annotations

import argparse
import logging
import sys

from .agents import build_supervisor
from .config import settings
from .guardrails import apply_guardrail
from .prompts import prompt_cache_stats
from .tools import tool_cache_stats

LANGUAGES = {"vi": "Vietnamese", "ja": "Japanese", "en": "English"}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Multi-Agent IT Project Assistant for BRSE (Bedrock + Strands)"
    )
    parser.add_argument("question", nargs="*", help="Question for the assistant")
    parser.add_argument("--lang", choices=sorted(LANGUAGES), default="vi")
    parser.add_argument("--check-config", action="store_true",
                        help="Only validate .env configuration and exit")
    parser.add_argument("--verbose", action="store_true",
                        help="Show delegation and cache logs")
    parser.add_argument("--interactive", action="store_true",
                        help="Ask multiple questions in one process (shows TTL cache hits)")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s %(message)s",
        stream=sys.stderr,
    )

    errors = settings.validate()
    if errors:
        print("Configuration is incomplete:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        print("Copy .env.example to .env and follow README.md.", file=sys.stderr)
        return 2
    if args.check_config:
        print("Configuration OK")
        print(f"Region: {settings.region}")
        print(f"Supervisor model: {settings.supervisor_model_id}")
        print(f"Specialist model: {settings.specialist_model_id}")
        print(f"Knowledge Base: {settings.knowledge_base_id}")
        print(f"Lambda: {settings.lambda_function_name}")
        print(f"Prompt source: {settings.prompt_source}")
        print(f"Guardrails enabled: {settings.guardrails_enabled}")
        print(f"Demo date: {settings.demo_date}")
        return 0

    def ask(question: str) -> None:
        input_check = apply_guardrail(question, "INPUT")
        if input_check.intervened:
            print(input_check.text)
            return
        # Fresh Supervisor per question: no conversation history leaks,
        # while module-level TTL caches stay alive in this process.
        supervisor = build_supervisor(LANGUAGES[args.lang])
        result = str(supervisor(question))
        output_check = apply_guardrail(result, "OUTPUT")
        print(output_check.text)
        if args.verbose:
            print(
                f"Cache stats: prompt={prompt_cache_stats()} tools={tool_cache_stats()}",
                file=sys.stderr,
            )

    if args.interactive:
        print("Interactive mode. Type 'exit' to quit.")
        while True:
            question = input("\nQuestion: ").strip()
            if question.lower() in {"exit", "quit"}:
                return 0
            if question:
                ask(question)

    question = " ".join(args.question).strip()
    if not question:
        question = input("Question: ").strip()
    if not question:
        print("Question is empty.", file=sys.stderr)
        return 2
    ask(question)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
