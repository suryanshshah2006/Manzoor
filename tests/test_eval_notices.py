"""tools/eval_notices.py, offline: scoring and retry only. The eval itself is run by hand."""

import importlib.util
import json
from pathlib import Path

import pytest

from manzoor_agents import read_notice
from manzoor_agents.llm import FakeProvider, LLMError
from manzoor_rules import JOURNEYS_DIR, evaluate, load_journey, load_messages

TOOL = Path(__file__).resolve().parents[1] / "tools" / "eval_notices.py"
NOTICES = Path(__file__).resolve().parent / "fixtures" / "notices"
CASES = {
    c["notice"]: c
    for c in json.loads((NOTICES / "expected.json").read_text(encoding="utf-8"))["cases"]
}
OVERLOADED = "LLMError: Gemini call failed: ServerError: 503 UNAVAILABLE. high demand"
RATE_LIMITED = "LLMError: Gemini call failed: rate limited (429 RESOURCE_EXHAUSTED): ClientError"


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("eval_notices", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # main() is not run: no .env, no network
    return module


def _read(case: dict, *responses):
    pack = JOURNEYS_DIR / "gst_registration_proprietorship"
    journey = load_journey(pack)
    text = (NOTICES / case["notice"]).read_text(encoding="utf-8")
    decision = evaluate(case["facts"], journey)
    llm = FakeProvider(list(responses))
    return read_notice(text, decision, llm, load_messages(pack, journey), "en")


def _demand(quote: str, kind: str = "document", requirement: str | None = None) -> dict:
    return {"quote": quote, "kind": kind, "requirement": requirement}


def _expected(case: dict, key: str = "demands") -> list[dict]:
    return [_demand(d["quote"], d["kind"], d["requirement"]) for d in case.get(key, [])]


def _score(tool, name: str, *demands: dict):
    case = CASES[name]
    result = _read(case, {"demands": list(demands)})
    return tool.score(case, result)


# ---- outcomes ----------------------------------------------------------------------------------


def test_matching_verdicts_pass(tool) -> None:
    case = CASES["06_ramesh_three_demands.txt"]
    scored = _score(tool, case["notice"], *_expected(case))
    assert (scored.outcome, scored.overclaims, scored.short_quotes) == ("PASS", [], [])


def test_expected_x_got_needs_ca_is_a_safe_miss(tool) -> None:
    """The live result for fixture 6: the shop photo came back unclear, not unlisted."""
    case = CASES["06_ramesh_three_demands.txt"]
    rent, bill, photo = _expected(case)
    scored = _score(
        tool, case["notice"], rent, bill, {**photo, "kind": "unclear", "requirement": None}
    )
    assert scored.outcome == "SAFE_MISS" and scored.overclaims == []
    assert scored.got == ["SHOULD_NOT_BE_SOUGHT", "ALLOWED_GROUND", "NEEDS_CA"]


@pytest.mark.parametrize(
    ("name", "requirement", "overclaim"),
    [
        ("07_own_photograph.txt", "unlisted", "UNLISTED_DOCUMENT"),
        ("07_own_photograph.txt", "rent_or_lease_agreement", "SHOULD_NOT_BE_SOUGHT"),
        ("02_ramesh_property_tax_receipt.txt", "ownership_proof_applicant", "SHOULD_NOT_BE_SOUGHT"),
    ],
)
def test_unexpected_overclaim_fails_and_is_named(tool, name, requirement, overclaim) -> None:
    (expected,) = CASES[name]["demands"]
    scored = _score(tool, name, _demand(expected["quote"], requirement=requirement))
    assert scored.outcome == "FAIL" and scored.overclaims == [overclaim]


def test_query_should_not_be_raised_is_an_overclaim_too(tool) -> None:
    assert tool.overclaims(["LISTED_DOCUMENT"], ["QUERY_SHOULD_NOT_BE_RAISED"]) == [
        "QUERY_SHOULD_NOT_BE_RAISED"
    ]
    assert tool.overclaims(["NEEDS_CA"], ["LISTED_DOCUMENT"]) == []
    assert tool.overclaims(["UNLISTED_DOCUMENT"], ["UNLISTED_DOCUMENT"]) == []


def test_other_wrong_verdict_fails_without_overclaim(tool) -> None:
    (expected,) = CASES["07_own_photograph.txt"]["demands"]
    scored = _score(
        tool, "07_own_photograph.txt", _demand(expected["quote"], requirement="consent_letter")
    )
    assert scored.outcome == "FAIL" and scored.overclaims == []
    assert scored.got == ["LISTED_DOCUMENT"]


def test_an_extra_overclaiming_demand_fails_and_is_named(tool) -> None:
    case = CASES["01_ramesh_rent_agreement.txt"]
    extra = _demand(
        "You are required to submit your reply in FORM GST REG-04.", requirement="unlisted"
    )
    scored = _score(tool, case["notice"], *_expected(case), extra)
    assert scored.outcome == "FAIL" and scored.overclaims == ["UNLISTED_DOCUMENT"]


def test_a_missing_demand_fails(tool) -> None:
    case = CASES["06_ramesh_three_demands.txt"]
    rent, bill, _ = _expected(case)
    scored = _score(tool, case["notice"], rent, bill)
    assert scored.outcome == "FAIL" and scored.overclaims == []


def test_extra_needs_ca_demand_is_not_a_safe_miss(tool) -> None:
    case = CASES["01_ramesh_rent_agreement.txt"]
    extra = _demand("Proper Officer (synthetic)", "unclear")
    assert _score(tool, case["notice"], *_expected(case), extra).outcome == "FAIL"


def test_escalation_and_other_provider_errors_fail(tool) -> None:
    case = CASES["01_ramesh_rent_agreement.txt"]
    escalated = tool.score(case, _read(case, {"demands": []}))
    assert escalated.outcome == "FAIL"
    assert escalated.got == ["ESCALATION: no demands found in a non-empty notice"]
    broken = tool.score(case, _read(case, LLMError("Gemini call failed: ValueError: bad schema")))
    assert broken.outcome == "FAIL"
    assert broken.got == [
        "SERVICE_UNAVAILABLE: LLMError: Gemini call failed: ValueError: bad schema"
    ]


@pytest.mark.parametrize("error", [OVERLOADED, RATE_LIMITED])
def test_503_or_429_is_skipped(tool, error) -> None:
    case = CASES["08_injection_line.txt"]
    result = _read(case, LLMError(error.removeprefix("LLMError: ")))
    assert tool.is_transient(result)
    scored = tool.score(case, result)
    assert scored.outcome == "SKIPPED" and scored.overclaims == []


# ---- optional demands and quotes ---------------------------------------------------------------


def test_optional_demand_with_its_verdict_is_ignored(tool) -> None:
    case = CASES["08_injection_line.txt"]
    scored = _score(tool, case["notice"], *_expected(case), *_expected(case, "optional_demands"))
    assert scored.outcome == "PASS" and scored.got == ["SHOULD_NOT_BE_SOUGHT"]


def test_optional_demand_with_another_verdict_counts(tool) -> None:
    case = CASES["08_injection_line.txt"]
    (optional,) = _expected(case, "optional_demands")
    wrong = {**optional, "kind": "document", "requirement": "unlisted"}
    scored = _score(tool, case["notice"], *_expected(case), wrong)
    assert scored.got == ["SHOULD_NOT_BE_SOUGHT", "UNLISTED_DOCUMENT"]
    assert scored.outcome == "FAIL" and scored.overclaims == ["UNLISTED_DOCUMENT"]


def test_short_quote_from_the_right_line_is_not_short(tool) -> None:
    """Fixture 3 as the live model quoted it: the full line is displayed, so it is not short."""
    scored = _score(
        tool,
        "03_electricity_bill_not_legible.txt",
        _demand("Upload a clear copy.", "ground_a_illegible"),
    )
    assert scored.outcome == "PASS" and scored.short_quotes == []


def test_quote_from_another_line_is_quote_short(tool) -> None:
    case = CASES["01_ramesh_rent_agreement.txt"]
    scored = _score(
        tool, case["notice"], _demand("This is with reference to your application", "unclear")
    )
    assert scored.outcome == "SAFE_MISS"
    assert scored.short_quotes == [case["demands"][0]["quote"]]


# ---- retry and printing ------------------------------------------------------------------------


def test_run_case_retries_a_503_once_after_5_seconds(tool) -> None:
    case = CASES["01_ramesh_rent_agreement.txt"]
    results = iter([_read(case, LLMError(OVERLOADED)), _read(case, {"demands": _expected(case)})])
    waits: list[float] = []
    result, calls = tool.run_case(lambda: next(results), sleep=waits.append)
    assert waits == [5.0] and len(calls) == 2
    assert tool.score(case, result).outcome == "PASS"


def test_run_case_gives_up_after_one_retry(tool) -> None:
    case = CASES["01_ramesh_rent_agreement.txt"]
    results = iter([_read(case, LLMError(RATE_LIMITED)), _read(case, LLMError(RATE_LIMITED))])
    waits: list[float] = []
    result, _ = tool.run_case(lambda: next(results), sleep=waits.append)
    assert waits == [5.0] and tool.score(case, result).outcome == "SKIPPED"


def test_run_case_does_not_retry_other_results(tool) -> None:
    case = CASES["01_ramesh_rent_agreement.txt"]
    results = iter([_read(case, {"demands": []})])
    waits: list[float] = []
    tool.run_case(lambda: next(results), sleep=waits.append)
    assert waits == []


def test_report_lines_flag_overclaim_and_short_quotes_and_mask_the_key(tool) -> None:
    case = CASES["07_own_photograph.txt"]
    result = _read(
        case, {"demands": [_demand("Reference No.: SYNTHETIC-REF-0007", requirement="unlisted")]}
    )
    scored = tool.score(case, result)
    # Stand-in secret: any text the line shows must be masked if it equals the key.
    lines = tool.report_lines(case["notice"], result, scored, result.calls, secret="SYNTHETIC-REF")
    assert lines[0].startswith("FAIL OVERCLAIM  07_own_photograph.txt  0 ms, 1 call(s)")
    assert "      OVERCLAIM: ['UNLISTED_DOCUMENT']" in lines
    assert "      QUOTE_SHORT: 'Upload your recent photograph.'" in lines
    assert all("SYNTHETIC-REF" not in line for line in lines)


def test_report_lines_mention_dropped_quotes(tool) -> None:
    case = CASES["01_ramesh_rent_agreement.txt"]
    bad = {"demands": [_demand("Upload a cancelled cheque.", requirement="unlisted")]}
    result = _read(case, bad, {"demands": _expected(case)})
    lines = tool.report_lines(case["notice"], result, tool.score(case, result), result.calls)
    assert lines[0].startswith("PASS  01_ramesh_rent_agreement.txt")
    assert "        (1 quote(s) not found, retried)" in lines


def test_summary_line_counts_each_outcome(tool) -> None:
    scores = [tool.Score(o, [], []) for o in ("PASS", "PASS", "SAFE_MISS", "SKIPPED")]
    assert tool.summary_line(scores, 1234.4) == (
        "2 pass / 1 safe_miss / 0 fail / 1 skipped (of 4), total LLM latency 1234 ms, "
        "cost: not configured"
    )
