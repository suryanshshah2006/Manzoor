"""clauses.yaml: generated from docs/sources.md, verbatim, and complete for every cited clause."""

import subprocess
import sys
from pathlib import Path

import pytest
from rules_helpers import eq, rule, write_journey

from manzoor_rules import (
    CLAUSES_FILE,
    JOURNEYS_DIR,
    JourneyLoadError,
    load_clauses,
    load_document_rules,
    load_journey,
)

REPO = Path(__file__).resolve().parents[2]
PPOB_DIR = JOURNEYS_DIR / "gst_registration_proprietorship"
SOURCES_MD = REPO / "docs" / "sources.md"
GENERATOR = REPO / "tools" / "gen_clauses.py"


@pytest.fixture(scope="module")
def clauses():
    return load_clauses(PPOB_DIR, load_journey(PPOB_DIR))


def _sources_text() -> str:
    """sources.md with the blockquote markers dropped and all whitespace single spaces."""
    lines = SOURCES_MD.read_text(encoding="utf-8").splitlines()
    return " ".join(" ".join(line.lstrip(">").strip() for line in lines).split())


def test_generator_output_is_byte_identical_to_committed_clauses_yaml(tmp_path: Path) -> None:
    out = tmp_path / CLAUSES_FILE
    subprocess.run([sys.executable, str(GENERATOR), str(out)], check=True, capture_output=True)
    assert out.read_bytes() == (PPOB_DIR / CLAUSES_FILE).read_bytes(), (
        "clauses.yaml is out of date or was edited by hand: run python tools/gen_clauses.py"
    )


def test_every_clause_text_is_verbatim_from_sources_md(clauses) -> None:
    sources = _sources_text()
    for clause, text in clauses.texts.items():
        assert len(text) > 80, clause  # a whole paragraph, not a fragment
        assert " ".join(text.split()) in sources, clause


def test_every_clause_has_its_heading_in_s1(clauses) -> None:
    headings = SOURCES_MD.read_text(encoding="utf-8").splitlines()
    for clause in clauses.texts:
        assert any(h.startswith(f"### {clause} — ") for h in headings), clause


def test_every_cited_clause_has_a_text(clauses) -> None:
    journey = load_journey(PPOB_DIR)
    cited = {clause for r in journey.rules for clause in r.clauses}  # with a reason's path clause
    cited |= {r.source.clause for r in load_document_rules(PPOB_DIR, journey).values()}
    assert "Para 6A(iii)" in cited
    assert cited <= set(clauses.texts)
    assert "Para 8(v)" in clauses.texts  # the grounds for a query: an unclear notice demand


def test_the_source_is_s1(clauses) -> None:
    assert (clauses.title, clauses.url, clauses.retrieved_on) == (
        "CBIC Instruction No. 03/2025-GST",
        "https://cbic-gst.gov.in/pdf/ins-gst-no-03-2025.pdf",
        "2026-12-27",
    )


def _write(folder: Path, body: str) -> Path:
    (folder / CLAUSES_FILE).write_text(body, encoding="utf-8")
    return folder


SOURCE = 'source: {title: "T", url: "https://x.example", retrieved_on: "2026-01-01"}\n'


def test_a_missing_clause_is_refused(tmp_path: Path) -> None:
    folder = write_journey(tmp_path / "j")
    _write(folder, SOURCE + 'clauses: {"Para 1": "Some words."}\n')
    with pytest.raises(JourneyLoadError, match="no text for clause"):
        load_clauses(folder, load_journey(folder))


@pytest.mark.parametrize(
    "body",
    [
        'clauses: {"Para 1": "Some words."}\n',  # no source
        SOURCE + "clauses: {}\n",
        SOURCE + 'clauses: {"Para 1": 7}\n',
        SOURCE + 'clauses: {"Para 1": ""}\n',
    ],
)
def test_a_malformed_file_is_refused(tmp_path: Path, body: str) -> None:
    folder = write_journey(tmp_path / "j")
    _write(folder, body)
    with pytest.raises(JourneyLoadError):
        load_clauses(folder, load_journey(folder))


def test_a_toy_journey_loads_with_its_clause(tmp_path: Path) -> None:
    folder = write_journey(tmp_path / "j")
    clause = load_journey(folder).rules[0].source.clause
    _write(folder, SOURCE + f'clauses: {{"{clause}": "Some words."}}\n')
    assert load_clauses(folder, load_journey(folder)).texts == {clause: "Some words."}


def test_every_clause_of_an_unresolved_reason_needs_a_text(tmp_path: Path) -> None:
    reason = {"clauses": ["TOY - not real law", "Toy 2"], "reading": "x"}
    marked = {**rule("r1", "req1", eq("a", True), "UNRESOLVED"), "unresolved_reason": reason}
    folder = write_journey(tmp_path / "j", rules=[marked])
    _write(folder, SOURCE + 'clauses: {"TOY - not real law": "Some words."}\n')
    with pytest.raises(JourneyLoadError, match="no text for clause 'Toy 2'"):
        load_clauses(folder, load_journey(folder))
    _write(folder, SOURCE + 'clauses: {"TOY - not real law": "Words.", "Toy 2": "More."}\n')
    assert set(load_clauses(folder, load_journey(folder)).texts) == {"TOY - not real law", "Toy 2"}
