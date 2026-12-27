"""Load and validate a journey's messages.yaml: system texts, questions per fact, explanations,
and the notice texts of the REG-03 checker.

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
from manzoor_rules.model import FactType, Journey
from manzoor_rules.schema import MESSAGES_SCHEMA, NOTICE_FIXED, NOTICE_VERDICTS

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


def _compile(patterns: tuple[str, ...]) -> list[re.Pattern[str]]:
    return [re.compile(unicodedata.normalize("NFC", p), re.IGNORECASE) for p in patterns]


_BANNED = _compile(BANNED_WORDING)
_NOTICE_BANNED = _BANNED + _compile(NOTICE_BANNED_WORDING)


def find_banned_wording(text: str, notice: bool = False) -> list[str]:
    """Every banned word found in text (as written there). notice=True adds the notice list."""
    normal = unicodedata.normalize("NFC", text)
    patterns = _NOTICE_BANNED if notice else _BANNED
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
class Messages:
    questions: Mapping[str, Question]
    explanations: Mapping[str, Explanation]
    system: Mapping[str, Text]  # exactly SYSTEM_KEYS: reask, escalation, notice_escalation,
    # service_unavailable
    notice: Notice

    def all_texts(self) -> Iterator[tuple[str, Text]]:
        """(where, text) for every system text, question, answer label, explanation and
        notice text."""
        for key, text in self.system.items():
            yield f"system.{key}", text
        for name, question in self.questions.items():
            yield f"questions.{name}", question.text
            for value, label in question.answers.items():
                yield f"questions.{name}.answers.{value}", label
        for key, explanation in self.explanations.items():
            yield f"explanations.{key}", explanation.text
        yield from self.notice.all_texts()


def load_messages(path: str | Path, journey: Journey) -> Messages:
    """Load <path>/messages.yaml and check it against the journey. Raises JourneyLoadError."""
    doc = _read_yaml(Path(path) / MESSAGES_FILE)
    problems = _schema_problems(MESSAGES_FILE, doc, _VALIDATOR)
    if problems:
        raise JourneyLoadError(problems)

    problems = _question_problems(doc["questions"], journey)
    problems += _explanation_problems(doc["explanations"], journey)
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
    )
    problems += _notice_problems(messages.notice, journey)
    for where, text in messages.all_texts():
        notice = where.startswith("notice.")
        for lang in LANGS:
            for word in find_banned_wording(getattr(text, lang), notice=notice):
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


def _placeholder_problems(where: str, text: Text, allowed: frozenset[str]) -> list[str]:
    problems: list[str] = []
    used: dict[str, set[str]] = {}
    for lang in LANGS:
        try:
            used[lang] = placeholders(getattr(text, lang))
        except ValueError as exc:
            problems.append(f"{where}.{lang}: {exc}")
            continue
        problems += [
            f"{where}.{lang}: placeholder {{{name}}} is not allowed here "
            f"(allowed: {', '.join(f'{{{a}}}' for a in sorted(allowed)) or 'none'})"
            for name in sorted(used[lang] - allowed)
        ]
    if len({frozenset(names) for names in used.values()}) > 1:
        problems.append(f"{where}: the three languages use different placeholders")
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
