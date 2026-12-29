"""Pre-flight check, "Officer ki nazar se" (Step 16). Deterministic: no LLM.

Before the applicant applies, it shows his own file as an officer would see it, from the
engine's Decision and the stored document-check results only:

- WILL_LIKELY_BE_ASKED: a required upload not uploaded yet, or a document check that said FIX;
- MAY_BE_ASKED: a document check that said CHECK;
- SHOULD_NOT_BE_ASKED: documents this path does not need that CBIC's instruction says should
  not be sought (or no query raised for), decided by the REG-03 notice checker itself
  (check_notice) so the two can never disagree, each with the REG-04 reply paragraph from the
  reply builder (draft_reply). At most MAX_SHOULD_NOT_BE_ASKED: rules with a
  preflight_priority first (lowest first), then rulebook order. That mark is our display
  choice, not a CBIC statement;
- ASK_CA: uploads the document check does not cover, document checks that said ASK_CA, and the
  Decision's UNRESOLVED / CONDITIONAL items.

Every item carries a cite. An item's text is a messages.yaml text, named by text_key
("<group>.<key>": preflight.*, explanations.*, documents.tips.* or documents.verdicts.*); it
never contains a name. Nothing is logged here.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

from manzoor_agents.intake import LANGUAGES, Finished
from manzoor_agents.notice import (
    Demand,
    DemandKind,
    NoticeReport,
    VerdictKind,
    check_notice,
    render_notice,
)
from manzoor_agents.reply import draft_reply
from manzoor_rules import (
    PREFLIGHT_KINDS,
    Decision,
    DocumentRule,
    Messages,
    RequirementResult,
    Status,
)

MAX_SHOULD_NOT_BE_ASKED = 3
LEGIBILITY = "not_legible"  # cited to para 8(v)(a), the ground for a legible copy
_LEGIBILITY_CITE = "allowed_ground_a"  # messages.yaml notice.verdicts: its cite is 8(v)(a)
_NOT_TO_BE_ASKED = (VerdictKind.SHOULD_NOT_BE_SOUGHT, VerdictKind.QUERY_SHOULD_NOT_BE_RAISED)


class PreflightKind(StrEnum):
    WILL_LIKELY_BE_ASKED = "WILL_LIKELY_BE_ASKED"
    MAY_BE_ASKED = "MAY_BE_ASKED"
    SHOULD_NOT_BE_ASKED = "SHOULD_NOT_BE_ASKED"
    ASK_CA = "ASK_CA"


assert tuple(PreflightKind) == PREFLIGHT_KINDS  # one list of kinds, in display order


class PreflightRefused(ValueError):
    """The pathway is not decided yet (or is a Conflict): there is no file to look at."""


class CheckState(Protocol):
    """What is kept of one document check: its verdict and (code, whose) findings."""

    verdict: str
    findings: tuple[tuple[str, str | None], ...]


@dataclass(frozen=True)
class PreflightPack:
    messages: Messages
    documents: Mapping[str, DocumentRule]  # documents.yaml: the uploads the check covers
    priorities: Mapping[str, int] = field(default_factory=dict)  # Journey.preflight_priorities


@dataclass(frozen=True)
class ReplyParagraph:
    """The REG-04 letter paragraph for this demand, in English, without its item number."""

    text: str
    cites: tuple[str, ...]


@dataclass(frozen=True)
class PreflightItem:
    kind: PreflightKind
    item_id: str  # the requirement id
    finding_codes: tuple[str, ...]  # the document check's finding codes, if one was run
    text_key: str  # "<group>.<key>" of a messages.yaml text (see item_text)
    cite: str | None  # None only for a requirement no rule matched: nothing to cite
    reply: ReplyParagraph | None = None  # SHOULD_NOT_BE_ASKED only


def preflight(
    decision: Decision | Finished | object,
    document_checks: Mapping[str, CheckState],
    pack: PreflightPack,
) -> list[PreflightItem]:
    """The pre-flight items, grouped by kind in PREFLIGHT_KINDS order, each group in rulebook
    order. Refuses anything but a Decision (or a Finished intake result holding one)."""
    if isinstance(decision, Finished):
        decision = decision.result
    if not isinstance(decision, Decision):
        kind = getattr(decision, "kind", type(decision).__name__)
        raise PreflightRefused(f"the pathway must be decided first (got {kind})")
    groups: dict[PreflightKind, list[PreflightItem]] = {kind: [] for kind in PreflightKind}
    for row in decision.requirements:
        item = _item(row, document_checks.get(row.requirement_id), pack)
        if item is not None:
            groups[item.kind].append(item)
    groups[PreflightKind.SHOULD_NOT_BE_ASKED] = _not_to_be_asked(decision, pack)
    return [item for kind in PreflightKind for item in groups[kind]]


def _item(
    row: RequirementResult, record: CheckState | None, pack: PreflightPack
) -> PreflightItem | None:
    requirement = row.requirement_id
    cite = _requirement_cite(row, pack.messages)
    if row.status in (Status.UNRESOLVED, Status.CONDITIONAL):  # CBIC does not settle it
        key = f"explanations.{row.explanation_key}" if row.explanation_key else _ASK_CA_TEXT
        return PreflightItem(PreflightKind.ASK_CA, requirement, (), key, cite)
    if row.status is not Status.CONFIRMED:
        return None  # not needed here: the notice checker's view of these comes separately
    rule = pack.documents.get(requirement)
    if rule is None:  # the document check does not cover it
        return PreflightItem(PreflightKind.ASK_CA, requirement, (), _NOT_CHECKED, cite)
    if record is None:
        return PreflightItem(
            PreflightKind.WILL_LIKELY_BE_ASKED, requirement, (), "preflight.missing", cite
        )
    codes = tuple(code for code, _ in record.findings)
    if record.verdict == "FIX":
        legible = pack.messages.notice.verdicts[_LEGIBILITY_CITE].cite
        fix_cite = legible if LEGIBILITY in codes else rule.cite
        return PreflightItem(
            PreflightKind.WILL_LIKELY_BE_ASKED, requirement, codes, "preflight.fix", fix_cite
        )
    if record.verdict == "CHECK":
        return PreflightItem(
            PreflightKind.MAY_BE_ASKED, requirement, codes, "preflight.check", rule.cite
        )
    if record.verdict == "ASK_CA":
        return PreflightItem(PreflightKind.ASK_CA, requirement, codes, _ASK_CA_TEXT, rule.cite)
    return None  # OK: nothing an officer would ask about


def _priority(row: RequirementResult | None, priorities: Mapping[str, int]) -> tuple[bool, int]:
    """Sort key: marked rules first, lowest mark first; unmarked ones after, all equal."""
    mark = priorities.get(row.rule_id or "") if row is not None else None
    return (mark is None, mark or 0)


_NOT_CHECKED = "documents.tips.not_checked"
_ASK_CA_TEXT = "documents.verdicts.ASK_CA"


def _requirement_cite(row: RequirementResult, messages: Messages) -> str | None:
    if row.explanation_key is None:
        return None
    return messages.explanations[row.explanation_key].cite


def _not_to_be_asked(decision: Decision, pack: PreflightPack) -> list[PreflightItem]:
    """What the notice checker says should not be sought (or no query raised for) on this
    path: one document demand per INAPPLICABLE requirement, checked by check_notice, its cite
    exactly the one render_notice gives, its reply paragraph exactly draft_reply's. Marked
    rules (preflight_priority, lowest first) come first; the sort is stable, so the rest keep
    rulebook order."""
    messages = pack.messages
    rows = [row for row in decision.requirements if row.status is Status.INAPPLICABLE]
    demands = [
        Demand(
            messages.notice.documents[row.requirement_id].en,
            DemandKind.DOCUMENT,
            row.requirement_id,
        )
        for row in rows
    ]
    report = check_notice(demands, decision)
    kept = sorted(
        (v for v in report.verdicts if v.kind in _NOT_TO_BE_ASKED),
        key=lambda v: _priority(v.requirement, pack.priorities),
    )[:MAX_SHOULD_NOT_BE_ASKED]
    rendered = render_notice(
        NoticeReport(tuple(kept)), messages, "en"
    )  # cites: the same in any lang
    items = []
    for verdict, shown in zip(kept, rendered.verdicts, strict=True):
        row = verdict.requirement
        assert row is not None and row.explanation_key is not None  # INAPPLICABLE via a rule
        (cite,) = shown.cites  # the requirement's own clause; these verdicts add no other
        items.append(
            PreflightItem(
                PreflightKind.SHOULD_NOT_BE_ASKED,
                row.requirement_id,
                (),
                f"explanations.{row.explanation_key}",
                cite,
                _reply_paragraph(NoticeReport((verdict,)), decision, messages),
            )
        )
    return items


def _reply_paragraph(
    report: NoticeReport, decision: Decision, messages: Messages
) -> ReplyParagraph:
    draft = draft_reply(report, decision, messages, "en")
    (line,) = [line for line in draft.letter_lines if line.item is not None]
    return ReplyParagraph(line.text.removeprefix(f"Item {line.item}: "), line.cites)


# ---- texts ---------------------------------------------------------------------------------


def item_text(item: PreflightItem, messages: Messages, lang: str) -> str:
    """The item's messages.yaml text in lang."""
    if lang not in LANGUAGES:
        raise ValueError(f"lang must be one of {', '.join(LANGUAGES)}")
    group, _, key = item.text_key.partition(".")
    if group == "preflight":
        return getattr(messages.preflight[key], lang)
    if group == "explanations":
        return getattr(messages.explanations[key].text, lang)
    assert group == "documents"
    section, _, name = key.partition(".")
    return getattr(getattr(messages.documents, section)[name], lang)


def summary(items: Sequence[PreflightItem], messages: Messages, lang: str) -> str:
    """Counts only, one line per kind of answer: what the officer could ask about (WILL and
    MAY), what should not be asked, what to take to a CA. Never a score."""
    if lang not in LANGUAGES:
        raise ValueError(f"lang must be one of {', '.join(LANGUAGES)}")
    kinds = [item.kind for item in items]
    asked = kinds.count(PreflightKind.WILL_LIKELY_BE_ASKED) + kinds.count(
        PreflightKind.MAY_BE_ASKED
    )
    counts = (
        ("summary_asked", asked),
        ("summary_not_asked", kinds.count(PreflightKind.SHOULD_NOT_BE_ASKED)),
        ("summary_ca", kinds.count(PreflightKind.ASK_CA)),
    )
    lines = [getattr(messages.preflight[key], lang).format(n=n) for key, n in counts if n]
    return "\n".join(lines) or getattr(messages.preflight["summary_none"], lang)
