"""The CA handoff brief (Step 18). Deterministic: no LLM call, nothing written or logged.

build_handoff(case, pack) turns what the session holds into a brief, in English, for the
applicant's CA. The applicant opens, prints or copies it and sends it himself; nothing here
sends anything. At the top: the decided pathway in plain English (messages.yaml
handoff.pathways), its paragraph, and the required documents. Sections, in order:

a. open_items: why this came to the CA. Each item carries the exact paragraph and its verbatim
   text (clauses.yaml, generated from docs/sources.md), so the CA reads the actual clause.
   An UNRESOLVED rule with an unresolved_reason adds our one-line reading, labelled as ours
   (READING_LABEL), and quotes every clause the reason lists.
b. facts: each intake fact as he gave it, in plain English, and his own words: the evidence
   quote of each accepted answer, which the session keeps in memory only (and, for a
   two-unclear-answers escalation, the answers that could not be read); else "not recorded".
   The short .txt summary never has them.
c. documents: each required upload, uploaded or not, its verdict and findings in plain English.
   Never the file, and nothing read from it.
d. preflight, notice and reply: the pre-flight groups if it was run, the notice verdicts if a
   notice was checked (never the notice's text), and the REG-04 draft if one was made.
e. footer: what this is and is not, and the session date.

Names (the applicant's and the owner's) are included only if he typed them, labelled so. There
are no PAN, Aadhaar, GSTIN or phone fields anywhere in the session, and none are added here.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any, Protocol

from manzoor_agents.documents import DocumentNames, render_findings
from manzoor_agents.intake import Asked, Escalation, Finished
from manzoor_agents.notice import NoticeReport, VerdictKind
from manzoor_agents.preflight import PreflightPack, PreflightRefused, item_text, preflight
from manzoor_agents.reply import ReplyDraft, item_number
from manzoor_agents.whatif import value_key
from manzoor_rules import (
    DOCUMENT_DETAILS,
    Clauses,
    Conflict,
    Decision,
    DocumentRule,
    Journey,
    Messages,
    RequirementResult,
    Status,
)
from manzoor_rules.conditions import leaves

# An unclear notice demand, or a notice that could not be read: the only grounds an officer
# may raise a REG-03 query on.
QUERY_GROUNDS_CLAUSE = "Para 8(v)"

FOOTER = (
    "Prepared by Manzoor from the applicant's own answers. Not legal advice. "
    "Nothing has been submitted. Session date: {date}."
)
NOT_RECORDED = "not recorded"
READING_LABEL = "Manzoor's reading, not CBIC's words"
UNCLEAR_FOR_PATH = "CBIC unclear for this path"  # the short summary's word for such an item
_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

# Plain English for the CA: codes are never shown alone.
VERDICTS = {
    "OK": "No problem seen by the check",
    "FIX": "Needs a fix",
    "CHECK": "One thing to check",
    "ASK_CA": "Better shown to a CA",
}
DEMANDS = {
    "document": "Asks for a document",
    "ground_a_illegible": "Says a document is incomplete or not legible",
    "ground_b_address_mismatch": "Says the address does not match the document",
    "ground_c_address_vague": "Says the address is incomplete or vague",
    "ground_d_gstin_cancelled": "Asks about a cancelled or suspended GSTIN linked to the PAN",
    "unclear": "Could not be matched to any listed ground or document",
}
NOTICE_VERDICTS = {
    VerdictKind.ALLOWED_GROUND: "An allowed ground for a query",
    VerdictKind.LISTED_DOCUMENT: "A document on the applicant's list",
    VerdictKind.SHOULD_NOT_BE_SOUGHT: "The instruction says this should not be sought",
    VerdictKind.QUERY_SHOULD_NOT_BE_RAISED: "The instruction says this query should not be raised",
    VerdictKind.NOT_ON_THEIR_PATH: "Not a document of the applicant's pathway",
    VerdictKind.UNLISTED_DOCUMENT: "A document not in the list",
    VerdictKind.NEEDS_CA: "Needs a CA",
}
NAME_LABELS = {"applicant_name": "Applicant's name", "owner_name": "Premises owner's name"}
NAMES_NOTE = "as typed by the applicant, not checked against any record"


class HandoffRefused(ValueError):
    """Nothing to hand over yet: the questions are still being asked."""


@dataclass(frozen=True)
class NoticeLine:
    """One checked demand, without the notice's words: its item number, kind and verdict."""

    item: str
    demand: str  # a DemandKind value
    verdict: VerdictKind
    requirement: str | None  # a requirement id of the journey, if the demand names one


@dataclass(frozen=True)
class NoticeRecord:
    """What the session keeps of a checked notice: the verdicts (never the notice's text) and
    the English REG-04 draft, which is built from messages.yaml only. escalated: the notice
    could not be read safely, so there are no verdicts."""

    escalated: bool
    lines: tuple[NoticeLine, ...] = ()
    letter: str | None = None
    open_items: tuple[tuple[str, bool], ...] = ()  # (what to fill in, English; needs a CA)


def notice_record(report: NoticeReport, draft: ReplyDraft) -> NoticeRecord:
    """The record of a read notice. draft: the reply drafted in English for this report."""
    lines = tuple(
        NoticeLine(
            item_number(verdict.demand.quote, position),
            verdict.demand.kind.value,
            verdict.kind,
            verdict.requirement.requirement_id if verdict.requirement is not None else None,
        )
        for position, verdict in enumerate(report.verdicts, start=1)
    )
    items = tuple((item.text, item.needs_ca) for item in draft.open_items)
    return NoticeRecord(False, lines, draft.letter, items)


class CaseFile(Protocol):
    """What build_handoff reads from a session."""

    turn: Asked | Finished | Escalation
    names: DocumentNames
    checks: Mapping[str, Any]  # requirement id -> a record with .verdict and .findings
    preflight_run: bool
    notice: NoticeRecord | None
    started: date


@dataclass(frozen=True)
class HandoffPack:
    journey: Journey
    messages: Messages
    documents: Mapping[str, DocumentRule]
    clauses: Clauses


@dataclass(frozen=True)
class Quote:
    clause: str  # "Para 6A(iii)"
    text: str  # its words, verbatim


@dataclass(frozen=True)
class OpenItem:
    title: str
    detail: str
    quotes: tuple[Quote, ...]  # empty only for a requirement no rule matched: nothing to cite
    reading: str | None = None  # our reading of the quotes (READING_LABEL), never CBIC's words
    short_title: str | None = None  # the short summary's title, where it differs from title


@dataclass(frozen=True)
class FactLine:
    question: str
    answer: str
    words: str | None  # his own words, if the session kept them


@dataclass(frozen=True)
class DocumentLine:
    name: str
    status: str
    verdict: str | None
    findings: tuple[str, ...]


@dataclass(frozen=True)
class Group:
    heading: str
    lines: tuple[str, ...]


@dataclass(frozen=True)
class Handoff:
    outcome: str
    pathway: tuple[Quote, ...]  # (clause, the pathway it sets in plain English); empty: none
    required: tuple[str, ...]  # the required documents of the pathway
    names: tuple[tuple[str, str], ...]  # (label, name as typed)
    open_items: tuple[OpenItem, ...]
    facts: tuple[FactLine, ...]
    documents: tuple[DocumentLine, ...]
    preflight: tuple[Group, ...] | None  # None: not run
    notice: tuple[str, ...] | None  # None: no notice checked
    reply: tuple[str, ...] | None  # the REG-04 draft letter, then what to fill in
    source: str
    footer: str
    session_date: str  # "30 Dec 2026"
    counts: Mapping[str, int]  # document status counts, for the short summary


def build_handoff(case: CaseFile, pack: HandoffPack) -> Handoff:
    """The brief for this case. Raises HandoffRefused while a question is still open."""
    turn = case.turn
    if isinstance(turn, Asked):
        raise HandoffRefused("the questions have not been answered yet")
    builder = _Builder(case, pack)
    return builder.build()


def session_date(day: date) -> str:
    return f"{day.day} {_MONTHS[day.month - 1]} {day.year}"


class _Builder:
    def __init__(self, case: CaseFile, pack: HandoffPack) -> None:
        self.case = case
        self.pack = pack
        self.messages = pack.messages
        self.rules = {rule.id: rule for rule in pack.journey.rules}

    def build(self) -> Handoff:
        case, turn = self.case, self.case.turn
        decision = turn.result if isinstance(turn, Finished) else None
        documents = self._documents(decision) if isinstance(decision, Decision) else ()
        counts: dict[str, int] = {}
        for line in documents:
            counts[line.status] = counts.get(line.status, 0) + 1
        clauses = self.pack.clauses
        return Handoff(
            outcome=self._outcome(turn),
            pathway=self._pathway(decision) if isinstance(decision, Decision) else (),
            required=tuple(line.name for line in documents),
            names=tuple(
                (f"{NAME_LABELS.get(key, key)} ({NAMES_NOTE})", value)
                for key in DOCUMENT_DETAILS
                if (value := getattr(case.names, key))
            ),
            open_items=tuple(self._open_items(turn)),
            facts=tuple(self._facts(turn)),
            documents=documents,
            preflight=self._preflight(turn) if case.preflight_run else None,
            notice=self._notice() if case.notice is not None else None,
            reply=self._reply(),
            source=f"{clauses.title}, {clauses.url} (retrieved {clauses.retrieved_on})",
            footer=FOOTER.format(date=session_date(case.started)),
            session_date=session_date(case.started),
            counts=counts,
        )

    # ---- the pathway ------------------------------------------------------------------

    def _pathway(self, decision: Decision) -> tuple[Quote, ...]:
        """Each clause the CONFIRMED rows cite, in rulebook order, with its plain label."""
        clauses = dict.fromkeys(
            row.source.clause
            for row in decision.requirements
            if row.status is Status.CONFIRMED and row.source is not None
        )
        return tuple(Quote(clause, self.messages.pathways[clause]) for clause in clauses)

    # ---- a. why this came to you ------------------------------------------------------------

    def _open_items(self, turn: Finished | Escalation) -> list[OpenItem]:
        if isinstance(turn, Escalation):
            return [self._escalation(turn)]
        if isinstance(turn.result, Conflict):
            return [
                self._conflict(entry.requirement_id, entry.rule_ids)
                for entry in turn.result.conflicts
            ]
        items = []
        for row in turn.result.requirements:
            if row.status in (Status.UNRESOLVED, Status.CONDITIONAL):
                items.append(self._row_item(row, f"The rules leave this {row.status.value}"))
        rows = {row.requirement_id: row for row in turn.result.requirements}
        for requirement_id, record in self.case.checks.items():
            if record.verdict == "ASK_CA":
                rule = self.pack.documents[requirement_id]
                findings = render_findings(rule, record.findings, self.messages, "en")
                said = " ".join(f.text for f in findings)
                detail = told(said) if said else VERDICTS["ASK_CA"] + "."
                title = f"{self._title(requirement_id)}: the document check says to ask a CA"
                items.append(OpenItem(title, detail, (self._quote(rule.source.clause),)))
        for row in turn.result.requirements:
            if row.status is Status.CONFIRMED and row.requirement_id not in self.pack.documents:
                title = f"{self._title(row.requirement_id)}: no automatic check exists"
                detail = "This upload is needed, but the app cannot check it. Please look at it."
                items.append(OpenItem(title, detail, (self._row_quote(row),)))
        notice = self.case.notice
        if notice is not None and notice.escalated:
            detail = "The notice could not be read safely, so nothing in it was checked."
            quote = self._quote(QUERY_GROUNDS_CLAUSE)
            items.append(OpenItem("The REG-03 notice needs a CA", detail, (quote,)))
        for line in notice.lines if notice is not None else ():
            if line.verdict is VerdictKind.NEEDS_CA:
                items.append(self._notice_item(line, rows.get(line.requirement or "")))
        return items

    def _notice_item(self, line: NoticeLine, row: RequirementResult | None) -> OpenItem:
        """A NEEDS_CA demand: unclear (para 8(v), the only grounds for a query), or naming a
        document the rules leave UNRESOLVED or CONDITIONAL (that rule's paragraph)."""
        title = f"Notice item {line.item}: {DEMANDS[line.demand].lower()}"
        quotes = [self._row_quote(row)] if row is not None else []
        if line.demand == "unclear":
            detail = "It could not be matched to any ground an officer may raise a query on."
            return OpenItem(title, detail, (self._quote(QUERY_GROUNDS_CLAUSE), *quotes))
        assert row is not None  # a document demand needs a CA only for an undecided row
        name, status = self._name(row.requirement_id), row.status.value
        return OpenItem(title, f"It asks for {name}, which the rules leave {status}.", (*quotes,))

    def _row_item(self, row: RequirementResult, title_end: str) -> OpenItem:
        title = f"{self._title(row.requirement_id)}: {title_end}"
        if row.source is None:  # no rule matched: there is no paragraph to cite
            return OpenItem(title, "No rule of the journey covers this requirement.", ())
        assert row.explanation_key is not None and row.rule_id is not None  # a matched rule
        detail = told(self.messages.explanations[row.explanation_key].text.en)
        reason = self.rules[row.rule_id].unresolved_reason
        if reason is None:
            return OpenItem(title, detail, (self._row_quote(row),))
        quotes = tuple(self._quote(clause) for clause in reason.clauses)
        short = f"{self._title(row.requirement_id)}: {UNCLEAR_FOR_PATH}"
        return OpenItem(title, detail, quotes, reason.reading, short)

    def _conflict(self, requirement_id: str, rule_ids: tuple[str, ...]) -> OpenItem:
        clauses = dict.fromkeys(self.rules[rule_id].source.clause for rule_id in rule_ids)
        title = f"{self._title(requirement_id)}: the rules disagree"
        detail = "More than one rule applies to the applicant's answers and they do not agree."
        return OpenItem(title, detail, tuple(self._quote(clause) for clause in clauses))

    def _escalation(self, turn: Escalation) -> OpenItem:
        question = self.messages.questions[turn.fact].text.en
        clauses = dict.fromkeys(
            rule.source.clause
            for rule in self.pack.journey.rules
            if any(leaf.fact == turn.fact for leaf in leaves(rule.when))
        )
        title = "Two answers to one question could not be understood"
        detail = f"Question: {question} The applicant's answers are under the facts below."
        return OpenItem(title, detail, tuple(self._quote(clause) for clause in clauses))

    def _row_quote(self, row: RequirementResult) -> Quote:
        assert row.source is not None  # a CONFIRMED, UNRESOLVED or CONDITIONAL rule's row
        return self._quote(row.source.clause)

    def _quote(self, clause: str) -> Quote:
        return Quote(clause, self.pack.clauses.texts[clause])

    # ---- b. facts -----------------------------------------------------------------------

    def _facts(self, turn: Finished | Escalation) -> list[FactLine]:
        lines = []
        for name, value in turn.facts.items():
            question = self.messages.questions[name]
            answer = question.answers[value_key(value)].en
            words = turn.evidence.get(name)
            lines.append(FactLine(question.text.en, answer, f"“{words}”" if words else None))
        if isinstance(turn, Escalation):
            words = " / ".join(f"“{answer}”" for answer in turn.answers)
            question = self.messages.questions[turn.fact].text.en
            lines.append(FactLine(question, "Not understood: no answer was taken", words))
        return lines

    # ---- c. documents -------------------------------------------------------------------

    def _documents(self, decision: Decision) -> tuple[DocumentLine, ...]:
        lines = []
        for row in decision.requirements:
            if row.status is not Status.CONFIRMED:
                continue
            name = self._title(row.requirement_id)
            rule = self.pack.documents.get(row.requirement_id)
            record = self.case.checks.get(row.requirement_id)
            if rule is None:
                lines.append(DocumentLine(name, "Not checked by the app", None, ()))
            elif record is None:
                lines.append(DocumentLine(name, "Not uploaded yet", None, ()))
            else:
                findings = render_findings(rule, record.findings, self.messages, "en")
                texts = tuple(f.text for f in findings)
                lines.append(
                    DocumentLine(name, "Uploaded and checked", VERDICTS[record.verdict], texts)
                )
        return tuple(lines)

    # ---- d. pre-flight, notice, reply ---------------------------------------------------

    def _preflight(self, turn: Finished | Escalation) -> tuple[Group, ...]:
        journey, messages = self.pack.journey, self.messages
        pack = PreflightPack(messages, self.pack.documents, journey.preflight_priorities)
        try:
            items = preflight(turn, self.case.checks, pack)
        except PreflightRefused:
            return ()
        groups = []
        for kind in dict.fromkeys(item.kind for item in items):
            members = [item for item in items if item.kind is kind]
            heading = messages.preflight[f"heading_{kind.value.lower()}"].en
            lines = tuple(
                self._preflight_line(item.item_id, item_text(item, messages, "en"), item.cite)
                for item in members
            )
            groups.append(Group(heading, lines))
        return tuple(groups)

    def _notice(self) -> tuple[str, ...]:
        notice = self.case.notice
        assert notice is not None
        if notice.escalated:
            return ("The notice could not be read safely; it is listed above for the CA.",)
        lines = []
        for line in notice.lines:
            about = f" ({self._name(line.requirement)})" if line.requirement else ""
            lines.append(
                f"Item {line.item}: {DEMANDS[line.demand]}{about}. {NOTICE_VERDICTS[line.verdict]}."
            )
        return tuple(lines)

    def _reply(self) -> tuple[str, ...] | None:
        notice = self.case.notice
        if notice is None or notice.letter is None:
            return None
        fill = [
            f"To fill in{' (needs a CA)' if ca else ''}: {text}" for text, ca in notice.open_items
        ]
        return (notice.letter, *fill)

    # ---- helpers ------------------------------------------------------------------------

    def _outcome(self, turn: Finished | Escalation) -> str:
        if isinstance(turn, Escalation):
            return (
                "The questions stopped: one answer could not be understood, so no pathway "
                "was decided."
            )
        if isinstance(turn.result, Conflict):
            return "The rules disagree on the applicant's answers, so no pathway was decided."
        return "The rules decided the pathway from the applicant's answers."

    def _preflight_line(self, requirement_id: str, text: str, cite: str | None) -> str:
        """The item's text as the applicant saw it, after the document's name unless the text
        already names it, then its cite."""
        name = self._name(requirement_id)
        line = text if name.lower() in text.lower() else f"{self._title(requirement_id)}: {text}"
        return line + (f" ({cite})" if cite else "")

    def _name(self, requirement_id: str) -> str:
        """The document's plain English name, as in a sentence ("a consent letter ...")."""
        return self.messages.notice.documents[requirement_id].en

    def _title(self, requirement_id: str) -> str:
        """The name at the start of a line: its first letter capitalised."""
        name = self._name(requirement_id)
        return name[:1].upper() + name[1:]


def told(text: str) -> str:
    """A text the app showed the applicant, marked as such: it speaks to the applicant."""
    return f"What the applicant was told: “{text}”"
