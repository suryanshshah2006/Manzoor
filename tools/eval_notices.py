"""Live eval of the notice reader on the synthetic REG-03 notices. Not part of pytest.

    python tools/eval_notices.py

Makes real LLM calls: needs LLM_PROVIDER=gemini and LLM_API_KEY in .env (read via Settings).
For each fixture in tests/fixtures/notices/expected.json it builds the Decision from that case's
facts, runs read_notice() and scores it:

- PASS       the verdicts match.
- SAFE_MISS  the only differences are "expected X, got NEEDS_CA": a CA looks at it. Not a failure.
- FAIL       anything else. OVERCLAIM marks an unexpected UNLISTED_DOCUMENT, SHOULD_NOT_BE_SOUGHT
             or QUERY_SHOULD_NOT_BE_RAISED: telling the user the officer should not ask is the
             costly mistake.
- SKIPPED    the provider answered 503 or 429, again on one retry 5 s later.

QUOTE_SHORT marks an expected quote that is not inside any displayed quote (printed only).
A case's optional_demands may be returned too; if returned with their verdict, they are ignored.
Synthetic fixtures only. Exit code 0 if no case FAILs, 1 otherwise, 2 if it cannot start.
"""

import json
import re
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

from pydantic import ValidationError

from manzoor_agents import NoticeEscalation, NoticeRead, NoticeServiceUnavailable, read_notice
from manzoor_agents.llm import GeminiProvider, LLMError
from manzoor_api.settings import Settings
from manzoor_rules import JOURNEYS_DIR, Decision, evaluate, load_journey, load_messages

PACK = JOURNEYS_DIR / "gst_registration_proprietorship"
NOTICES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "notices"
MASK = "**********"
SAFE = "NEEDS_CA"
OVERCLAIMS = frozenset({"UNLISTED_DOCUMENT", "SHOULD_NOT_BE_SOUGHT", "QUERY_SHOULD_NOT_BE_RAISED"})
TRANSIENT = re.compile(r"\b(?:429|503)\b")
RETRY_WAIT_S = 5.0
OUTCOMES = ("PASS", "SAFE_MISS", "FAIL", "SKIPPED")


def _flat(text: str) -> str:
    return " ".join(text.lower().split())


@dataclass(frozen=True)
class Score:
    outcome: str  # one of OUTCOMES
    expected: list[str]
    got: list[str]
    overclaims: list[str] = field(default_factory=list)  # unexpected overclaiming verdicts
    short_quotes: list[str] = field(default_factory=list)  # expected quotes not displayed


def is_transient(result) -> bool:
    """A provider 503 (overloaded) or 429 (rate limited): worth one retry, then skipped."""
    return isinstance(result, NoticeServiceUnavailable) and bool(TRANSIENT.search(result.error))


def run_case(read, sleep=time.sleep):
    """read() once; on a 503/429, wait RETRY_WAIT_S and read() once more.
    Returns (last result, every LLM call made)."""
    result = read()
    calls = list(result.calls)
    if is_transient(result):
        sleep(RETRY_WAIT_S)
        result = read()
        calls += result.calls
    return result, calls


def got_verdicts(result, case: dict) -> list[str]:
    """Verdicts returned, without optional demands that got their expected verdict."""
    if not isinstance(result, NoticeRead):
        label = "ESCALATION" if isinstance(result, NoticeEscalation) else "SERVICE_UNAVAILABLE"
        return [f"{label}: {getattr(result, 'detail', None) or result.error}"]
    optional = {_flat(d["quote"]): d["verdict"] for d in case.get("optional_demands", [])}
    return [
        v.kind.value
        for v in result.report.verdicts
        if not any(
            q in _flat(v.demand.quote) and verdict == v.kind.value
            for q, verdict in optional.items()
        )
    ]


def overclaims(expected: list[str], got: list[str]) -> list[str]:
    """Overclaiming verdicts that were not expected: position by position when the lengths
    match, otherwise by count."""
    if len(got) == len(expected):
        return [g for g, e in zip(got, expected, strict=True) if g != e and g in OVERCLAIMS]
    extra = Counter(got) - Counter(expected)
    return sorted(v for v in extra.elements() if v in OVERCLAIMS)


def short_quotes(result, case: dict) -> list[str]:
    """Expected quotes that do not appear inside any displayed quote."""
    if not isinstance(result, NoticeRead):
        return []
    shown = [_flat(v.demand.quote) for v in result.report.verdicts]
    return [d["quote"] for d in case["demands"] if not any(_flat(d["quote"]) in s for s in shown)]


def score(case: dict, result) -> Score:
    expected = [d["verdict"] for d in case["demands"]]
    got = got_verdicts(result, case)
    if is_transient(result):
        return Score("SKIPPED", expected, got)
    if got == expected:
        outcome = "PASS"
    elif len(got) == len(expected) and all(
        g == e or g == SAFE for g, e in zip(got, expected, strict=True)
    ):
        outcome = "SAFE_MISS"
    else:
        outcome = "FAIL"
    return Score(outcome, expected, got, overclaims(expected, got), short_quotes(result, case))


def report_lines(name: str, result, scored: Score, calls, secret: str = "") -> list[str]:
    latency = sum(call.latency_ms for call in calls)
    flag = " OVERCLAIM" if scored.overclaims else ""
    lines = [
        f"{scored.outcome}{flag}  {name}  {latency:.0f} ms, {len(calls)} call(s)",
        f"      expected: {scored.expected}",
        f"      got:      {scored.got}",
    ]
    if scored.overclaims:
        lines.append(f"      OVERCLAIM: {scored.overclaims}")
    lines += [f"      QUOTE_SHORT: {quote!r}" for quote in scored.short_quotes]
    if isinstance(result, NoticeRead):
        for verdict in result.report.verdicts:
            demand = verdict.demand
            lines.append(f"        - {demand.kind.value} / {demand.requirement}: {demand.quote!r}")
        if result.dropped:
            lines.append(f"        ({result.dropped} quote(s) not found, retried)")
    if secret:  # provider errors are scrubbed already; mask again in case one was not
        lines = [line.replace(secret, MASK) for line in lines]
    return lines


def summary_line(scores: list[Score], total_ms: float) -> str:
    counts = Counter(s.outcome for s in scores)
    parts = " / ".join(f"{counts[o]} {o.lower()}" for o in OUTCOMES)
    return f"{parts} (of {len(scores)}), total LLM latency {total_ms:.0f} ms, cost: not configured"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        settings = Settings()
    except ValidationError as exc:
        print(f"Cannot start: fix the settings in .env ({exc.error_count()} error(s))")
        return 2
    if settings.llm_provider != "gemini":
        print("LLM_PROVIDER is not 'gemini': this eval makes live calls. Set it in .env.")
        return 2
    try:
        llm = GeminiProvider(
            settings.llm_api_key, settings.llm_model, thinking_level=settings.llm_thinking_level
        )
    except LLMError as exc:
        print(f"Cannot start: {exc}")
        return 2
    secret = settings.llm_api_key.get_secret_value()

    journey = load_journey(PACK)
    messages = load_messages(PACK, journey)
    cases = json.loads((NOTICES / "expected.json").read_text(encoding="utf-8"))["cases"]
    print(f"Notice reader eval: {settings.llm_model}, thinking {settings.llm_thinking_level}\n")

    scores: list[Score] = []
    total_ms = 0.0
    for case in cases:
        decision = evaluate(case["facts"], journey)
        assert isinstance(decision, Decision), case["notice"]
        text = (NOTICES / case["notice"]).read_text(encoding="utf-8")
        result, calls = run_case(partial(read_notice, text, decision, llm, messages, "en"))
        total_ms += sum(call.latency_ms for call in calls)
        scored = score(case, result)
        scores.append(scored)
        print("\n".join(report_lines(case["notice"], result, scored, calls, secret)))
    print(f"\n{summary_line(scores, total_ms)}")
    return 0 if all(s.outcome != "FAIL" for s in scores) else 1


if __name__ == "__main__":
    sys.exit(main())
