"""Load and validate a journey pack: <folder>/facts.yaml and <folder>/rules.yaml."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from pathlib import Path
from types import MappingProxyType
from typing import Any

import yaml
from jsonschema import Draft202012Validator, ValidationError

from manzoor_rules.conditions import Gte, In, Known, Leaf, Lte, leaves, parse_condition
from manzoor_rules.errors import JourneyLoadError
from manzoor_rules.model import Fact, FactType, Journey, Rule, Source, Status, UnresolvedReason
from manzoor_rules.schema import FACTS_SCHEMA, RULES_SCHEMA

JOURNEYS_DIR = Path(__file__).parent / "journeys"
FACTS_FILE = "facts.yaml"
RULES_FILE = "rules.yaml"

_FACTS_VALIDATOR = Draft202012Validator(FACTS_SCHEMA)
_RULES_VALIDATOR = Draft202012Validator(RULES_SCHEMA)


BOOL_HINT = "value parsed as boolean; quote it, e.g. 'yes'"


class _StrictLoader(yaml.SafeLoader):
    """SafeLoader that keeps dates as strings and refuses duplicate keys, anchors and aliases."""

    def compose_node(self, parent: Any, index: Any) -> Any:
        event = self.peek_event()
        if isinstance(event, yaml.AliasEvent) or getattr(event, "anchor", None):
            raise yaml.composer.ComposerError(
                None,
                None,
                "anchors and aliases (&name / *name) are not allowed; "
                "write every value out in full",
                event.start_mark,
            )
        return super().compose_node(parent, index)


_StrictLoader.yaml_implicit_resolvers = {
    first: [(tag, rx) for tag, rx in resolvers if tag != "tag:yaml.org,2002:timestamp"]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


def _construct_mapping(loader: _StrictLoader, node: yaml.MappingNode) -> dict[Any, Any]:
    seen: list[Any] = []  # a list, so unhashable keys reach SafeLoader's own clear error
    for key_node, _ in node.value:
        key = loader.construct_object(key_node)
        if key in seen:
            raise yaml.constructor.ConstructorError(
                None, None, f"duplicate key {key!r}", key_node.start_mark
            )
        seen.append(key)
    return loader.construct_mapping(node)


_StrictLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping)


def load_journey(path: str | Path) -> Journey:
    """Load a journey pack folder. Raises JourneyLoadError listing every problem found."""
    folder = Path(path)
    facts_doc = _read_yaml(folder / FACTS_FILE)
    rules_doc = _read_yaml(folder / RULES_FILE)

    problems = _schema_problems(FACTS_FILE, facts_doc, _FACTS_VALIDATOR)
    problems += _schema_problems(RULES_FILE, rules_doc, _RULES_VALIDATOR)
    if problems:
        raise JourneyLoadError(problems)

    facts, problems = _build_facts(facts_doc["facts"])
    rules, rule_problems = _build_rules(rules_doc["rules"], facts)
    problems += rule_problems
    if problems:
        raise JourneyLoadError(problems)
    return Journey(name=folder.name, facts=MappingProxyType(facts), rules=tuple(rules))


def _read_yaml(path: Path) -> Any:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise JourneyLoadError([f"{path}: cannot read file: {exc}"]) from exc
    try:
        return yaml.load(text, Loader=_StrictLoader)  # noqa: S506 - SafeLoader subclass
    except yaml.YAMLError as exc:
        raise JourneyLoadError([f"{path}: invalid YAML: {exc}"]) from exc


def _schema_problems(label: str, doc: Any, validator: Draft202012Validator) -> list[str]:
    errors = sorted(
        validator.iter_errors(doc), key=lambda e: ([str(p) for p in e.absolute_path], e.message)
    )
    return [f"{label}: {_where(doc, list(e.absolute_path))}: {_message(e)}" for e in errors]


def _message(error: ValidationError) -> str:
    if error.validator == "type" and isinstance(error.instance, bool):
        if "string" in error.validator_value:
            return f"{error.message} ({BOOL_HINT})"
    return error.message


def _where(doc: Any, path: Sequence[Any]) -> str:
    location = "".join(f"[{p}]" if isinstance(p, int) else f".{p}" for p in path).lstrip(".")
    if len(path) >= 2:  # inside one fact or rule: name it, if it has a usable name/id
        key = "id" if path[0] == "rules" else "name"
        item = doc[path[0]][path[1]]
        if isinstance(item, dict) and isinstance(item.get(key), str):
            location += f" ({path[0][:-1]} {item[key]!r})"
    return location or "<root>"


def _build_facts(raw_facts: list[dict[str, Any]]) -> tuple[dict[str, Fact], list[str]]:
    facts: dict[str, Fact] = {}
    problems: list[str] = []
    for raw in raw_facts:
        name = raw["name"]
        if name in facts:
            problems.append(f"{FACTS_FILE}: duplicate fact name {name!r}")
            continue
        facts[name] = Fact(
            name=name,
            type=FactType(raw["type"]),
            question_hint=raw["question_hint"],
            blocking_weight=int(raw["blocking_weight"]),
            allowed=tuple(raw.get("allowed", ())),
        )
    return facts, problems


def _build_rules(
    raw_rules: list[dict[str, Any]], facts: dict[str, Fact]
) -> tuple[list[Rule], list[str]]:
    rules: list[Rule] = []
    problems: list[str] = []
    seen_ids: set[str] = set()
    for raw in raw_rules:
        rule_id = raw["id"]
        if rule_id in seen_ids:
            problems.append(f"{RULES_FILE}: duplicate rule id {rule_id!r}")
        seen_ids.add(rule_id)

        when = parse_condition(raw["when"])
        for leaf in leaves(when):
            problems.extend(
                f"{RULES_FILE}: rule {rule_id!r}: {p}" for p in _leaf_problems(leaf, facts)
            )

        src = raw["source"]
        if not _is_real_date(src["retrieved_on"]):
            problems.append(
                f"{RULES_FILE}: rule {rule_id!r}: source.retrieved_on "
                f"{src['retrieved_on']!r} is not a real date"
            )
        unresolved = raw.get("unresolved_reason")
        problems += _reason_problems(rule_id, unresolved, raw["then"]["status"], src["clause"])
        rules.append(
            Rule(
                id=rule_id,
                description=raw["description"],
                requirement_id=raw["requirement_id"],
                when=when,
                status=Status(raw["then"]["status"]),
                explanation_key=raw["then"]["explanation_key"],
                reason=raw["then"].get("reason"),
                preflight_priority=raw.get("preflight_priority"),
                unresolved_reason=(
                    UnresolvedReason(tuple(unresolved["clauses"]), unresolved["reading"])
                    if unresolved
                    else None
                ),
                source=Source(src["title"], src["clause"], src["url"], src["retrieved_on"]),
            )
        )
    return rules, problems


def _reason_problems(
    rule_id: str, reason: dict[str, Any] | None, status: str, clause: str
) -> list[str]:
    """An unresolved_reason belongs only on an UNRESOLVED rule, and the rule's own source
    clause (the one it cites) is among its clauses. That every clause has a text is checked
    with clauses.yaml (load_clauses)."""
    if reason is None:
        return []
    where = f"{RULES_FILE}: rule {rule_id!r}: unresolved_reason"
    problems = []
    if status != Status.UNRESOLVED:
        problems.append(f"{where} on a {status} rule")
    if clause not in reason["clauses"]:
        problems.append(f"{where}: the rule's own clause {clause!r} is not among its clauses")
    return problems


def _leaf_problems(leaf: Leaf, facts: dict[str, Fact]) -> list[str]:
    fact = facts.get(leaf.fact)
    if fact is None:
        return [f"uses undeclared fact {leaf.fact!r}"]
    if isinstance(leaf, Known):
        return []
    if isinstance(leaf, Gte | Lte) and fact.type is not FactType.NUMBER:
        op = type(leaf).__name__.lower()
        return [f"{op} needs a number fact, but {fact.name!r} is {fact.type}"]
    values = leaf.values if isinstance(leaf, In) else (leaf.value,)
    return [_value_problem(fact, v) for v in values if not fact.accepts(v)]


def _value_problem(fact: Fact, value: object) -> str:
    if isinstance(value, bool) and fact.type in (FactType.ENUM, FactType.STR):
        return f"value {value!r} for {fact.type} fact {fact.name!r}: {BOOL_HINT}"
    return fact.describe_mismatch(value)


def _is_real_date(text: str) -> bool:
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True
