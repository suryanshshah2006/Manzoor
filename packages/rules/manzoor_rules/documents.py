"""Load and check a journey's documents.yaml: which kinds of document fit each requirement.

Deterministic data, cited like rules.yaml: for each requirement it lists the document types
that fit it (as the source lists them), the plain-text details (names) the document must show,
and the types for which the source asks for the latest one. Also the image-quality thresholds
(image_quality): calibrated on the synthetic samples, not taken from any source. The document check
(manzoor_agents.documents) applies it; nothing here reads a document or calls an LLM.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from jsonschema import Draft202012Validator

from manzoor_rules.errors import JourneyLoadError
from manzoor_rules.loader import _is_real_date, _read_yaml, _schema_problems
from manzoor_rules.model import Journey, Source
from manzoor_rules.schema import DOCUMENTS_SCHEMA

DOCUMENTS_FILE = "documents.yaml"

_VALIDATOR = Draft202012Validator(DOCUMENTS_SCHEMA)


@dataclass(frozen=True)
class DocumentRule:
    """What a document for one requirement must be.

    accepts: the document types that fit (DOC_TYPES, never "other").
    names: the DOCUMENT_DETAILS whose value the document must show (e.g. owner_name).
    latest: the accepted types for which the source asks for the latest one.
    quote: the words of the source this is read from, verbatim (docs/sources.md).
    cite: the cite shown, in the style of messages.yaml ("CBIC Instruction 03/2025, para
    6A(iii)"); it ends with the source's clause."""

    requirement_id: str
    accepts: tuple[str, ...]
    names: tuple[str, ...]
    latest: tuple[str, ...]
    quote: str
    cite: str
    source: Source


@dataclass(frozen=True)
class ImageQuality:
    """Thresholds for the deterministic image check (PNG / JPEG), run before any reading.
    An image whose shorter side is under min_side_px, or whose sharpness is under
    blurred_below, is not legible (FIX); under unclear_below it may be unclear (CHECK). A page
    covering under min_page_fraction of the image, or text lines under min_line_height_px
    tall, look small in the photo (CHECK)."""

    min_side_px: int
    blurred_below: float
    unclear_below: float
    min_page_fraction: float
    min_line_height_px: float


def load_image_quality(path: str | Path) -> ImageQuality:
    """<path>/documents.yaml's image_quality. Raises JourneyLoadError if the file does not
    match the schema or blurred_below is not under unclear_below."""
    doc = _read_yaml(Path(path) / DOCUMENTS_FILE)
    problems = _schema_problems(DOCUMENTS_FILE, doc, _VALIDATOR)
    if problems:
        raise JourneyLoadError(problems)
    raw = doc["image_quality"]
    if not raw["blurred_below"] < raw["unclear_below"]:
        raise JourneyLoadError(
            [f"{DOCUMENTS_FILE}: image_quality.blurred_below must be under unclear_below"]
        )
    return ImageQuality(
        raw["min_side_px"],
        raw["blurred_below"],
        raw["unclear_below"],
        raw["min_page_fraction"],
        raw["min_line_height_px"],
    )


def load_document_rules(path: str | Path, journey: Journey) -> Mapping[str, DocumentRule]:
    """<path>/documents.yaml, by requirement id. Raises JourneyLoadError listing every problem:
    an unknown requirement, a `latest` type it does not accept, a date that is not real."""
    doc = _read_yaml(Path(path) / DOCUMENTS_FILE)
    problems = _schema_problems(DOCUMENTS_FILE, doc, _VALIDATOR)
    if problems:
        raise JourneyLoadError(problems)
    rules: dict[str, DocumentRule] = {}
    for requirement_id, raw in doc["requirements"].items():
        where = f"{DOCUMENTS_FILE}: requirement {requirement_id!r}"
        if requirement_id not in journey.requirement_ids:
            problems.append(f"{where} is not a requirement of rules.yaml")
        problems += [
            f"{where}: latest {kind!r} is not one of its accepted types"
            for kind in raw["latest"]
            if kind not in raw["accepts"]
        ]
        src = raw["source"]
        if not raw["cite"].casefold().endswith(", " + src["clause"].casefold()):
            problems.append(
                f"{where}: cite {raw['cite']!r} does not end with its clause {src['clause']!r}"
            )
        if not _is_real_date(src["retrieved_on"]):
            problems.append(
                f"{where}: source.retrieved_on {src['retrieved_on']!r} is not a real date"
            )
        rules[requirement_id] = DocumentRule(
            requirement_id=requirement_id,
            accepts=tuple(raw["accepts"]),
            names=tuple(raw["names"]),
            latest=tuple(raw["latest"]),
            quote=raw["quote"],
            cite=raw["cite"],
            source=Source(src["title"], src["clause"], src["url"], src["retrieved_on"]),
        )
    if problems:
        raise JourneyLoadError(problems)
    return MappingProxyType(rules)
