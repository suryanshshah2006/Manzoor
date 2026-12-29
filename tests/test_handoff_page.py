"""The brief's HTML page and WhatsApp text, from hand-made Handoff values."""

from types import MappingProxyType

import pytest

from manzoor_agents import Handoff
from manzoor_agents.handoff import DocumentLine, FactLine, Group, OpenItem, Quote
from manzoor_api.handoff_page import MAX_TEXT_CHARS, page_csp, render_html, render_text

QUOTE = Quote("Para 6A(iii)", "For premises not covered under (i) and (ii) above ...")


def brief(**changes) -> Handoff:
    base = {
        "outcome": "The rules decided the pathway from the applicant's answers.",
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
    html = render_html(brief(open_items=(), documents=(), counts=MappingProxyType({})), "n")
    assert "No open item: nothing here is left for a CA." in html
    assert "No pathway was decided, so no upload list exists." in html
    assert "The pre-flight check was not run." in html and "No REG-03 notice was checked." in html
    text = render_text(brief(open_items=(), documents=(), counts=MappingProxyType({})))
    assert "Open items: none" in text and "Documents:" not in text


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


@pytest.mark.parametrize("count", [1, 12, 40, 200])
def test_the_summary_is_always_under_the_limit_and_counts_what_did_not_fit(count) -> None:
    items = tuple(
        OpenItem(f"Notice item {n}: could not be matched to any listed ground", "x", (QUOTE,))
        for n in range(1, count + 1)
    )
    text = render_text(brief(open_items=items))
    assert len(text) < MAX_TEXT_CHARS
    shown = text.count("Notice item ")
    if shown < count:
        assert f"+{count - shown} more in the full file." in text
    assert text.endswith("Session date: 30 Dec 2026.")


def test_the_page_csp_allows_only_its_own_nonce() -> None:
    csp = page_csp("abc")
    assert "style-src 'nonce-abc'" in csp and "script-src 'nonce-abc'" in csp
    assert "default-src 'none'" in csp and "'self'" not in csp
