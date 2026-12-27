"""Terminal demo of the intake agent (text only). Use made-up answers only.

    python tools/chat_demo.py --lang hi        # hi | hi_deva | en

Reads LLM_PROVIDER, LLM_MODEL and LLM_API_KEY from .env via Settings. With LLM_PROVIDER=fake
(the default) it makes no network call and only explains how to switch to Gemini.
"""

import argparse
import sys

from pydantic import SecretStr

from manzoor_agents import LANGUAGES, Escalation, IntakeAgent, ServiceUnavailable
from manzoor_agents.llm import GeminiProvider, LLMError
from manzoor_api.settings import Settings
from manzoor_rules import JOURNEYS_DIR, load_journey, load_messages

PACK = JOURNEYS_DIR / "gst_registration_proprietorship"
MASK = "**********"


def service_debug_line(result: ServiceUnavailable, api_key: SecretStr) -> str:
    """Why the provider failed: error type and message, with the key masked again here in
    case a provider did not scrub it. Never prints the key."""
    error = result.error
    secret = api_key.get_secret_value()
    if secret:
        error = error.replace(secret, MASK)
    return (
        f"[LLM provider failed while reading '{result.fact}': {error}; "
        f"facts kept: {dict(result.facts)}]"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--lang", choices=LANGUAGES, default="hi")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    settings = Settings()
    if settings.llm_provider != "gemini":
        print("LLM_PROVIDER is 'fake': nothing to chat with.")
        print("Set LLM_PROVIDER=gemini and LLM_API_KEY in .env to try the demo.")
        return 2
    try:
        llm = GeminiProvider(settings.llm_api_key, settings.llm_model)
    except LLMError as exc:
        print(f"Cannot start: {exc}")
        return 2

    journey = load_journey(PACK)
    agent = IntakeAgent(journey, load_messages(PACK, journey), llm, lang=args.lang)
    print(f"Manzoor intake demo ({settings.llm_model}). Synthetic answers only - no real details.")
    print("This is a mock: nothing is submitted anywhere.\n")

    result = agent.run(lambda question: input(f"{question}\n> "))
    print()
    if isinstance(result, Escalation):
        print(result.text)
        print(f"[{result.reason}: could not read the answer for '{result.fact}']")
        return 1
    if isinstance(result, ServiceUnavailable):
        print(result.text)
        print(service_debug_line(result, settings.llm_api_key))
        return 3
    print(f"Result: {result.result.kind}")
    for item in result.explanations:
        print(f"- {item.requirement_id}: {item.status}")
        if item.explanation:
            print(f"    {item.explanation}  [{item.cite}]")
    calls = getattr(llm, "calls", [])
    total_ms = sum(c.latency_ms for c in calls)
    print(f"\nLLM calls: {len(calls)}, total latency {total_ms:.0f} ms, cost: not configured")
    return 0


if __name__ == "__main__":
    sys.exit(main())
