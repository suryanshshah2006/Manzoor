"""The brief's HTML page and WhatsApp text, from hand-made Handoff values."""

from types import MappingProxyType

import pytest

from manzoor_agents import Handoff
from manzoor_agents.handoff import DocumentLine, FactLine, Group, OpenItem, Quote
from manzoor_api.handoff_page import (
    MAX_TEXT_CHARS,
    TEXT_FOOTER,
    page_csp,
    render_html,
    render_text,
)

QUOTE = Quote("Para 6A(iii)", "For premises not covered under (i) and (ii) above ...")
PATHWAY = Quote("Para 6A(iii)", "Premises of a spouse, used with the owner's consent")


def brief(**changes) -> Handoff:
    base = {
        "outcome": "The rules decided the pathway from the applicant's answers.",
        "pathway": (PATHWAY,),
        "required": ("Consent letter",),
        "names": (),
        "open_items": (OpenItem("Consent letter: ask a CA", "Detail.", (QUOTE,)),),
        "facts": (FactLine("Whose is the place?", "My spouse's", None),),
        "documents": (DocumentLine("Consent letter", "Not uploaded yet", None, ()),),
        "preflight": None,
        "notice": None,
        "reply": None,
        "source": "CBIC Instruction No. 03/2025-GST",
        "footer": "Not legal advice. Nothing has been submitted. Session date: 30 Dec 2026.",
        "session_date": "30 Dec 2026",
        "counts": MappingProxyType({"Not uploaded yet": 1}),
    }
    return Handoff(**{**base, **changes})


def test_every_value_is_escaped() -> None:
    html = render_html(brief(names=(("Owner", "<script>x</script>"),)), "n0nce")
    assert "<script>x</script>" not in html and "&lt;script&gt;x&lt;/script&gt;" in html


def test_empty_sections_say_so() -> None:
    empty = {"pathway": (), "required": (), "counts": MappingProxyType({})}
    html = render_html(brief(open_items=(), documents=(), **empty), "n")
    assert "No pathway was decided.</p>" in html and "Required documents" not in html
    assert "No open item: nothing here is left for a CA." in html
    assert "No pathway was decided, so no upload list exists." in html
    assert "The pre-flight check was not run." in html and "No REG-03 notice was checked." in html
    text = render_text(brief(open_items=(), documents=(), **empty))
    assert "Open items: none" in text and "Documents:" not in text
    assert "Pathway" not in text and "Required documents" not in text


def test_the_pathway_and_its_documents_come_first() -> None:
    other = Quote("Para 6A(vi)", "In an SEZ")
    two = brief(pathway=(PATHWAY, other), required=("Consent letter", "SEZ <papers>"))
    html = render_html(two, "n")
    top = html.index('<section class="pathway"><h2>Decided pathway</h2>')
    assert top < html.index("a. Why this came to you")
    assert "<p><strong>Premises of a spouse, used with the owner&#x27;s consent</strong> " in html
    assert "(Para 6A(iii))</p>" in html and "<strong>In an SEZ</strong> (Para 6A(vi))" in html
    assert "<h3>Required documents</h3><ul>\n<li>Consent letter</li>" in html
    assert "<li>SEZ &lt;papers&gt;</li>" in html
    lines = render_text(two).splitlines()
    assert lines[2] == (
        "Pathway: Premises of a spouse, used with the owner's consent (Para 6A(iii)); "
        "In an SEZ (Para 6A(vi))."
    )
    assert lines[3] == "Required documents: Consent letter; SEZ <papers>."


def test_our_reading_is_labelled_as_ours_and_the_summary_names_both_paras() -> None:
    neighbour = Quote("Para 6A(i)", "In case of owned premises ...")
    item = OpenItem(
        "Original paper copies: The rules leave this UNRESOLVED",
        "What the applicant was told: “…”",
        (neighbour, QUOTE),
        "6A(i) says <this>; 6A(iii) does not.",
        "Original paper copies: CBIC unclear for this path",
    )
    html = render_html(brief(open_items=(item,)), "n")
    reading = (
        '<p class="reading"><strong>Manzoor&#x27;s reading, not CBIC&#x27;s words:</strong> '
        "6A(i) says &lt;this&gt;; 6A(iii) does not.</p>"
    )
    assert reading in html
    assert html.index(reading) < html.index("<cite>Para 6A(i)</cite>")
    assert html.index("<cite>Para 6A(i)</cite>") < html.index("<cite>Para 6A(iii)</cite>")
    assert "Original paper copies: The rules leave this UNRESOLVED" in html
    text = render_text(brief(open_items=(item,)))
    assert "1. Original paper copies: CBIC unclear for this path (Para 6A(i), 6A(iii))" in text
    assert "UNRESOLVED" not in text and "reading" not in text
    plain = render_html(brief(), "n")  # no reading: no label
    assert 'class="reading"' not in plain


def test_an_item_no_rule_matched_says_no_paragraph_covers_it() -> None:
    item = OpenItem("Rent agreement: the rules leave this UNRESOLVED", "No rule.", ())
    html = render_html(brief(open_items=(item,)), "n")
    assert "No paragraph covers this." in html
    assert "(no paragraph)" in render_text(brief(open_items=(item,)))


def test_preflight_notice_and_a_draft_with_or_without_blanks() -> None:
    groups = (Group("Will likely be asked", ("Consent letter: missing",)),)
    html = render_html(
        brief(preflight=groups, notice=("Item 1: Asks for a document.",), reply=("Letter.",)), "n"
    )
    assert "Will likely be asked" in html and "Item 1: Asks for a document." in html
    assert "<pre>Letter.</pre>" in html and "To fill in" not in html
    html = render_html(brief(reply=("Letter.", "To fill in: the date")), "n")
    assert "<li>To fill in: the date</li>" in html


def test_findings_are_listed_under_the_verdict() -> None:
    doc = DocumentLine("Consent letter", "Uploaded and checked", "Needs a fix", ("Blurred.",))
    assert "Needs a fix<ul><li>Blurred.</li></ul>" in render_html(brief(documents=(doc,)), "n")


def items(count: int) -> tuple[OpenItem, ...]:
    return tuple(
        OpenItem(f"Notice item {n}: could not be matched to any listed ground", "x", (QUOTE,))
        for n in range(1, count + 1)
    )


DOCS = tuple(f"Document number {n} with a long plain English name" for n in range(1, 21))
WIDE = (Quote("Para 6A(iii)", "A pathway label " + "very " * 300 + "long"),)


@pytest.mark.parametrize("count", [0, 1, 3, 4, 12, 40, 200])
@pytest.mark.parametrize("docs", [("Consent letter",), DOCS])
@pytest.mark.parametrize("pathway", [(PATHWAY,), (), WIDE])
def test_the_summary_never_fails_and_is_always_under_the_limit(count, docs, pathway) -> None:
    text = render_text(brief(open_items=items(count), required=docs, pathway=pathway))
    assert len(text) < MAX_TEXT_CHARS
    assert text.startswith("CA brief: GST registration (REG-01), proprietorship\n")
    assert text.endswith(f"{TEXT_FOOTER}\nSession date: 30 Dec 2026.")
    assert f"Open items: {count}" in text if count else "Open items: none" in text


def test_a_short_case_is_shown_in_full() -> None:
    text = render_text(brief(open_items=items(2)))
    assert "Required documents: Consent letter." in text
    assert "1. Notice item 1" in text and "2. Notice item 2" in text and "more" not in text


def test_the_document_list_is_shortened_first() -> None:
    text = render_text(brief(open_items=items(3), required=DOCS))
    assert len("; ".join(DOCS)) > MAX_TEXT_CHARS - 200  # the full list cannot fit
    assert "Required documents: 20 documents (see the brief)." in text
    assert "Document number" not in text
    assert [n for n in range(1, 4) if f"{n}. Notice item {n}:" in text] == [1, 2, 3]
    one = render_text(brief(open_items=items(3), required=(DOCS[0] * 30,)))
    assert "Required documents: 1 document (see the brief)." in one


def test_then_the_open_items_are_cut_to_the_first_three() -> None:
    text = render_text(brief(open_items=items(40)))
    assert "Required documents: 1 document (see the brief)." in text  # step 1 came first
    assert "3. Notice item 3:" in text and "4. Notice item 4:" not in text
    assert "Open items: 40\n1. Notice item 1" in text
    assert "and 37 more (see the brief).\n" in text
    # few items, a long document list: only the list is shortened
    few = render_text(brief(open_items=items(4), required=DOCS))
    assert "4. Notice item 4:" in few and "20 documents (see the brief)" in few


def test_last_resorts_count_the_items_then_cut_the_pathway() -> None:
    long_items = tuple(OpenItem("Item " + "x" * 300, "d", (QUOTE,)) for _ in range(5))
    text = render_text(brief(open_items=long_items))
    assert "Open items: 5\nEach is in the brief." in text and "1. Item" not in text
    text = render_text(brief(pathway=WIDE, open_items=items(5)))
    pathway = text.splitlines()[2]
    assert pathway.startswith("Pathway: A pathway label very very") and pathway.endswith("…")
    assert "Each is in the brief." in text and len(text) == MAX_TEXT_CHARS - 1


def test_the_page_csp_allows_only_its_own_nonce() -> None:
    csp = page_csp("abc")
    assert "style-src 'nonce-abc'" in csp and "script-src 'nonce-abc'" in csp
    assert "default-src 'none'" in csp and "'self'" not in csp
