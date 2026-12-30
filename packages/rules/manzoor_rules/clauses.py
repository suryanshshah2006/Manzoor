"""The verbatim text of each cited clause (clauses.yaml, generated from docs/sources.md).

Read by the CA handoff brief, so the CA sees the actual words of the paragraph a requirement
or an open question rests on. Pure data: no LLM, no network.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from jsonschema import Draft202012Validator

from manzoor_rules.errors import JourneyLoadError
from manzoor_rules.loader import _read_yaml, _schema_problems
from manzoor_rules.model import Journey
from manzoor_rules.schema import CLAUSES_SCHEMA

CLAUSES_FILE = "clauses.yaml"
_VALIDATOR = Draft202012Validator(CLAUSES_SCHEMA)


@dataclass(frozen=True)
class Clauses:
    """title, url, retrieved_on: the source. texts: clause ("Para 6A(iii)") -> its words."""

    title: str
    url: str
    retrieved_on: str
    texts: Mapping[str, str]


def load_clauses(path: str | Path, journey: Journey) -> Clauses:
    """<path>/clauses.yaml. Raises JourneyLoadError if it does not match the schema, or if a
    clause a rule of the journey cites has no text."""
    doc = _read_yaml(Path(path) / CLAUSES_FILE)
    problems = _schema_problems(CLAUSES_FILE, doc, _VALIDATOR)
    if problems:
        raise JourneyLoadError(problems)
    texts = doc["clauses"]
    cited = sorted({clause for rule in journey.rules for clause in rule.clauses})
    problems = [f"{CLAUSES_FILE}: no text for clause {c!r}" for c in cited if c not in texts]
    if problems:
        raise JourneyLoadError(problems)
    source = doc["source"]
    return Clauses(
        source["title"], source["url"], source["retrieved_on"], MappingProxyType(dict(texts))
    )
