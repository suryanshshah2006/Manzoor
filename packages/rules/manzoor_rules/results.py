"""Result types returned by evaluate(). All immutable; to_dict() gives JSON-ready dicts."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, ClassVar

from manzoor_rules.logic import Tri
from manzoor_rules.model import Source, Status

NO_RULE_MATCHED = "no_rule_matched"


@dataclass(frozen=True)
class TraceEntry:
    rule_id: str
    requirement_id: str
    result: Tri

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "requirement_id": self.requirement_id,
            "result": self.result,
        }


@dataclass(frozen=True)
class RequirementResult:
    requirement_id: str
    status: Status
    explanation_key: str | None
    rule_id: str | None
    source: Source | None
    reason: str | None = None
    # The clauses the applicant-facing cite names: the rule's own clause, then those of its
    # unresolved_reason that the decided pathway rests on. Empty where no rule matched.
    cite_clauses: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "requirement_id": self.requirement_id,
            "status": self.status,
            "explanation_key": self.explanation_key,
            "rule_id": self.rule_id,
            "source": asdict(self.source) if self.source is not None else None,
            "reason": self.reason,
            "cite_clauses": list(self.cite_clauses),
        }


@dataclass(frozen=True)
class MissingFact:
    name: str
    question_hint: str
    blocking_weight: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class NeedsInfo:
    """At least one requirement is undecided. Ask for next_fact, then evaluate again."""

    kind: ClassVar[str] = "NEEDS_INFO"
    missing_facts: tuple[MissingFact, ...]
    undecided_requirements: tuple[str, ...]  # in journey order

    @property
    def next_fact(self) -> MissingFact:
        return self.missing_facts[0]

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "next_fact": self.next_fact.to_dict(),
            "missing_facts": [f.to_dict() for f in self.missing_facts],
            "undecided_requirements": list(self.undecided_requirements),
        }


@dataclass(frozen=True)
class Decision:
    """Every requirement is decided."""

    kind: ClassVar[str] = "DECISION"
    requirements: tuple[RequirementResult, ...]
    trace: tuple[TraceEntry, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "requirements": [r.to_dict() for r in self.requirements],
            "trace": [t.to_dict() for t in self.trace],
        }


@dataclass(frozen=True)
class ConflictEntry:
    requirement_id: str
    rule_ids: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"requirement_id": self.requirement_id, "rule_ids": list(self.rule_ids)}


@dataclass(frozen=True)
class Conflict:
    """Two or more TRUE rules disagree on a requirement. The journey pack needs fixing or a CA."""

    kind: ClassVar[str] = "CONFLICT"
    conflicts: tuple[ConflictEntry, ...]
    trace: tuple[TraceEntry, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "conflicts": [c.to_dict() for c in self.conflicts],
            "trace": [t.to_dict() for t in self.trace],
        }


Result = Decision | NeedsInfo | Conflict
