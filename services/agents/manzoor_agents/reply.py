"""Deterministic REG-04 reply draft (Step 10). No LLM.

From a checked notice (the 9a NoticeReport) and the engine's Decision, builds:
- letter: the reply to the officer, in English, one item per demand, from messages.yaml only;
- checklist: what to attach, in the person's language;
- open_items: every [bracketed blank] in the letter, in the person's language, marked when it
  needs a CA; complete is True only if none does.

It is a draft: it always begins with reply.draft_notice, and nothing here submits anything.
Item numbers come from the notice line ("1.", "2." ...) when the quote starts with one, else
from the demand's position in the notice.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from manzoor_agents.intake import LANGUAGES, Finished
from manzoor_agents.notice import NoticeReport, Verdict, VerdictKind, check_notice
from manzoor_rules import (
    REPLY_LETTER,
    REPLY_OPEN_ITEMS,
    Decision,
    Messages,
    RequirementResult,
    Status,
    applicant_cite,
)
from manzoor_rules.messages import BLANK

ITEM_NUMBER = re.compile(r"^\s*(\d{1,3})\s*[.)]\s")

# What to attach for each verdict; should_not_be_sought / query_should_not_be_raised list the
# Decision's CONFIRMED requirements instead.
_CHECKLIST = {  # verdict text key -> reply.checklist key
    "listed_document": "attach_document",
    "allowed_ground_a": "clear_copy",
    "allowed_ground_b": "address_documents",
    "allowed_ground_c": "address_proof",
}
_FROM_YOUR_LIST = (VerdictKind.SHOULD_NOT_BE_SOUGHT, VerdictKind.QUERY_SHOULD_NOT_BE_RAISED)
_REQUIREMENT_CITE = (
    VerdictKind.LISTED_DOCUMENT,
    VerdictKind.SHOULD_NOT_BE_SOUGHT,
    VerdictKind.QUERY_SHOULD_NOT_BE_RAISED,
)


@dataclass(frozen=True)
class LetterLine:
    key: str  # messages.yaml reply.letter key
    item: str | None  # None for header, closing and signature
    text: str
    cites: tuple[str, ...]  # for the CA; not printed in the letter itself


@dataclass(frozen=True)
class OpenItem:
    key: str  # messages.yaml reply.open_items key
    item: str | None
    blank: str  # the [bracketed blank] exactly as it stands in the letter
    text: str  # what to fill in, in the person's language
    needs_ca: bool


@dataclass(frozen=True)
class ReplyDraft:
    draft_notice: str  # in the person's language; shown before anything else
    letter: str  # English, for the officer
    letter_lines: tuple[LetterLine, ...]
    checklist: tuple[str, ...]  # in the person's language
    open_items: tuple[OpenItem, ...]
    complete: bool  # True only if no open item needs a CA

    def text(self) -> str:
        """The whole draft as one text, beginning with the draft notice."""
        parts = [self.draft_notice, "", self.letter]
        if self.checklist:
            parts += ["", *self.checklist]
        parts += ["", *(item.text for item in self.open_items)]  # never empty: header, signature
        return "\n".join(parts)


def item_number(quote: str, position: int) -> str:
    """The notice's own item number if the quote starts with one, else the position."""
    match = ITEM_NUMBER.match(quote)
    return match.group(1) if match else str(position)


def _para(row: RequirementResult) -> str:
    assert row.source is not None  # every rule has a source; the loader refuses one without
    return re.sub(r"^para\s+", "", row.source.clause, flags=re.IGNORECASE)


def draft_reply(
    report: NoticeReport,
    decision: Decision | Finished | object,
    messages: Messages,
    lang: str = "hi",
) -> ReplyDraft:
    """Build the reply draft for a checked notice. Refuses an undecided pathway."""
    if lang not in LANGUAGES:
        raise ValueError(f"lang must be one of {', '.join(LANGUAGES)}")
    if isinstance(decision, Finished):
        decision = decision.result
    check_notice([], decision)  # raises NoticeRefused unless the pathway is decided
    assert isinstance(decision, Decision)
    confirmed = [r for r in decision.requirements if r.status is Status.CONFIRMED]
    builder = _Builder(messages, lang)

    builder.line("header", None, {})
    for position, verdict in enumerate(report.verdicts, start=1):
        item = item_number(verdict.demand.quote, position)
        builder.verdict(verdict, item, confirmed)
    builder.line("closing", None, {})
    builder.line("signature", None, {})

    open_items = tuple(builder.open_items)
    return ReplyDraft(
        draft_notice=getattr(messages.reply.draft_notice, lang),
        letter="\n\n".join(line.text for line in builder.lines),
        letter_lines=tuple(builder.lines),
        checklist=tuple(dict.fromkeys(builder.checklist)),  # each line once, in order
        open_items=open_items,
        complete=not any(item.needs_ca for item in open_items),
    )


class _Builder:
    def __init__(self, messages: Messages, lang: str) -> None:
        self.messages = messages
        self.lang = lang
        self.lines: list[LetterLine] = []
        self.checklist: list[str] = []
        self.open_items: list[OpenItem] = []

    def verdict(self, verdict: Verdict, item: str, confirmed: list[RequirementResult]) -> None:
        row = verdict.requirement
        values = {"item": item}
        cites: tuple[str, ...] = ()
        if row is not None:
            values["document"] = self.messages.notice.documents[row.requirement_id].en
            if verdict.kind in _REQUIREMENT_CITE:
                values["para"] = _para(row)
                cites = tuple(filter(None, (applicant_cite(row, self.messages),)))
        self.line(verdict.text_key, item, values, cites)

        key = _CHECKLIST.get(verdict.text_key)
        if key is not None:
            self.attach(key, item, row)
        elif verdict.kind in _FROM_YOUR_LIST:
            for requirement in confirmed:
                self.attach("from_your_list", item, requirement)

    def line(
        self, key: str, item: str | None, values: dict[str, str], cites: tuple[str, ...] = ()
    ) -> None:
        entry = self.messages.reply.letter[key]
        text = entry.en
        for name in REPLY_LETTER[key].placeholders:  # only the placeholders this text may use
            text = text.replace(f"{{{name}}}", values[name])
        if entry.cite is not None:
            cites = (*cites, entry.cite)
        self.lines.append(LetterLine(key, item, text, cites))
        for blank, open_key in zip(BLANK.findall(text), REPLY_LETTER[key].blanks, strict=True):
            self.open_items.append(
                OpenItem(
                    open_key,
                    item,
                    blank,
                    self._fill(self.messages.reply.open_items[open_key], item),
                    REPLY_OPEN_ITEMS[open_key].needs_ca,
                )
            )

    def attach(self, key: str, item: str, row: RequirementResult | None) -> None:
        text = self._fill(self.messages.reply.checklist[key], item)
        if row is not None:
            name = getattr(self.messages.notice.documents[row.requirement_id], self.lang)
            text = text.replace("{document}", name)
        self.checklist.append(text)

    def _fill(self, text, item: str | None) -> str:
        value = getattr(text, self.lang)
        return value if item is None else value.replace("{item}", item)
