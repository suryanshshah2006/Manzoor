"""Helpers to build small test journeys on disk."""

from pathlib import Path
from typing import Any

import yaml

from manzoor_rules import JOURNEYS_DIR

TOY_DIR = JOURNEYS_DIR / "example_toy"


def source(**overrides: Any) -> dict[str, Any]:
    src = {
        "title": "TOY - not real law",
        "clause": "TOY - not real law",
        "url": "https://example.com/toy-not-real-law",
        "retrieved_on": "2026-12-27",
    }
    src.update(overrides)
    return src


def fact(name: str, type_: str = "bool", weight: int = 1, allowed: list[str] | None = None) -> dict:
    out: dict[str, Any] = {"name": name, "type": type_}
    if allowed is not None:
        out["allowed"] = allowed
    out.update({"question_hint": f"{name}?", "blocking_weight": weight})
    return out


def rule(
    rule_id: str,
    requirement_id: str,
    when: dict,
    status: str = "CONFIRMED",
    key: str | None = None,
) -> dict[str, Any]:
    return {
        "id": rule_id,
        "description": "test rule",
        "requirement_id": requirement_id,
        "when": when,
        "then": {"status": status, "explanation_key": key or f"{rule_id}.why"},
        "source": source(),
    }


def eq(name: str, value: Any) -> dict:
    return {"eq": {"fact": name, "value": value}}


DEFAULT_FACTS = [
    fact("a"),
    fact("b"),
    fact("n", "number"),
    fact("s", "str"),
    fact("colour", "enum", allowed=["red", "green"]),
]


def _dump(doc: Any, key: str) -> str:
    if isinstance(doc, str):
        return doc
    if isinstance(doc, list):
        doc = {key: doc}
    return yaml.safe_dump(doc, sort_keys=False)


def notice_section(requirements: list[str]) -> dict[str, Any]:
    """A valid messages.yaml `notice` section for these requirement ids (fresh dicts)."""
    from manzoor_rules import NOTICE_FIXED, NOTICE_VERDICTS

    def text(body: str) -> dict[str, str]:
        return {"hi": body, "hi_deva": body, "en": body}

    def entry(key: str, spec: Any) -> dict[str, str]:
        body = f"{key} " + " ".join(f"{{{name}}}" for name in sorted(spec.placeholders))
        out = text(body.strip())
        if spec.has_cite:
            out = {"cite": f"TOY, {key}", **out}
        return out

    return {
        "documents": {name: text(f"{name} name") for name in requirements},
        "verdicts": {key: entry(key, spec) for key, spec in NOTICE_VERDICTS.items()},
        "fixed": {key: entry(key, spec) for key, spec in NOTICE_FIXED.items()},
    }


def reply_section() -> dict[str, Any]:
    """A valid messages.yaml `reply` section (fresh dicts)."""
    from manzoor_rules import REPLY_CHECKLIST, REPLY_LETTER, REPLY_OPEN_ITEMS

    def text(body: str) -> dict[str, str]:
        return {"hi": body, "hi_deva": body, "en": body}

    def body(key: str, names) -> str:
        return " ".join([key, *(f"{{{name}}}" for name in sorted(names))])

    letter = {}
    for key, spec in REPLY_LETTER.items():
        entry = {"en": " ".join([body(key, spec.placeholders), *(["[blank]"] * len(spec.blanks))])}
        if spec.has_cite:
            entry = {"cite": f"TOY, {key}", **entry}
        letter[key] = entry
    return {
        "draft_notice": text("DRAFT: check every line"),
        "letter": letter,
        "checklist": {key: text(body(key, names)) for key, names in REPLY_CHECKLIST.items()},
        "open_items": {
            key: text(body(key, spec.placeholders)) for key, spec in REPLY_OPEN_ITEMS.items()
        },
    }


def write_journey(folder: Path, facts: Any = None, rules: Any = None) -> Path:
    """Write facts.yaml / rules.yaml. A list is wrapped; a str is written as raw YAML text."""
    folder.mkdir(parents=True, exist_ok=True)
    facts = DEFAULT_FACTS if facts is None else facts
    rules = [rule("r1", "req1", eq("a", True))] if rules is None else rules
    (folder / "facts.yaml").write_text(_dump(facts, "facts"), encoding="utf-8")
    (folder / "rules.yaml").write_text(_dump(rules, "rules"), encoding="utf-8")
    return folder


def speech_section() -> dict[str, Any]:
    """A valid messages.yaml `speech` section (fresh dicts)."""
    from manzoor_rules import LANGS, SPEECH_TEXTS

    return {
        key: {lang: " ".join([key, *(f"{{{n}}}" for n in sorted(names))]) for lang in LANGS}
        for key, names in SPEECH_TEXTS.items()
    }


def preflight_section() -> dict[str, Any]:
    """A valid messages.yaml `preflight` section (fresh dicts)."""
    from manzoor_rules import LANGS, PREFLIGHT_TEXTS

    return {
        key: {lang: " ".join([key, *(f"{{{n}}}" for n in sorted(names))]) for lang in LANGS}
        for key, names in PREFLIGHT_TEXTS.items()
    }


def whatif_section(
    examples: dict[str, Any] | None = None, facts: tuple[str, ...] = ()
) -> dict[str, Any]:
    """A valid messages.yaml `whatif` section (fresh dicts), with these examples (none) and a
    label for each of these facts (the journey's bool and enum facts)."""
    from manzoor_rules import LANGS, WHATIF_TEXTS

    return {
        **{
            key: {lang: " ".join([key, *(f"{{{n}}}" for n in sorted(names))]) for lang in LANGS}
            for key, names in WHATIF_TEXTS.items()
        },
        "facts": {name: {"label": {lang: f"{name} label" for lang in LANGS}} for name in facts},
        "examples": examples or {},
    }


def handoff_section() -> dict[str, Any]:
    """A valid messages.yaml `handoff` section (fresh dicts)."""
    from manzoor_rules import HANDOFF_TEXTS, LANGS

    texts: dict[str, Any] = {key: {lang: f"{key} text" for lang in LANGS} for key in HANDOFF_TEXTS}
    return {**texts, "pathways": {"TOY - not real law": "the toy pathway"}}


def documents_section() -> dict[str, Any]:
    """A valid messages.yaml `documents` section (fresh dicts)."""
    from manzoor_rules import (
        DOC_TYPES,
        DOCUMENT_DETAILS,
        DOCUMENT_FINDINGS,
        DOCUMENT_REFUSALS,
        DOCUMENT_TIPS,
        DOCUMENT_VERDICTS,
        LANGS,
    )

    def text(body: str) -> dict[str, str]:
        return {lang: body for lang in LANGS}

    return {
        "details": {key: text(f"{key}?") for key in DOCUMENT_DETAILS},
        "types": {key: text(key) for key in DOC_TYPES},
        "verdicts": {key: text(key) for key in DOCUMENT_VERDICTS},
        "findings": {
            key: text(" ".join([key, *(f"{{{n}}}" for n in sorted(names))]))
            for key, names in DOCUMENT_FINDINGS.items()
        },
        "tips": {key: text(key) for key in DOCUMENT_TIPS},
        "refusals": {key: text(key) for key in DOCUMENT_REFUSALS},
        "whose": {key: text(key) for key in DOCUMENT_DETAILS},
    }
