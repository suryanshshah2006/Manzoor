"""JSON Schemas for facts.yaml and rules.yaml. Local only: no remote $ref."""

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
SYSTEM_KEYS = ("reask", "escalation", "service_unavailable")

MESSAGES_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["system", "questions", "explanations"],
    "properties": {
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
    },
}
