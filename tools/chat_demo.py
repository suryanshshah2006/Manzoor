"""Terminal demo of the intake agent (text only). Use made-up answers only.

    python tools/chat_demo.py --lang hi        # hi | hi_deva | en

Reads LLM_PROVIDER, LLM_MODEL, LLM_THINKING_LEVEL and LLM_API_KEY from .env via Settings.
With LLM_PROVIDER=fake (the default) it makes no network call and only explains how to switch
to Gemini. A bad setting stops it at startup with a clear message.
"""

import argparse
import sys
import threading

from pydantic import SecretStr, ValidationError

from manzoor_agents import LANGUAGES, Escalation, IntakeAgent, ServiceUnavailable
from manzoor_agents.llm import GeminiProvider, LLMError
from manzoor_api.settings import Settings
from manzoor_rules import JOURNEYS_DIR, load_journey, load_messages

PACK = JOURNEYS_DIR / "gst_registration_proprietorship"
MASK = "**********"


def service_debug_line(result: ServiceUnavailable, api_key: SecretStr) -> str:
    """Why the provider failed: error type and message, with the key masked again here in
    case a provider did not scrub it. Never prints the key. Says "rate limited" plainly."""
    error = result.error
    secret = api_key.get_secret_value()
    if secret:
        error = error.replace(secret, MASK)
    hint = "RATE LIMITED - wait and retry. " if "rate limited" in error else ""
    return (
        f"[{hint}LLM provider failed while reading '{result.fact}': {error}; "
        f"facts kept: {dict(result.facts)}]"
    )


def startup_error(exc: ValidationError) -> str:
    """One line per bad setting, by its .env name. Shows the messages, never the input values."""
    lines = ["Cannot start: fix these settings in .env"]
    for error in exc.errors(include_input=False, include_url=False):
        name = ".".join(str(part) for part in error["loc"]).upper()
        lines.append(f"- {name}: {error['msg'].removeprefix('Value error, ')}")
    return "\n".join(lines)


class WaitingProvider:
    """Wraps a provider for the terminal: prints "..." while waiting, and runs the call in a
    daemon thread joined with a short timeout, so Ctrl+C is honoured on Windows even while
    the SDK is blocked in a network read. The abandoned thread dies with the process."""

    def __init__(self, inner, out=None, poll_s: float = 0.2) -> None:
        self.inner = inner
        self.out = out or (lambda text: print(text, flush=True))
        self.poll_s = poll_s

    @property
    def calls(self):
        return getattr(self.inner, "calls", [])

    def generate_json(self, system_prompt: str, user_message: str, schema: dict) -> dict:
        self.out("...")
        box: dict = {}

        def work() -> None:
            try:
                box["value"] = self.inner.generate_json(system_prompt, user_message, schema)
            except BaseException as exc:  # handed back to the caller's thread below
                box["error"] = exc

        worker = threading.Thread(target=work, name="llm-call", daemon=True)
        worker.start()
        while worker.is_alive():
            worker.join(self.poll_s)  # returns often, so KeyboardInterrupt gets through
        if "error" in box:
            raise box["error"]
        return box["value"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--lang", choices=LANGUAGES, default="hi")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    try:
        settings = Settings()
    except ValidationError as exc:
        print(startup_error(exc))
        return 2
    if settings.llm_provider != "gemini":
        print("LLM_PROVIDER is 'fake': nothing to chat with.")
        print("Set LLM_PROVIDER=gemini and LLM_API_KEY in .env to try the demo.")
        return 2
    try:
        llm = GeminiProvider(
            settings.llm_api_key, settings.llm_model, thinking_level=settings.llm_thinking_level
        )
    except LLMError as exc:
        print(f"Cannot start: {exc}")
        return 2

    journey = load_journey(PACK)
    waiting = WaitingProvider(llm)
    agent = IntakeAgent(journey, load_messages(PACK, journey), waiting, lang=args.lang)
    print(f"Manzoor intake demo ({settings.llm_model}). Synthetic answers only - no real details.")
    print("This is a mock: nothing is submitted anywhere. Ctrl+C to stop.\n")
    return converse(agent, lambda question: input(f"{question}\n> "), settings.llm_api_key, llm)


def converse(agent: IntakeAgent, ask, api_key: SecretStr, llm) -> int:
    """Run the conversation and print the outcome. Ctrl+C (or end of input) exits cleanly."""
    try:
        result = agent.run(ask)
    except (KeyboardInterrupt, EOFError):
        print("\nStopped.")
        return 130
    print()
    if isinstance(result, Escalation):
        print(result.text)
        print(f"[{result.reason}: could not read the answer for '{result.fact}']")
        return 1
    if isinstance(result, ServiceUnavailable):
        print(result.text)
        print(service_debug_line(result, api_key))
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
