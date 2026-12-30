"""Load and validate a journey's messages.yaml: system texts, questions per fact, explanations,
the notice texts of the REG-03 checker, the texts of the REG-04 reply draft, the texts of
the document check, of the pre-flight check and of the what-if questions.

Loading and checking only. Nothing here renders, fills in or chooses text.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from string import Formatter
from types import MappingProxyType
from typing import Any

from jsonschema import Draft202012Validator

from manzoor_rules.errors import JourneyLoadError
from manzoor_rules.loader import _read_yaml, _schema_problems
from manzoor_rules.model import FactType, Journey, Status, join_clauses
from manzoor_rules.results import RequirementResult
from manzoor_rules.schema import (
    ALLOWED_PHRASES,
    DOCUMENT_FINDINGS,
    MESSAGES_SCHEMA,
    NOTICE_FIXED,
    NOTICE_VERDICTS,
    PREFLIGHT_TEXTS,
    REPLY_CHECKLIST,
    REPLY_LETTER,
    REPLY_OPEN_ITEMS,
    SPEECH_TEXTS,
    WHATIF_TEXTS,
)

MESSAGES_FILE = "messages.yaml"
LANGS = ("hi", "hi_deva", "en")

_VALIDATOR = Draft202012Validator(MESSAGES_SCHEMA)

# Words that claim or imply an outcome (non-negotiable rule 2). Matched case-insensitively on
# NFC-normalised text, in Latin and Devanagari. "certificate" is allowed; "certify" is not.
BANNED_WORDING: tuple[str, ...] = (
    r"\bapprov",
    r"\bguarant",
    r"\bcomplian",
    r"\bcertif(?:y|ied|ies|ying)\b",
    r"\bpakk[aei]\b",
    r"\bmanzoo?r",
    "मंज़ूर",
    "मंजूर",
    "पक्क",
    "गारंटी",
    "गारण्टी",
    "अप्रूव",
    "कंप्लायंट",
    "कम्प्लायंट",
    "सर्टिफ़ाई",
    "सर्टिफाई",
)
# Also banned in notice texts: words that accuse the officer or call a demand unlawful.
# Notice texts say only what CBIC's instruction says.
NOTICE_BANNED_WORDING: tuple[str, ...] = (
    r"\billegal",
    r"\bunlawful",
    r"\bwrong",
    r"\bviolat",
    r"\bgal[a]+t\b",
    r"\bavaidh",
    r"\bullanghan",
    r"\bk[a]+n[o]+n\s+ke\s+khil[a]+f",
    r"\bgh?air\s*-?\s*k[a]+n[o]+n[iy]",
    "ग़लत",
    "गलत",
    "अवैध",
    "उल्लंघन",
    "क़ानून के ख़िलाफ़",
    "कानून के खिलाफ",
    "ग़ैरक़ानूनी",
    "गैरकानूनी",
)


# Also banned in document-check texts: a document check never calls a document valid.
DOCUMENT_BANNED_WORDING: tuple[str, ...] = (r"\bvalid", r"\binvalid", "वैध", "वैलिड")


def _compile(patterns: tuple[str, ...]) -> list[re.Pattern[str]]:
    return [re.compile(unicodedata.normalize("NFC", p), re.IGNORECASE) for p in patterns]


_BANNED = _compile(BANNED_WORDING)
_NOTICE_BANNED = _BANNED + _compile(NOTICE_BANNED_WORDING)
_DOCUMENT_BANNED = _BANNED + _compile(DOCUMENT_BANNED_WORDING)


BLANK = re.compile(r"\[[^\[\]]+\]")  # a [bracketed blank] in the reply letter


def find_banned_wording(
    text: str, notice: bool = False, allowed: str | None = None, document: bool = False
) -> list[str]:
    """Every banned word found in text (as written there). notice=True adds the notice list,
    document=True the document-check list.
    allowed: one exact phrase (NFC-compared) that is skipped where it appears; every other
    occurrence of a banned word in text is still found."""
    normal = unicodedata.normalize("NFC", text)
    if allowed is not None:
        normal = normal.replace(unicodedata.normalize("NFC", allowed), " ")
    patterns = _NOTICE_BANNED if notice else _DOCUMENT_BANNED if document else _BANNED
    return [m.group(0) for pattern in patterns for m in pattern.finditer(normal)]


@dataclass(frozen=True)
class Text:
    hi: str
    hi_deva: str
    en: str


@dataclass(frozen=True)
class Question:
    fact: str
    text: Text
    answers: Mapping[str, Text]


@dataclass(frozen=True)
class Explanation:
    key: str
    cite: str
    text: Text


@dataclass(frozen=True)
class NoticeText:
    key: str
    cite: str | None  # None where the cite is the requirement's own clause (see NOTICE_VERDICTS)
    text: Text


@dataclass(frozen=True)
class Notice:
    documents: Mapping[str, Text]  # plain name per requirement id, for {document}
    verdicts: Mapping[str, NoticeText]  # exactly NOTICE_VERDICTS
    fixed: Mapping[str, NoticeText]  # exactly NOTICE_FIXED

    def all_texts(self) -> Iterator[tuple[str, Text]]:
        for requirement, text in self.documents.items():
            yield f"notice.documents.{requirement}", text
        for group, entries in (("verdicts", self.verdicts), ("fixed", self.fixed)):
            for key, entry in entries.items():
                yield f"notice.{group}.{key}", entry.text


@dataclass(frozen=True)
class LetterText:
    key: str
    cite: str | None  # None where the cite is the requirement's own clause, or none applies
    en: str  # the letter goes to the officer in English


@dataclass(frozen=True)
class Reply:
    draft_notice: Text  # first line of every draft
    letter: Mapping[str, LetterText]  # exactly REPLY_LETTER
    checklist: Mapping[str, Text]  # exactly REPLY_CHECKLIST
    open_items: Mapping[str, Text]  # exactly REPLY_OPEN_ITEMS

    def all_texts(self) -> Iterator[tuple[str, str, str]]:
        """(where, lang, text) for every reply text, the English-only letter included."""
        groups = [("reply.draft_notice", self.draft_notice)]
        groups += [(f"reply.checklist.{k}", t) for k, t in self.checklist.items()]
        groups += [(f"reply.open_items.{k}", t) for k, t in self.open_items.items()]
        for where, text in groups:
            for lang in LANGS:
                yield where, lang, getattr(text, lang)
        for key, entry in self.letter.items():
            yield f"reply.letter.{key}", "en", entry.en


DOCUMENT_GROUPS = ("details", "types", "verdicts", "findings", "tips", "refusals", "whose")


@dataclass(frozen=True)
class DocumentTexts:
    """The document check's texts: the questions for the plain-text details (names), a label
    per document type, a headline per verdict, the text of each finding, the upload tips,
    the refusals, and whose name a document must show (without the name)."""

    details: Mapping[str, Text]  # exactly DOCUMENT_DETAILS
    types: Mapping[str, Text]  # exactly DOC_TYPES
    verdicts: Mapping[str, Text]  # exactly DOCUMENT_VERDICTS
    findings: Mapping[str, Text]  # exactly DOCUMENT_FINDINGS, with their {names}
    tips: Mapping[str, Text]  # exactly DOCUMENT_TIPS: for the UI, around the uploads
    refusals: Mapping[str, Text]  # exactly DOCUMENT_REFUSALS: a file that was not checked
    whose: Mapping[str, Text]  # exactly DOCUMENT_DETAILS: "the owner's name", for {whose}

    def all_texts(self) -> Iterator[tuple[str, Text]]:
        for group in DOCUMENT_GROUPS:
            for key, text in getattr(self, group).items():
                yield f"documents.{group}.{key}", text


@dataclass(frozen=True)
class Messages:
    questions: Mapping[str, Question]
    explanations: Mapping[str, Explanation]
    system: Mapping[str, Text]  # exactly SYSTEM_KEYS: reask, escalation, notice_escalation,
    # service_unavailable
    notice: Notice
    reply: Reply
    speech: Mapping[str, Text]  # exactly SPEECH_TEXTS: texts only text-to-speech reads out
    documents: DocumentTexts
    preflight: Mapping[str, Text]  # exactly PREFLIGHT_TEXTS: the pre-flight check
    whatif: Mapping[str, Text]  # exactly WHATIF_TEXTS: the what-if questions
    handoff: Mapping[str, Text]  # exactly HANDOFF_TEXTS: the CA handoff file buttons
    # clause -> the pathway it sets, in plain English (English only: the CA brief); one for
    # every clause a CONFIRMED rule cites
    pathways: Mapping[str, str]
    # fact -> value ("true" / "false" or the enum value) -> an example what-if question, in
    # chip order; only bool and enum facts, each value one of that fact's
    whatif_examples: Mapping[str, Mapping[str, Text]]
    # fact -> its short label in the what-if card; every bool and enum fact
    whatif_labels: Mapping[str, Text]
    # fact -> value -> a short value label, where the answer label is long (else the answer)
    whatif_values: Mapping[str, Mapping[str, Text]]

    def all_texts(self) -> Iterator[tuple[str, Text]]:
        """(where, text) for every system text, question, answer label, explanation and
        notice text. Reply texts: see reply.all_texts()."""
        for key, text in self.system.items():
            yield f"system.{key}", text
        for name, question in self.questions.items():
            yield f"questions.{name}", question.text
            for value, label in question.answers.items():
                yield f"questions.{name}.answers.{value}", label
        for key, explanation in self.explanations.items():
            yield f"explanations.{key}", explanation.text
        yield from self.notice.all_texts()
        for key, text in self.speech.items():
            yield f"speech.{key}", text
        yield from self.documents.all_texts()
        for key, text in self.preflight.items():
            yield f"preflight.{key}", text
        for key, text in self.whatif.items():
            yield f"whatif.{key}", text
        for key, text in self.handoff.items():
            yield f"handoff.{key}", text
        for name, examples in self.whatif_examples.items():
            for value, text in examples.items():
                yield f"whatif.examples.{name}.{value}", text
        for name, label in self.whatif_labels.items():
            yield f"whatif.facts.{name}.label", label
        for name, values in self.whatif_values.items():
            for value, text in values.items():
                yield f"whatif.facts.{name}.values.{value}", text


def load_messages(path: str | Path, journey: Journey) -> Messages:
    """Load <path>/messages.yaml and check it against the journey. Raises JourneyLoadError."""
    doc = _read_yaml(Path(path) / MESSAGES_FILE)
    problems = _schema_problems(MESSAGES_FILE, doc, _VALIDATOR)
    if problems:
        raise JourneyLoadError(problems)

    problems = _question_problems(doc["questions"], journey)
    problems += _explanation_problems(doc["explanations"], journey)
    problems += _pathway_problems(doc["handoff"]["pathways"], journey)
    messages = Messages(
        questions=MappingProxyType(
            {
                name: Question(
                    name,
                    _text(raw),
                    MappingProxyType({v: _text(t) for v, t in raw.get("answers", {}).items()}),
                )
                for name, raw in doc["questions"].items()
            }
        ),
        explanations=MappingProxyType(
            {
                key: Explanation(key, raw["cite"], _text(raw))
                for key, raw in doc["explanations"].items()
            }
        ),
        system=MappingProxyType({key: _text(raw) for key, raw in doc["system"].items()}),
        notice=_notice(doc["notice"]),
        reply=_reply(doc["reply"]),
        speech=MappingProxyType({key: _text(raw) for key, raw in doc["speech"].items()}),
        documents=DocumentTexts(
            *(
                MappingProxyType({k: _text(v) for k, v in doc["documents"][group].items()})
                for group in DOCUMENT_GROUPS
            )
        ),
        preflight=MappingProxyType({key: _text(raw) for key, raw in doc["preflight"].items()}),
        handoff=MappingProxyType(
            {key: _text(raw) for key, raw in doc["handoff"].items() if key != "pathways"}
        ),
        pathways=MappingProxyType(dict(doc["handoff"]["pathways"])),
        whatif=MappingProxyType(
            {
                key: _text(raw)
                for key, raw in doc["whatif"].items()
                if key not in ("examples", "facts")
            }
        ),
        whatif_examples=MappingProxyType(
            {
                name: MappingProxyType({value: _text(raw) for value, raw in examples.items()})
                for name, examples in doc["whatif"]["examples"].items()
            }
        ),
        whatif_labels=MappingProxyType(
            {name: _text(raw["label"]) for name, raw in doc["whatif"]["facts"].items()}
        ),
        whatif_values=MappingProxyType(
            {
                name: MappingProxyType({v: _text(t) for v, t in raw["values"].items()})
                for name, raw in doc["whatif"]["facts"].items()
                if "values" in raw
            }
        ),
    )
    problems += _example_problems(doc["whatif"]["examples"], journey)
    problems += _label_problems(doc["whatif"]["facts"], journey)
    problems += _notice_problems(messages.notice, journey)
    problems += _reply_problems(messages.reply)
    for key, text in messages.speech.items():
        where = f"{MESSAGES_FILE}: speech.{key}"
        problems += _placeholder_problems(where, text, SPEECH_TEXTS[key])
        problems += _missing_placeholder_problems(where, text, SPEECH_TEXTS[key])
    for key, text in messages.preflight.items():
        where = f"{MESSAGES_FILE}: preflight.{key}"
        problems += _placeholder_problems(where, text, PREFLIGHT_TEXTS[key])
        problems += _missing_placeholder_problems(where, text, PREFLIGHT_TEXTS[key])
    for key, text in messages.whatif.items():
        where = f"{MESSAGES_FILE}: whatif.{key}"
        problems += _placeholder_problems(where, text, WHATIF_TEXTS[key])
        problems += _missing_placeholder_problems(where, text, WHATIF_TEXTS[key])
    for name, examples in messages.whatif_examples.items():
        for value, text in examples.items():
            where = f"{MESSAGES_FILE}: whatif.examples.{name}.{value}"
            problems += _placeholder_problems(where, text, frozenset())
    for key, text in messages.handoff.items():
        problems += _placeholder_problems(f"{MESSAGES_FILE}: handoff.{key}", text, frozenset())
    for where, text in messages.documents.all_texts():
        names = DOCUMENT_FINDINGS.get(where.removeprefix("documents.findings."), frozenset())
        problems += _placeholder_problems(f"{MESSAGES_FILE}: {where}", text, names)
        problems += _missing_placeholder_problems(f"{MESSAGES_FILE}: {where}", text, names)
    texts = [
        (where, lang, getattr(text, lang)) for where, text in messages.all_texts() for lang in LANGS
    ]
    pathways = [(f"handoff.pathways.{c}", "en", t) for c, t in messages.pathways.items()]
    for where, lang, value in [*texts, *messages.reply.all_texts(), *pathways]:
        strict = where.startswith(("notice.", "reply.", "preflight.", "whatif.", "handoff."))
        document = where.startswith("documents.")  # never "valid" either
        allowed = ALLOWED_PHRASES.get((where, lang))
        for word in find_banned_wording(value, strict, allowed, document):
            problems.append(f"{MESSAGES_FILE}: {where}.{lang}: banned wording {word!r}")
    if problems:
        raise JourneyLoadError(problems)
    return messages


def _text(raw: Mapping[str, str]) -> Text:
    return Text(hi=raw["hi"], hi_deva=raw["hi_deva"], en=raw["en"])


def _notice(raw: Mapping[str, Any]) -> Notice:
    def entries(group: str) -> Mapping[str, NoticeText]:
        return MappingProxyType(
            {k: NoticeText(k, v.get("cite"), _text(v)) for k, v in raw[group].items()}
        )

    return Notice(
        documents=MappingProxyType({k: _text(v) for k, v in raw["documents"].items()}),
        verdicts=entries("verdicts"),
        fixed=entries("fixed"),
    )


def _reply(raw: Mapping[str, Any]) -> Reply:
    return Reply(
        draft_notice=_text(raw["draft_notice"]),
        letter=MappingProxyType(
            {k: LetterText(k, v.get("cite"), v["en"]) for k, v in raw["letter"].items()}
        ),
        checklist=MappingProxyType({k: _text(v) for k, v in raw["checklist"].items()}),
        open_items=MappingProxyType({k: _text(v) for k, v in raw["open_items"].items()}),
    )


def _reply_problems(reply: Reply) -> list[str]:
    where = f"{MESSAGES_FILE}: reply"
    problems = _placeholder_problems(f"{where}.draft_notice", reply.draft_notice, frozenset())
    for key, entry in reply.letter.items():
        spec = REPLY_LETTER[key]
        problems += _lang_placeholder_problems(
            f"{where}.letter.{key}.en", entry.en, spec.placeholders
        )
        found = len(BLANK.findall(entry.en))
        if found != len(spec.blanks):
            problems.append(
                f"{where}.letter.{key}.en: has {found} [blank](s), expected "
                f"{len(spec.blanks)} (one per open item: {', '.join(spec.blanks) or 'none'})"
            )
    for key, text in reply.checklist.items():
        problems += _placeholder_problems(f"{where}.checklist.{key}", text, REPLY_CHECKLIST[key])
    for key, text in reply.open_items.items():
        allowed = REPLY_OPEN_ITEMS[key].placeholders
        problems += _placeholder_problems(f"{where}.open_items.{key}", text, allowed)
    return problems


def placeholders(text: str) -> set[str]:
    """The {names} used in text. Raises ValueError for anything but plain {name} fields."""
    names = set()
    for _, name, spec, conversion in Formatter().parse(text):
        if name is None:
            continue
        if not name.isidentifier() or spec or conversion:
            raise ValueError(f"only plain {{name}} placeholders are allowed, not {{{name}}}")
        names.add(name)
    return names


def _notice_problems(notice: Notice, journey: Journey) -> list[str]:
    where = f"{MESSAGES_FILE}: notice"
    requirements = {rule.requirement_id for rule in journey.rules}
    problems = [
        f"{where}.documents: no plain name for requirement {name!r}"
        for name in sorted(requirements - set(notice.documents))
    ]
    problems += [
        f"{where}.documents: {name!r} is not a requirement of this journey"
        for name in sorted(set(notice.documents) - requirements)
    ]
    for key, text in notice.documents.items():
        problems += _placeholder_problems(f"{where}.documents.{key}", text, frozenset())
    for group, entries, specs in (
        ("verdicts", notice.verdicts, NOTICE_VERDICTS),
        ("fixed", notice.fixed, NOTICE_FIXED),
    ):
        for key, entry in entries.items():
            allowed = specs[key].placeholders
            problems += _placeholder_problems(f"{where}.{group}.{key}", entry.text, allowed)
    return problems


def _lang_placeholder_problems(where: str, value: str, allowed: frozenset[str]) -> list[str]:
    """Problems with the placeholders of one text in one language (where ends in .<lang>)."""
    try:
        used = placeholders(value)
    except ValueError as exc:
        return [f"{where}: {exc}"]
    return [
        f"{where}: placeholder {{{name}}} is not allowed here "
        f"(allowed: {', '.join(f'{{{a}}}' for a in sorted(allowed)) or 'none'})"
        for name in sorted(used - allowed)
    ]


def _placeholder_problems(where: str, text: Text, allowed: frozenset[str]) -> list[str]:
    problems: list[str] = []
    used: dict[str, set[str]] = {}
    for lang in LANGS:
        value = getattr(text, lang)
        problems += _lang_placeholder_problems(f"{where}.{lang}", value, allowed)
        try:
            used[lang] = placeholders(value)
        except ValueError:
            continue
    if len({frozenset(names) for names in used.values()}) > 1:
        problems.append(f"{where}: the three languages use different placeholders")
    return problems


def _missing_placeholder_problems(where: str, text: Text, needed: frozenset[str]) -> list[str]:
    """Texts that must use every one of their {names} (e.g. the count in a spoken title)."""
    problems = []
    for lang in LANGS:
        try:
            used = placeholders(getattr(text, lang))
        except ValueError:  # already reported by _placeholder_problems
            continue
        problems += [f"{where}.{lang}: must use {{{name}}}" for name in sorted(needed - used)]
    return problems


def _question_problems(questions: dict[str, Any], journey: Journey) -> list[str]:
    problems = [
        f"{MESSAGES_FILE}: no question for fact {name!r}"
        for name in journey.facts
        if name not in questions
    ]
    for name, raw in questions.items():
        fact = journey.facts.get(name)
        if fact is None:
            problems.append(f"{MESSAGES_FILE}: question {name!r} is for an undeclared fact")
            continue
        if fact.type is FactType.BOOL:
            expected = {"true", "false"}
        elif fact.type is FactType.ENUM:
            expected = set(fact.allowed)
        else:
            expected = set()
        given = set(raw.get("answers", {}))
        problems += [
            f"{MESSAGES_FILE}: question {name!r}: no answer label for {value!r}"
            for value in sorted(expected - given)
        ]
        problems += [
            f"{MESSAGES_FILE}: question {name!r}: answer {value!r} is not a value of this fact"
            for value in sorted(given - expected)
        ]
    return problems


def _label_problems(facts: dict[str, Any], journey: Journey) -> list[str]:
    """Every bool and enum fact has a what-if label, no other fact does, and each short
    value label is for one of that fact's values."""
    wanted = {f.name for f in journey.facts.values() if f.type in (FactType.BOOL, FactType.ENUM)}
    problems = [
        f"{MESSAGES_FILE}: whatif.facts: no label for fact {name!r}"
        for name in sorted(wanted - set(facts))
    ]
    values = {name: raw.get("values", {}) for name, raw in facts.items()}
    return problems + _example_problems(values, journey, "whatif.facts")


def _example_problems(
    examples: dict[str, Any], journey: Journey, what: str = "whatif example"
) -> list[str]:
    """Each what-if example (or short value label) is for a declared bool or enum fact and
    one of its values."""
    problems = []
    for name, values in examples.items():
        fact = journey.facts.get(name)
        if fact is None or fact.type not in (FactType.BOOL, FactType.ENUM):
            problems.append(f"{MESSAGES_FILE}: {what} {name!r}: not a bool or enum fact")
            continue
        expected = {"true", "false"} if fact.type is FactType.BOOL else set(fact.allowed)
        problems += [
            f"{MESSAGES_FILE}: {what} {name!r}: {value!r} is not a value of this fact"
            for value in sorted(set(values) - expected)
        ]
    return problems


def applicant_cite(row: RequirementResult, messages: Messages) -> str | None:
    """The cite the applicant sees for a decided row: its explanation's cite (which ends with
    the rule's own clause), then the row's other cite_clauses, those of the rule's
    unresolved_reason that the decided pathway rests on: "..., para 6A(i), 6A(iib)". None
    where no rule matched."""
    if row.explanation_key is None:
        return None
    cite = messages.explanations[row.explanation_key].cite
    if len(row.cite_clauses) < 2:
        return cite
    return cite + join_clauses(row.cite_clauses)[len(row.cite_clauses[0]) :]


def _pathway_problems(pathways: Mapping[str, str], journey: Journey) -> list[str]:
    """A pathway label for exactly the clauses CONFIRMED rules cite."""
    cited = {r.source.clause for r in journey.rules if r.status is Status.CONFIRMED}
    where = f"{MESSAGES_FILE}: handoff.pathways"
    return [f"{where}: no label for clause {c!r}" for c in sorted(cited - set(pathways))] + [
        f"{where}: {c!r} is not cited by any CONFIRMED rule" for c in sorted(set(pathways) - cited)
    ]


def _explanation_problems(explanations: dict[str, Any], journey: Journey) -> list[str]:
    clauses_by_key: dict[str, set[str]] = {}
    for rule in journey.rules:
        clauses_by_key.setdefault(rule.explanation_key, set()).add(rule.source.clause)

    problems = [
        f"{MESSAGES_FILE}: no explanation for key {key!r}"
        for key in clauses_by_key
        if key not in explanations
    ]
    for key, raw in explanations.items():
        clauses = clauses_by_key.get(key)
        if clauses is None:
            problems.append(f"{MESSAGES_FILE}: explanation {key!r} is not used by any rule")
            continue
        problems += [
            f"{MESSAGES_FILE}: explanation {key!r}: cite {raw['cite']!r} does not match "
            f"rule clause {clause!r}"
            for clause in sorted(clauses)
            if not raw["cite"].casefold().endswith(", " + clause.casefold())
        ]
    return problems
