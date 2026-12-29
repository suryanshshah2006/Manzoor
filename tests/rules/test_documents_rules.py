"""documents.yaml: which documents fit which requirement. Loading, checks, and the PPOB pack."""

import re
from pathlib import Path

import pytest
import yaml
from rules_helpers import source, write_journey

from manzoor_rules import (
    DOC_TYPES,
    DOCUMENTS_FILE,
    JOURNEYS_DIR,
    ImageQuality,
    JourneyLoadError,
    load_document_rules,
    load_image_quality,
    load_journey,
)

PPOB_DIR = JOURNEYS_DIR / "gst_registration_proprietorship"
SOURCES = Path(__file__).resolve().parents[2] / "docs" / "sources.md"


@pytest.fixture(scope="module")
def ppob():
    return load_document_rules(PPOB_DIR, load_journey(PPOB_DIR))


def test_every_quote_is_word_for_word_in_the_sources(ppob) -> None:
    lines = SOURCES.read_text(encoding="utf-8").splitlines()
    sources = " ".join(" ".join(re.sub(r"^>\s?", "", line) for line in lines).split())
    for rule in ppob.values():
        assert " ".join(rule.quote.split()) in sources, rule.requirement_id


def test_ramesh_6a_iii_documents(ppob) -> None:
    owner = ppob["ownership_proof_consenter"]
    assert owner.accepts == (
        "property_tax_receipt",
        "municipal_khata",
        "electricity_bill",
        "water_bill",
    )
    assert owner.names == ("owner_name",) and owner.latest == ("property_tax_receipt",)
    assert owner.cite == "CBIC Instruction 03/2025, para 6A(iii)"
    assert ppob["consent_letter"].accepts == ("consent_letter",)
    assert ppob["identity_proof_consenter"].accepts == ("identity_document",)
    assert ppob["ownership_proof_applicant"].names == ("applicant_name",)
    assert ppob["ownership_proof_applicant"].source.clause == "Para 6A(i)"


def test_cites_are_in_the_style_of_the_item_cites(ppob) -> None:
    """One cite style on the page: a document's cite is the one messages.yaml gives every
    explanation of the same clause."""
    journey = load_journey(PPOB_DIR)
    for rule in ppob.values():
        para = rule.source.clause.removeprefix("Para ")
        assert rule.cite == f"CBIC Instruction 03/2025, para {para}", rule.requirement_id
        clauses = {
            r.source.clause for r in journey.rules if r.requirement_id == rule.requirement_id
        }
        assert rule.source.clause in clauses, rule.requirement_id


def test_every_rule_names_a_real_requirement_and_cites_cbic(ppob) -> None:
    journey = load_journey(PPOB_DIR)
    for rule in ppob.values():
        assert rule.requirement_id in journey.requirement_ids
        assert rule.source.url == "https://cbic-gst.gov.in/pdf/ins-gst-no-03-2025.pdf"
        assert "other" not in rule.accepts and set(rule.latest) <= set(rule.accepts)


def entry(**overrides):
    base = {
        "accepts": ["water_bill"],
        "names": ["owner_name"],
        "latest": [],
        "quote": "q",
        "cite": "TOY, TOY - not real law",
        "source": source(),
    }
    return {**base, **overrides}


QUALITY = {
    "min_side_px": 600,
    "blurred_below": 50,
    "unclear_below": 1000,
    "min_page_fraction": 0.13,
    "min_line_height_px": 8,
}


def load(tmp_path: Path, requirements, quality=None):
    folder = write_journey(tmp_path / "j")
    doc = None
    if not isinstance(requirements, str):
        doc = {"image_quality": quality or QUALITY, "requirements": requirements}
    text = requirements if doc is None else yaml.safe_dump(doc)
    (folder / DOCUMENTS_FILE).write_text(text, encoding="utf-8")
    return load_document_rules(folder, load_journey(folder))


def test_a_valid_file_loads(tmp_path: Path) -> None:
    rules = load(tmp_path, {"req1": entry(names=[], latest=["water_bill"])})
    assert rules["req1"].names == () and rules["req1"].latest == ("water_bill",)


@pytest.mark.parametrize(
    ("requirements", "expected"),
    [
        ({"ghost": entry()}, "requirement 'ghost' is not a requirement of rules.yaml"),
        (
            {"req1": entry(latest=["property_tax_receipt"])},
            "latest 'property_tax_receipt' is not one of its accepted types",
        ),
        ({"req1": entry(source=source(retrieved_on="2026-02-30"))}, "is not a real date"),
        (
            {"req1": entry(cite="CBIC Instruction 03/2025, para 6A(i)")},
            "cite 'CBIC Instruction 03/2025, para 6A(i)' does not end with its clause",
        ),
        ({"req1": entry(accepts=["other"])}, "is not one of"),  # "other" never fits
        ({"req1": entry(accepts=[])}, "should be non-empty"),
        ({"req1": entry(names=["pan_number"])}, "is not one of"),
        # two names at most (there are only two details), never the same one twice
        ({"req1": entry(names=["owner_name", "applicant_name", "owner_name"])}, "is too long"),
        ({"req1": entry(names=["owner_name", "owner_name"])}, "has non-unique elements"),
        ({"req1": {k: v for k, v in entry().items() if k != "source"}}, "'source' is a required"),
        ({}, "should be non-empty"),
        ("requirements: [", "invalid YAML"),
    ],
)
def test_refuses_bad_files(tmp_path: Path, requirements, expected: str) -> None:
    with pytest.raises(JourneyLoadError, match=re.escape(expected)):
        load(tmp_path, requirements)


def test_a_pack_without_the_file_is_refused(tmp_path: Path) -> None:
    folder = write_journey(tmp_path / "j")
    with pytest.raises(JourneyLoadError, match="cannot read file"):
        load_document_rules(folder, load_journey(folder))


def test_the_ppob_image_quality_thresholds() -> None:
    assert load_image_quality(PPOB_DIR) == ImageQuality(600, 50, 1000, 0.13, 8)


def write(tmp_path: Path, quality) -> Path:
    load(tmp_path, {"req1": entry()}, quality)  # the requirements are fine
    return tmp_path / "j"


def test_image_quality_loads(tmp_path: Path) -> None:
    quality = load_image_quality(write(tmp_path, {**QUALITY, "blurred_below": 12.5}))
    assert quality == ImageQuality(600, 12.5, 1000, 0.13, 8)


@pytest.mark.parametrize(
    ("quality", "expected"),
    [
        ({**QUALITY, "blurred_below": 1000}, "blurred_below must be under unclear_below"),
        ({**QUALITY, "blurred_below": 2000}, "blurred_below must be under unclear_below"),
        ({**QUALITY, "min_side_px": 0}, "less than the minimum of 1"),
        ({**QUALITY, "min_side_px": 600.5}, "is not of type 'integer'"),
        ({**QUALITY, "unclear_below": 0}, "less than or equal to the minimum of 0"),
        ({**QUALITY, "sharpen": True}, "Additional properties are not allowed"),
        ({"min_side_px": 600, "blurred_below": 50}, "'unclear_below' is a required"),
        ({**QUALITY, "min_page_fraction": 1.5}, "greater than the maximum of 1"),
        ({**QUALITY, "min_page_fraction": 0}, "less than or equal to the minimum of 0"),
        ({**QUALITY, "min_line_height_px": -1}, "less than or equal to the minimum of 0"),
    ],
)
def test_bad_image_quality_is_refused(tmp_path: Path, quality, expected: str) -> None:
    folder = write_journey(tmp_path / "j")
    doc = {"image_quality": quality, "requirements": {"req1": entry()}}
    (folder / DOCUMENTS_FILE).write_text(yaml.safe_dump(doc), encoding="utf-8")
    with pytest.raises(JourneyLoadError, match=re.escape(expected)):
        load_image_quality(folder)


def test_documents_yaml_needs_image_quality(tmp_path: Path) -> None:
    folder = write_journey(tmp_path / "j")
    doc = {"requirements": {"req1": entry()}}
    (folder / DOCUMENTS_FILE).write_text(yaml.safe_dump(doc), encoding="utf-8")
    with pytest.raises(JourneyLoadError, match="'image_quality' is a required property"):
        load_image_quality(folder)


def test_doc_types_end_with_other() -> None:
    assert DOC_TYPES[-1] == "other" and len(set(DOC_TYPES)) == len(DOC_TYPES)
