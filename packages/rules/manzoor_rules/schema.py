"""JSON Schemas for facts.yaml, rules.yaml, documents.yaml and messages.yaml. Local only: no
remote $ref."""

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

_SOURCE = {
    "type": "object",
    "additionalProperties": False,
    "required": ["title", "clause", "url", "retrieved_on"],
    "properties": {
        "title": _TEXT,
        "clause": _TEXT,
        "url": {"type": "string", "pattern": "^https?://\\S+$"},
        "retrieved_on": _ISO_DATE,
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
                "source": _SOURCE,
                # Our display order for the pre-flight's "should not be asked" list (lowest
                # first, unmarked rules after, in rulebook order). Not a CBIC statement.
                "preflight_priority": {"type": "integer", "minimum": 1},
                # Why an UNRESOLVED rule is unresolved: the clauses it rests on (the rule's own
                # source clause among them) and our one-line reading of them, which is not
                # CBIC's words.
                "unresolved_reason": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["clauses", "reading"],
                    "properties": {
                        "clauses": {
                            "type": "array",
                            "minItems": 1,
                            "uniqueItems": True,
                            "items": _TEXT,
                        },
                        "reading": _TEXT,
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

# What the document reader may say a document is (the LLM picks one; it decides nothing).
DOC_TYPES = (
    "property_tax_receipt",
    "municipal_khata",
    "electricity_bill",
    "water_bill",
    "consent_letter",
    "identity_document",
    "rent_agreement",
    "other",
)
# Plain-text details the user gives for the document check. Not facts: the rules never use them.
DOCUMENT_DETAILS = ("applicant_name", "owner_name")

# clauses.yaml (generated by tools/gen_clauses.py): the source, and clause -> verbatim text.
CLAUSES_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["source", "clauses"],
    "properties": {
        "source": {
            "type": "object",
            "additionalProperties": False,
            "required": ["title", "url", "retrieved_on"],
            "properties": {
                "title": {"type": "string", "minLength": 1},
                "url": {"type": "string", "pattern": "^https://"},
                "retrieved_on": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"},
            },
        },
        "clauses": {
            "type": "object",
            "minProperties": 1,
            "additionalProperties": {"type": "string", "minLength": 1},
        },
    },
}

DOCUMENTS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["image_quality", "requirements"],
    "properties": {
        "image_quality": {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "min_side_px",
                "blurred_below",
                "unclear_below",
                "min_page_fraction",
                "min_line_height_px",
            ],
            "properties": {
                "min_side_px": {"type": "integer", "minimum": 1},
                "blurred_below": {"type": "number", "exclusiveMinimum": 0},
                "unclear_below": {"type": "number", "exclusiveMinimum": 0},
                "min_page_fraction": {"type": "number", "exclusiveMinimum": 0, "maximum": 1},
                "min_line_height_px": {"type": "number", "exclusiveMinimum": 0},
            },
        },
        "requirements": {
            "type": "object",
            "minProperties": 1,
            "propertyNames": _IDENT,
            "additionalProperties": {"$ref": "#/$defs/requirement"},
        },
    },
    "$defs": {
        "requirement": {
            "type": "object",
            "additionalProperties": False,
            "required": ["accepts", "names", "latest", "quote", "cite", "source"],
            "properties": {
                "accepts": {
                    "type": "array",
                    "minItems": 1,
                    "uniqueItems": True,
                    "items": {"enum": [t for t in DOC_TYPES if t != "other"]},
                },
                "names": {  # at most two; a name_missing finding keeps whose name it is
                    "type": "array",
                    "maxItems": 2,
                    "uniqueItems": True,
                    "items": {"enum": list(DOCUMENT_DETAILS)},
                },
                "latest": {
                    "type": "array",
                    "uniqueItems": True,
                    "items": {"enum": list(DOC_TYPES)},
                },
                "quote": _TEXT,
                "cite": _TEXT,
                "source": _SOURCE,
            },
        }
    },
}

_TEXT_FIELDS = {"hi": _TEXT, "hi_deva": _TEXT, "en": _TEXT}
_LANGS = ["hi", "hi_deva", "en"]
_STR_KEYS = {"type": "string"}
# name_reask: before a name question asked again (the answer was not a usable name).
SYSTEM_KEYS = (
    "reask",
    "name_reask",
    "escalation",
    "notice_escalation",
    "service_unavailable",
    "outcome_question",
)
# Texts read out by text-to-speech (beyond questions and document names), with their {names}.
SPEECH_TEXTS: dict[str, frozenset[str]] = {"upload_title": frozenset({"n"})}
# The pre-flight check ("Officer ki nazar se"), with their {names}. Items that reuse a rule's
# explanation or a document-check text are not here. Each summary_* line must use {n}.
PREFLIGHT_KINDS = ("WILL_LIKELY_BE_ASKED", "MAY_BE_ASKED", "SHOULD_NOT_BE_ASKED", "ASK_CA")
PREFLIGHT_TEXTS: dict[str, frozenset[str]] = {
    "title": frozenset(),
    "button": frozenset(),
    "final_say": frozenset(),
    "missing": frozenset(),  # a required upload not uploaded yet
    "fix": frozenset(),  # a document check said FIX
    "check": frozenset(),  # a document check said CHECK
    "reply_label": frozenset(),  # above the collapsed reply paragraph
    **{f"heading_{kind.lower()}": frozenset() for kind in PREFLIGHT_KINDS},
    **{f"chip_{kind.lower()}": frozenset() for kind in PREFLIGHT_KINDS},
    "summary_asked": frozenset({"n"}),
    "summary_not_asked": frozenset({"n"}),
    "summary_ca": frozenset({"n"}),
    "summary_none": frozenset(),
}

# The CA handoff file (no {names}): the button, the WhatsApp copy button and its two results,
# and the line under them that he sends the file himself.
HANDOFF_TEXTS = ("button", "copy", "copied", "copy_failed", "note")

# The what-if questions ("Kya hota agar...?"): texts with the only {names} each may use.
WHATIF_TEXTS: dict[str, frozenset[str]] = {
    "title": frozenset(),
    "label": frozenset(),  # the text field's label
    "button": frozenset(),
    "final_say": frozenset(),  # under every result: the real answers have not changed
    "reask": frozenset(),  # no single changed fact could be read (then reask_examples)
    "same_value": frozenset(),  # the value he already gave (then reask_examples)
    "reask_examples": frozenset(),  # two example questions, after reask or same_value
    "changed": frozenset({"label", "old", "new"}),  # shown: "{label}: {old} → {new}"
    "changed_spoken": frozenset({"label", "old", "new"}),  # read aloud: no arrow
    "changed_spoken_not_asked": frozenset({"label", "new"}),  # read aloud, never asked
    "not_asked": frozenset(),  # {old} on screen for a fact he was never asked
    "heading_added": frozenset(),
    "heading_removed": frozenset(),
    "heading_no_longer_ca": frozenset(),
    "heading_unchanged": frozenset(),
    "heading_ask_ca": frozenset(),
    "more_question": frozenset(),  # the engine would need a fact he has not given
    "no_change": frozenset(),
    "summary_added": frozenset({"n"}),
    "summary_removed": frozenset({"n"}),
    "summary_no_longer_ca": frozenset({"n"}),
    "summary_ca": frozenset({"n"}),
}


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


@dataclass(frozen=True)
class LetterTextSpec:
    """One text of the REG-04 reply letter (English only). has_cite: the entry carries its own
    cite; False where the cite is the requirement's own clause, or there is nothing to cite.
    blanks: the open_items key for each [bracketed blank] in the text, in order."""

    has_cite: bool
    placeholders: frozenset[str]
    blanks: tuple[str, ...] = ()


@dataclass(frozen=True)
class OpenItemSpec:
    """needs_ca: this blank is for a CA; a draft with one is not complete."""

    placeholders: frozenset[str]
    needs_ca: bool


_ITEM = frozenset({"item"})
_ITEM_DOC = frozenset({"item", "document"})
# The reply letter, in the order its parts appear. Item texts use the notice verdict keys.
REPLY_LETTER: dict[str, LetterTextSpec] = {
    "header": LetterTextSpec(True, frozenset(), ("reference_no",)),
    "listed_document": LetterTextSpec(False, _ITEM_DOC),
    "allowed_ground_a": LetterTextSpec(True, _ITEM),
    "allowed_ground_b": LetterTextSpec(True, _ITEM, ("ground_b_documents",)),
    "allowed_ground_c": LetterTextSpec(True, _ITEM, ("ground_c_address",)),
    "allowed_ground_d": LetterTextSpec(True, _ITEM, ("ground_d_clarification",)),
    "should_not_be_sought": LetterTextSpec(False, frozenset({"item", "para", "document"})),
    "query_should_not_be_raised": LetterTextSpec(False, frozenset({"item", "para"})),
    "unlisted_document": LetterTextSpec(True, _ITEM),
    "needs_ca": LetterTextSpec(False, _ITEM, ("with_ca",)),
    "not_on_their_path": LetterTextSpec(False, _ITEM, ("with_ca",)),
    "closing": LetterTextSpec(True, frozenset()),
    "signature": LetterTextSpec(False, frozenset(), ("applicant_name",)),
}
# What to attach, in the person's language.
REPLY_CHECKLIST: dict[str, frozenset[str]] = {
    "attach_document": _ITEM_DOC,  # listed_document
    "clear_copy": _ITEM,  # allowed_ground_a
    "address_documents": _ITEM,  # allowed_ground_b
    "address_proof": _ITEM,  # allowed_ground_c
    "from_your_list": _ITEM_DOC,  # should_not_be_sought, query_should_not_be_raised
}
# One per kind of [bracketed blank] in the letter, in the person's language.
REPLY_OPEN_ITEMS: dict[str, OpenItemSpec] = {
    "reference_no": OpenItemSpec(frozenset(), False),
    "applicant_name": OpenItemSpec(frozenset(), False),
    "ground_b_documents": OpenItemSpec(_ITEM, False),
    "ground_c_address": OpenItemSpec(_ITEM, False),
    "ground_d_clarification": OpenItemSpec(_ITEM, True),
    "with_ca": OpenItemSpec(_ITEM, True),
}
# Document check: one headline per verdict, and the findings with their {names}. Only given
# details ({name}) and type labels ({accepted}) go in: never anything read from a document.
DOCUMENT_VERDICTS = ("OK", "FIX", "CHECK", "ASK_CA")
# Texts the UI shows around the uploads (no {names}): the photo tip above the list, the line
# under it that the check only helps, and, in place of the buttons, the line for an upload
# the check does not cover (no documents.yaml entry).
DOCUMENT_TIPS = ("upload", "final_say", "not_checked")
# Why a file was not checked (no {names}): not a JPEG / PNG / PDF that can be opened, or over
# the size limit. No call is made for either.
DOCUMENT_REFUSALS = ("wrong_file", "too_big")
# documents.whose: whose name a document must show, said without the name (one per
# DOCUMENT_DETAILS key), for {whose} in a finding. A result text never contains a name.
DOCUMENT_FINDINGS: dict[str, frozenset[str]] = {
    "not_legible": frozenset(),
    "maybe_unclear": frozenset(),
    "doc_small": frozenset(),
    "wrong_type": frozenset({"accepted"}),
    "name_missing": frozenset({"whose"}),  # documents.whose: never a name itself
    "name_spelling": frozenset({"whose"}),  # documents.whose, as for name_missing
    "no_name_seen": frozenset(),
    "old_date": frozenset(),
    "no_date": frozenset(),
    "odd_date": frozenset(),
    "instructions_in_document": frozenset(),
    "reading_unclear": frozenset(),
}

# Exact phrases a banned-word check skips, each only in the one text named. NFC-compared.
# The 8(vi) phrase quotes CBIC Instruction 03/2025 word for word, in the letter to the officer.
# The handoff note names the app itself ("Manzoor"/"मंज़ूर" is also a banned approval word),
# only in the sentence that says it sends nothing.
ALLOWED_PHRASES: dict[tuple[str, str], str] = {
    ("reply.letter.unlisted_document", "en"): (
        "approval of the concerned Deputy/Assistant Commissioner"
    ),
    ("handoff.note", "hi"): "Manzoor kuch bhi kahin nahi bhejta.",
    ("handoff.note", "hi_deva"): "मंज़ूर कुछ भी कहीं नहीं भेजता।",
    ("handoff.note", "en"): "Manzoor does not send anything anywhere.",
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


def _text_entries(keys: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(keys),
        "properties": {key: {"$ref": "#/$defs/text"} for key in keys},
    }


MESSAGES_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "system",
        "questions",
        "explanations",
        "notice",
        "reply",
        "speech",
        "documents",
        "preflight",
        "whatif",
        "handoff",
    ],
    "properties": {
        "handoff": {
            "type": "object",
            "additionalProperties": False,
            "required": [*HANDOFF_TEXTS, "pathways"],
            "properties": {
                **{key: {"$ref": "#/$defs/text"} for key in HANDOFF_TEXTS},
                # clause -> the pathway it sets, in plain English, for the CA brief (English
                # only, like the brief): one for every clause a CONFIRMED rule cites
                "pathways": {"type": "object", "minProperties": 1, "additionalProperties": _TEXT},
            },
        },
        "whatif": {
            "type": "object",
            "additionalProperties": False,
            "required": [*WHATIF_TEXTS, "facts", "examples"],
            "properties": {
                **{key: {"$ref": "#/$defs/text"} for key in WHATIF_TEXTS},
                # fact -> its short label, and short value labels where the answer label is
                # long ("true" / "false" or the enum value); every bool and enum fact
                "facts": {
                    "type": "object",
                    "additionalProperties": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["label"],
                        "properties": {
                            "label": {"$ref": "#/$defs/text"},
                            "values": {
                                "type": "object",
                                "minProperties": 1,
                                "additionalProperties": {"$ref": "#/$defs/text"},
                            },
                        },
                    },
                },
                # fact -> value -> an example question; the order is the chip order
                "examples": {
                    "type": "object",
                    "additionalProperties": {
                        "type": "object",
                        "minProperties": 1,
                        "additionalProperties": {"$ref": "#/$defs/text"},
                    },
                },
            },
        },
        "preflight": {
            "type": "object",
            "additionalProperties": False,
            "required": list(PREFLIGHT_TEXTS),
            "properties": {key: {"$ref": "#/$defs/text"} for key in PREFLIGHT_TEXTS},
        },
        "documents": {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "details",
                "types",
                "verdicts",
                "findings",
                "tips",
                "refusals",
                "whose",
            ],
            "properties": {
                "details": _text_entries(dict.fromkeys(DOCUMENT_DETAILS)),
                "types": _text_entries(dict.fromkeys(DOC_TYPES)),
                "verdicts": _text_entries(dict.fromkeys(DOCUMENT_VERDICTS)),
                "findings": _text_entries(DOCUMENT_FINDINGS),
                "tips": _text_entries(dict.fromkeys(DOCUMENT_TIPS)),
                "refusals": _text_entries(dict.fromkeys(DOCUMENT_REFUSALS)),
                "whose": _text_entries(dict.fromkeys(DOCUMENT_DETAILS)),
            },
        },
        "speech": {
            "type": "object",
            "additionalProperties": False,
            "required": list(SPEECH_TEXTS),
            "properties": {key: {"$ref": "#/$defs/text"} for key in SPEECH_TEXTS},
        },
        "reply": {
            "type": "object",
            "additionalProperties": False,
            "required": ["draft_notice", "letter", "checklist", "open_items"],
            "properties": {
                "draft_notice": {"$ref": "#/$defs/text"},
                "letter": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": list(REPLY_LETTER),
                    "properties": {
                        key: {
                            "$ref": "#/$defs/cited_letter_text"
                            if spec.has_cite
                            else "#/$defs/letter_text"
                        }
                        for key, spec in REPLY_LETTER.items()
                    },
                },
                "checklist": _text_entries(REPLY_CHECKLIST),
                "open_items": _text_entries(REPLY_OPEN_ITEMS),
            },
        },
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
        "letter_text": {
            "type": "object",
            "additionalProperties": False,
            "required": ["en"],
            "properties": {"en": _TEXT},
        },
        "cited_letter_text": {
            "type": "object",
            "additionalProperties": False,
            "required": ["cite", "en"],
            "properties": {"cite": _TEXT, "en": _TEXT},
        },
        "cited_text": {
            "type": "object",
            "additionalProperties": False,
            "required": ["cite", *_LANGS],
            "properties": {"cite": _TEXT, **_TEXT_FIELDS},
        },
    },
}
