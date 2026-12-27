"""evaluate(facts, journey): deterministic, no I/O, no randomness."""

from __future__ import annotations

from collections.abc import Mapping

from manzoor_rules.conditions import FactValue, evaluate_condition
from manzoor_rules.errors import InvalidFactsError
from manzoor_rules.logic import Tri
from manzoor_rules.model import Journey, Rule, Status
from manzoor_rules.results import (
    NO_RULE_MATCHED,
    Conflict,
    ConflictEntry,
    Decision,
    MissingFact,
    NeedsInfo,
    RequirementResult,
    Result,
    TraceEntry,
)


def validate_facts(facts: Mapping[str, FactValue], journey: Journey) -> None:
    """Raise InvalidFactsError if a fact is undeclared, None, or of the wrong type/value."""
    problems: list[str] = []
    for name, value in sorted(facts.items(), key=lambda item: str(item[0])):
        fact = journey.facts.get(name)
        if fact is None:
            problems.append(f"undeclared fact {name!r}")
        elif value is None:
            problems.append(f"fact {name!r} is None; leave the key out if it is unknown")
        elif not fact.accepts(value):
            problems.append(fact.describe_mismatch(value))
    if problems:
        raise InvalidFactsError(problems)


def evaluate(facts: Mapping[str, FactValue], journey: Journey) -> Result:
    """Decide every requirement in the journey, or say which facts are needed first.

    A requirement is decided only when a TRUE rule fired and no UNKNOWN rule for the same
    requirement could still give a different outcome (status or explanation_key).

    Precedence: Conflict (any requirement) > NeedsInfo (any requirement undecided) > Decision.
    """
    validate_facts(facts, journey)
    evaluated = [(rule, *evaluate_condition(rule.when, facts)) for rule in journey.rules]
    trace = tuple(TraceEntry(rule.id, rule.requirement_id, value) for rule, value, _ in evaluated)

    conflicts: list[ConflictEntry] = []
    decided: list[RequirementResult] = []
    undecided: list[str] = []
    missing: set[str] = set()
    for requirement_id in journey.requirement_ids:
        group = [item for item in evaluated if item[0].requirement_id == requirement_id]
        fired = [rule for rule, value, _ in group if value is Tri.TRUE]
        unknown = [(rule, needed) for rule, value, needed in group if value is Tri.UNKNOWN]
        if fired:
            outcomes = {_outcome(rule) for rule in fired}
            if len(outcomes) > 1:
                conflicts.append(ConflictEntry(requirement_id, tuple(rule.id for rule in fired)))
                continue
            blocking = [needed for rule, needed in unknown if _outcome(rule) not in outcomes]
            if blocking:
                undecided.append(requirement_id)
                missing.update(*blocking)
                continue
            rule = fired[0]
            decided.append(
                RequirementResult(
                    requirement_id,
                    rule.status,
                    rule.explanation_key,
                    rule.id,
                    rule.source,
                    reason=rule.reason,
                )
            )
        elif unknown:
            undecided.append(requirement_id)
            missing.update(*(needed for _, needed in unknown))
        else:
            decided.append(
                RequirementResult(
                    requirement_id, Status.UNRESOLVED, None, None, None, reason=NO_RULE_MATCHED
                )
            )

    if conflicts:
        return Conflict(tuple(conflicts), trace)
    if undecided:  # an UNKNOWN condition always names at least one missing fact
        ordered = sorted(missing, key=lambda name: (-journey.facts[name].blocking_weight, name))
        declared = journey.facts
        return NeedsInfo(
            missing_facts=tuple(
                MissingFact(name, declared[name].question_hint, declared[name].blocking_weight)
                for name in ordered
            ),
            undecided_requirements=tuple(undecided),
        )
    return Decision(tuple(decided), trace)


def _outcome(rule: Rule) -> tuple[Status, str]:
    return rule.status, rule.explanation_key
