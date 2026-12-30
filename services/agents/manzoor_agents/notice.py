"""Deterministic REG-03 notice checker. No LLM.

Input: the officer's demands, each already tied to a kind and (for documents) a requirement id,
and the engine's Decision for this applicant. Output: one Verdict per demand, in order, from
the Decision's statuses and explanation keys only (CBIC Instruction 03/2025, paras 6A, 8(v),
8(vi)), plus two fixed lines on the reply deadline (8(vii)) and no reply (8(viii)).

render_notice() fills in the texts from messages.yaml (notice section) in one language. Text
quoted from the notice is data: it is shown, never interpreted.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from manzoor_agents.intake import LANGUAGES, Finished
from manzoor_rules import (
    NOTICE_FIXED,
    Decision,
    Messages,
    RequirementResult,
    Status,
    applicant_cite,
)

UNLISTED = "unlisted"
FIXED_LINES = tuple(NOTICE_FIXED)  # reply_in_reg04 (8(vii)), no_reply_may_reject (8(viii))


class DemandKind(StrEnum):
    DOCUMENT = "document"
    GROUND_A_ILLEGIBLE = "ground_a_illegible"
    GROUND_B_ADDRESS_MISMATCH = "ground_b_address_mismatch"
    GROUND_C_ADDRESS_VAGUE = "ground_c_address_vague"
    GROUND_D_GSTIN_CANCELLED = "ground_d_gstin_cancelled"
    UNCLEAR = "unclear"


_GROUNDS = {
    DemandKind.GROUND_A_ILLEGIBLE: "a",
    DemandKind.GROUND_B_ADDRESS_MISMATCH: "b",
    DemandKind.GROUND_C_ADDRESS_VAGUE: "c",
    DemandKind.GROUND_D_GSTIN_CANCELLED: "d",
}


class VerdictKind(StrEnum):
    ALLOWED_GROUND = "ALLOWED_GROUND"
    LISTED_DOCUMENT = "LISTED_DOCUMENT"
    SHOULD_NOT_BE_SOUGHT = "SHOULD_NOT_BE_SOUGHT"
    QUERY_SHOULD_NOT_BE_RAISED = "QUERY_SHOULD_NOT_BE_RAISED"
    NOT_ON_THEIR_PATH = "NOT_ON_THEIR_PATH"
    UNLISTED_DOCUMENT = "UNLISTED_DOCUMENT"
    NEEDS_CA = "NEEDS_CA"


class NoticeError(ValueError):
    """A demand is malformed or names an unknown requirement."""


class NoticeRefused(ValueError):
    """The pathway is not decided yet: document demands cannot be checked."""


@dataclass(frozen=True)
class Demand:
    """One thing the notice asks for. quote: the exact words from the notice.
    requirement: required for kind "document" (a requirement id, or "unlisted"); optional
    otherwise, and never "unlisted"."""

    quote: str
    kind: DemandKind
    requirement: str | None = None

    def __post_init__(self) -> None:
        try:
            object.__setattr__(self, "kind", DemandKind(self.kind))
        except ValueError:
            allowed = ", ".join(k.value for k in DemandKind)
            raise NoticeError(f"demand kind must be one of {allowed}, not {self.kind!r}") from None
        if not self.quote.strip():
            raise NoticeError("demand quote must be the exact, non-empty text from the notice")
        if self.kind is DemandKind.DOCUMENT and not self.requirement:
            raise NoticeError(f"document demand {self.quote!r} needs a requirement id")
        if self.kind is not DemandKind.DOCUMENT and self.requirement == UNLISTED:
            raise NoticeError(f"'{UNLISTED}' is only for document demands, not {self.kind}")


@dataclass(frozen=True)
class Verdict:
    demand: Demand
    kind: VerdictKind
    text_key: str  # key in messages.yaml notice.verdicts
    requirement: RequirementResult | None  # the Decision's row for demand.requirement, if any


@dataclass(frozen=True)
class NoticeReport:
    verdicts: tuple[Verdict, ...]  # one per demand, in the notice's order
    fixed: tuple[str, ...] = FIXED_LINES  # keys in messages.yaml notice.fixed, always shown


def check_notice(demands: Iterable[Demand], decision: Decision | Finished | object) -> NoticeReport:
    """One verdict per demand, decided only from the Decision. Refuses anything but a Decision
    (or a Finished intake result holding one)."""
    if isinstance(decision, Finished):
        decision = decision.result
    if not isinstance(decision, Decision):
        kind = getattr(decision, "kind", type(decision).__name__)
        raise NoticeRefused(
            f"the pathway must be decided before a notice can be checked (got {kind})"
        )
    rows = {row.requirement_id: row for row in decision.requirements}
    return NoticeReport(tuple(_verdict(demand, rows) for demand in demands))


def _verdict(demand: Demand, rows: dict[str, RequirementResult]) -> Verdict:
    row = None
    if demand.requirement not in (None, UNLISTED):
        row = rows.get(demand.requirement)
        if row is None:
            raise NoticeError(f"unknown requirement {demand.requirement!r} in demand")
    if demand.kind in _GROUNDS:
        key = f"allowed_ground_{_GROUNDS[demand.kind]}"
        return Verdict(demand, VerdictKind.ALLOWED_GROUND, key, row)
    if demand.kind is DemandKind.UNCLEAR:
        return Verdict(demand, VerdictKind.NEEDS_CA, "needs_ca", row)
    if row is None:  # document demand, requirement "unlisted"
        return Verdict(demand, VerdictKind.UNLISTED_DOCUMENT, "unlisted_document", None)
    kind = _document_verdict(row)
    return Verdict(demand, kind, kind.value.lower(), row)  # e.g. "listed_document"


def _document_verdict(row: RequirementResult) -> VerdictKind:
    if row.status is Status.CONFIRMED:
        return VerdictKind.LISTED_DOCUMENT
    if row.status is Status.INAPPLICABLE:
        key = row.explanation_key or ""
        if key.endswith(".should_not_be_sought"):
            return VerdictKind.SHOULD_NOT_BE_SOUGHT
        if key.endswith(".query_should_not_be_raised"):
            return VerdictKind.QUERY_SHOULD_NOT_BE_RAISED
        return VerdictKind.NOT_ON_THEIR_PATH
    return VerdictKind.NEEDS_CA  # UNRESOLVED, or CONDITIONAL: a CA decides


# ---- texts ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class RenderedLine:
    key: str
    text: str
    cites: tuple[str, ...]


@dataclass(frozen=True)
class RenderedVerdict:
    verdict: Verdict
    text: str
    cites: tuple[str, ...]  # requirement's own clause first (if any), then the entry's cite


@dataclass(frozen=True)
class RenderedNotice:
    verdicts: tuple[RenderedVerdict, ...]
    fixed: tuple[RenderedLine, ...]


def render_notice(report: NoticeReport, messages: Messages, lang: str = "hi") -> RenderedNotice:
    """Fill in each verdict's text and cites from messages.yaml, in one language."""
    if lang not in LANGUAGES:
        raise ValueError(f"lang must be one of {', '.join(LANGUAGES)}")
    notice = messages.notice
    rendered = []
    for verdict in report.verdicts:
        entry = notice.verdicts[verdict.text_key]
        text = getattr(entry.text, lang)
        row = verdict.requirement
        if row is not None:  # {document}: our plain name; replaced before {quote} (data)
            text = text.replace("{document}", getattr(notice.documents[row.requirement_id], lang))
        text = text.replace("{quote}", verdict.demand.quote)
        rendered.append(RenderedVerdict(verdict, text, _cites(verdict, entry.cite, messages)))
    fixed = tuple(
        RenderedLine(key, getattr(notice.fixed[key].text, lang), (notice.fixed[key].cite,))
        for key in report.fixed
    )
    return RenderedNotice(tuple(rendered), fixed)


def _cites(verdict: Verdict, entry_cite: str | None, messages: Messages) -> tuple[str, ...]:
    cites: list[str] = []
    row = verdict.requirement
    uses_requirement = verdict.kind in (
        VerdictKind.LISTED_DOCUMENT,
        VerdictKind.SHOULD_NOT_BE_SOUGHT,
        VerdictKind.QUERY_SHOULD_NOT_BE_RAISED,
        VerdictKind.NOT_ON_THEIR_PATH,
        VerdictKind.NEEDS_CA,
    )
    cite = applicant_cite(row, messages) if uses_requirement and row is not None else None
    if cite is not None:
        cites.append(cite)
    if entry_cite is not None:
        cites.append(entry_cite)
    return tuple(cites)
