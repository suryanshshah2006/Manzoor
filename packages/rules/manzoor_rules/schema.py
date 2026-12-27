"""JSON Schemas for facts.yaml, rules.yaml and messages.yaml. Local only: no remote $ref."""

from dataclasses import dataclass
from typing import Any

_IDENT = {"type": "string", "pattern": "^[A-Za-z0-9_.-]+$"}
_TEXT = {"type": "string", "minLength": 1}
_SCALAR = {"type": ["boolean", "string", "number"]}
_ISO_DATE = {"type": "string", "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}$"}

FACTS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["facts"],
    "properties": {"facts": {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/fact"}}},
    "$defs": {
        "fact": {
            "type": "object",
            "additionalProperties": False,
            "required": ["name", "type", "question_hint", "blocking_weight"],
            "properties": {
                "name": {"type": "string", "pattern": "^[a-z][a-z0-9_]*$"},
                "type": {"enum": ["bool", "str", "number", "enum"]},
                "allowed": {
                    "type": "array",
                    "minItems": 1,
                    "uniqueItems": True,
                    "items": _TEXT,
                },
                "question_hint": _TEXT,
                "blocking_weight": {"type": "integer", "minimum": 0},
            },
            "if": {"properties": {"type": {"const": "enum"}}},
            "then": {"required": ["allowed"]},
            "else": {"not": {"required": ["allowed"]}},
        }
    },
}

RULES_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["rules"],
    "properties": {"rules": {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/rule"}}},
    "$defs": {
        "rule": {
            "type": "object",
            "additionalProperties": False,
            "required": ["id", "description", "requirement_id", "when", "then", "source"],
            "properties": {
                "id": _IDENT,
                "description": _TEXT,
                "requirement_id": _IDENT,
                "when": {"$ref": "#/$defs/condition"},
                "then": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["status", "explanation_key"],
                    "properties": {
                        "status": {
                            "enum": ["CONFIRMED", "CONDITIONAL", "INAPPLICABLE", "UNRESOLVED"]
                        },
                        "explanation_key": _IDENT,
                        "reason": _IDENT,
                    },
                },
                "source": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["title", "clause", "url", "retrieved_on"],
                    "properties": {
                        "title": _TEXT,
                        "clause": _TEXT,
                        "url": {"type": "string", "pattern": "^https?://\\S+$"},
                        "retrieved_on": _ISO_DATE,
                    },
                },
            },
        },
        "condition": {
            "type": "object",
            "minProperties": 1,
            "maxProperties": 1,
            "additionalProperties": False,
            "properties": {
                "all": {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/condition"}},
                "any": {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/condition"}},
                "not": {"$ref": "#/$defs/condition"},
                "eq": {"$ref": "#/$defs/fact_value"},
                "in": {"$ref": "#/$defs/fact_values"},
                "gte": {"$ref": "#/$defs/fact_number"},
                "lte": {"$ref": "#/$defs/fact_number"},
                "known": {"$ref": "#/$defs/fact_only"},
            },
        },
        "fact_value": {
            "type": "object",
            "additionalProperties": False,
            "required": ["fact", "value"],
            "properties": {"fact": {"type": "string"}, "value": _SCALAR},
        },
        "fact_values": {
            "type": "object",
            "additionalProperties": False,
            "required": ["fact", "values"],
            "properties": {
                "fact": {"type": "string"},
                "values": {"type": "array", "minItems": 1, "items": _SCALAR},
            },
        },
        "fact_number": {
            "type": "object",
            "additionalProperties": False,
            "required": ["fact", "value"],
            "properties": {"fact": {"type": "string"}, "value": {"type": "number"}},
        },
        "fact_only": {
            "type": "object",
            "additionalProperties": False,
            "required": ["fact"],
            "properties": {"fact": {"type": "string"}},
        },
    },
}

_TEXT_FIELDS = {"hi": _TEXT, "hi_deva": _TEXT, "en": _TEXT}
_LANGS = ["hi", "hi_deva", "en"]
_STR_KEYS = {"type": "string"}
SYSTEM_KEYS = ("reask", "escalation", "notice_escalation", "service_unavailable")


@dataclass(frozen=True)
class NoticeTextSpec:
    """has_cite: the entry carries its own cite. False where the cite is the requirement's own
    clause, taken from the Decision. placeholders: the only {names} its text may use."""

    has_cite: bool
    placeholders: frozenset[str]


_QUOTE = frozenset({"quote"})
_DOC_QUOTE = frozenset({"document", "quote"})
# One text per notice verdict (REG-03 checker), in this order.
NOTICE_VERDICTS: dict[str, NoticeTextSpec] = {
    "allowed_ground_a": NoticeTextSpec(True, _QUOTE),
    "allowed_ground_b": NoticeTextSpec(True, _QUOTE),
    "allowed_ground_c": NoticeTextSpec(True, _QUOTE),
    "allowed_ground_d": NoticeTextSpec(True, _QUOTE),
    "listed_document": NoticeTextSpec(False, _DOC_QUOTE),
    "should_not_be_sought": NoticeTextSpec(False, _DOC_QUOTE),
    "query_should_not_be_raised": NoticeTextSpec(False, _DOC_QUOTE),
    "not_on_their_path": NoticeTextSpec(False, _DOC_QUOTE),
    "unlisted_document": NoticeTextSpec(True, _QUOTE),
    "needs_ca": NoticeTextSpec(False, _QUOTE),
}
# Lines shown with every notice report.
NOTICE_FIXED: dict[str, NoticeTextSpec] = {
    "reply_in_reg04": NoticeTextSpec(True, frozenset()),
    "no_reply_may_reject": NoticeTextSpec(True, frozenset()),
}


def _notice_entries(specs: dict[str, NoticeTextSpec]) -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(specs),
        "properties": {
            key: {"$ref": "#/$defs/cited_text" if spec.has_cite else "#/$defs/text"}
            for key, spec in specs.items()
        },
    }


MESSAGES_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["system", "questions", "explanations", "notice"],
    "properties": {
        "notice": {
            "type": "object",
            "additionalProperties": False,
            "required": ["documents", "verdicts", "fixed"],
            "properties": {
                # Plain name of each requirement, used for {document}.
                "documents": {
                    "type": "object",
                    "propertyNames": _STR_KEYS,
                    "additionalProperties": {"$ref": "#/$defs/text"},
                },
                "verdicts": _notice_entries(NOTICE_VERDICTS),
                "fixed": _notice_entries(NOTICE_FIXED),
            },
        },
        "system": {
            "type": "object",
            "additionalProperties": False,
            "required": list(SYSTEM_KEYS),
            "properties": {key: {"$ref": "#/$defs/text"} for key in SYSTEM_KEYS},
        },
        "questions": {
            "type": "object",
            "propertyNames": _STR_KEYS,
            "additionalProperties": {"$ref": "#/$defs/question"},
        },
        "explanations": {
            "type": "object",
            "propertyNames": _STR_KEYS,
            "additionalProperties": {"$ref": "#/$defs/explanation"},
        },
    },
    "$defs": {
        "text": {
            "type": "object",
            "additionalProperties": False,
            "required": _LANGS,
            "properties": _TEXT_FIELDS,
        },
        "question": {
            "type": "object",
            "additionalProperties": False,
            "required": _LANGS,
            "properties": {
                **_TEXT_FIELDS,
                "answers": {
                    "type": "object",
                    "minProperties": 1,
                    "propertyNames": _STR_KEYS,
                    "additionalProperties": {"$ref": "#/$defs/text"},
                },
            },
        },
        "explanation": {
            "type": "object",
            "additionalProperties": False,
            "required": ["cite", *_LANGS],
            "properties": {"cite": _TEXT, **_TEXT_FIELDS},
        },
        "cited_text": {
            "type": "object",
            "additionalProperties": False,
            "required": ["cite", *_LANGS],
            "properties": {"cite": _TEXT, **_TEXT_FIELDS},
        },
    },
}
