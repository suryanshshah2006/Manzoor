"""The CA handoff brief as a print-ready HTML page (A4) and as a short text for WhatsApp.

Both come only from a manzoor_agents Handoff: every value is escaped, the page loads nothing
from anywhere, and its one script (the print button) and its styles carry a per-response
nonce, which the page's own Content-Security-Policy allows and nothing else.
"""

from __future__ import annotations

from html import escape

from manzoor_agents import Handoff
from manzoor_agents.handoff import NOT_RECORDED

MAX_TEXT_CHARS = 1200  # the WhatsApp summary is always under this
TITLE = "Case brief for a CA: GST registration (FORM GST REG-01), proprietorship"
TEXT_FOOTER = (
    "Prepared from the applicant's own answers. Not legal advice. Nothing has been submitted."
)


def page_csp(nonce: str) -> str:
    """Nothing may load; only this page's own style and script, by nonce."""
    return (
        f"default-src 'none'; style-src 'nonce-{nonce}'; script-src 'nonce-{nonce}'; "
        "img-src 'none'; connect-src 'none'; base-uri 'none'; form-action 'none'; "
        "frame-ancestors 'none'"
    )


_CSS = """
@page { size: A4; margin: 16mm 15mm 18mm; }
* { box-sizing: border-box; }
body { margin: 0; color: #1f1d1a; background: #f4f1ea;
  font: 10.5pt/1.5 Georgia, "Times New Roman", serif; }
main { max-width: 190mm; margin: 0 auto; padding: 14mm 12mm; background: #fff; }
header { border-bottom: 2px solid #1f1d1a; padding-bottom: 6pt; margin-bottom: 10pt; }
h1 { font-size: 15pt; margin: 0 0 4pt; }
h2 { font-size: 11.5pt; text-transform: uppercase; letter-spacing: .06em; margin: 16pt 0 6pt;
  border-bottom: 1px solid #c9c2b4; padding-bottom: 2pt; break-after: avoid; }
p { margin: 3pt 0; }
.meta, .muted { color: #5b554b; }
.toolbar { text-align: right; margin-bottom: 8pt; }
button { font: inherit; padding: 4pt 12pt; border: 1px solid #1f1d1a; background: #fff;
  border-radius: 3pt; cursor: pointer; }
.item { border-left: 3px solid #b08a2e; padding: 2pt 0 2pt 9pt; margin: 8pt 0;
  break-inside: avoid; }
.item h3 { font-size: 10.5pt; margin: 0 0 2pt; }
h3 { font-size: 10.5pt; margin: 10pt 0 3pt; }
h4 { font-size: 10pt; font-style: italic; font-weight: normal; margin: 6pt 0 2pt; }
blockquote { margin: 4pt 0 0; padding: 4pt 8pt; background: #f7f4ec; font-size: 9.5pt; }
blockquote cite { display: block; font-style: normal; font-weight: bold; margin-bottom: 2pt; }
table { width: 100%; border-collapse: collapse; font-size: 9.5pt; }
th, td { text-align: left; vertical-align: top; padding: 3pt 5pt;
  border-bottom: 1px solid #e2dccf; }
th { font-weight: bold; background: #f7f4ec; }
ul { margin: 3pt 0; padding-left: 14pt; }
pre { white-space: pre-wrap; font: 9.5pt/1.45 "Courier New", monospace; background: #f7f4ec;
  padding: 6pt 8pt; margin: 4pt 0; }
footer { margin-top: 16pt; border-top: 1px solid #1f1d1a; padding-top: 5pt; font-size: 9pt; }
@media print {
  body { background: #fff; }
  main { padding: 0; max-width: none; }
  .toolbar { display: none; }
}
"""

_SCRIPT = 'document.getElementById("print").addEventListener("click", () => window.print());'


def render_html(brief: Handoff, nonce: str) -> str:
    """The whole page. Every value from the brief is HTML-escaped."""
    e = escape
    parts = [
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{e(TITLE)}</title>",
        f'<style nonce="{e(nonce)}">{_CSS}</style></head><body><main>',
        '<div class="toolbar"><button id="print" type="button">Print</button></div>',
        f"<header><h1>{e(TITLE)}</h1>",
        f'<p class="meta">{e(brief.outcome)}</p>',
        '<p class="meta">This is a draft case file. It is not a submission and not a '
        "decision by any officer.</p></header>",
    ]
    if brief.names:
        parts.append("<table>")
        parts += [f"<tr><th>{e(label)}</th><td>{e(name)}</td></tr>" for label, name in brief.names]
        parts.append("</table>")

    parts.append("<h2>a. Why this came to you</h2>")
    if not brief.open_items:
        parts.append('<p class="muted">No open item: nothing here is left for a CA.</p>')
    for item in brief.open_items:
        parts.append(f'<div class="item"><h3>{e(item.title)}</h3><p>{e(item.detail)}</p>')
        if not item.quotes:
            parts.append('<p class="muted">No paragraph covers this.</p>')
        parts += [
            f"<blockquote><cite>{e(quote.clause)}</cite>{e(quote.text)}</blockquote>"
            for quote in item.quotes
        ]
        parts.append("</div>")
    parts.append(f'<p class="muted">Source: {e(brief.source)}. Quoted word for word.</p>')

    parts.append("<h2>b. Facts as the applicant gave them</h2>")
    parts.append(
        "<table><tr><th>Question</th><th>Answer</th><th>In the applicant's words</th></tr>"
    )
    parts += [
        f"<tr><td>{e(f.question)}</td><td>{e(f.answer)}</td>"
        f"<td>{e(f.words) if f.words else f'<span class=muted>{NOT_RECORDED}</span>'}</td></tr>"
        for f in brief.facts
    ]
    parts.append("</table>")

    parts.append("<h2>c. Documents</h2>")
    if not brief.documents:
        parts.append('<p class="muted">No pathway was decided, so no upload list exists.</p>')
    else:
        parts.append("<table><tr><th>Document</th><th>Status</th><th>Check result</th></tr>")
        for doc in brief.documents:
            findings = "".join(f"<li>{e(text)}</li>" for text in doc.findings)
            result = e(doc.verdict or "")
            if findings:
                result += f"<ul>{findings}</ul>"
            parts.append(
                f"<tr><td>{e(doc.name)}</td><td>{e(doc.status)}</td><td>{result}</td></tr>"
            )
        parts.append("</table>")
        parts.append(
            '<p class="muted">Only the check result is kept: never the file, and nothing read '
            "from it.</p>"
        )

    parts.append("<h2>d. Pre-flight check and notice</h2>")
    if brief.preflight is None:
        parts.append('<p class="muted">The pre-flight check was not run.</p>')
    if brief.preflight:
        parts.append("<h3>Pre-flight check, as shown to the applicant</h3>")
    for group in brief.preflight or ():
        parts.append(f"<h4>{e(group.heading)}</h4><ul>")
        parts += [f"<li>{e(line)}</li>" for line in group.lines]
        parts.append("</ul>")
    if brief.notice is None:
        parts.append('<p class="muted">No REG-03 notice was checked.</p>')
    else:
        parts.append("<h3>REG-03 notice, item by item</h3><ul>")
        parts += [f"<li>{e(line)}</li>" for line in brief.notice]
        parts.append("</ul>")
    if brief.reply is not None:
        letter, *fill = brief.reply
        parts.append(f"<h3>REG-04 reply (draft)</h3><pre>{e(letter)}</pre>")
        if fill:
            parts.append("<ul>" + "".join(f"<li>{e(line)}</li>" for line in fill) + "</ul>")

    parts.append(f"<footer>{e(brief.footer)}</footer></main>")
    parts.append(f'<script nonce="{e(nonce)}">{_SCRIPT}</script></body></html>')
    return "\n".join(parts)


def render_text(brief: Handoff) -> str:
    """A short summary to paste into WhatsApp: the open items with their paragraphs, and the
    document counts. Always under MAX_TEXT_CHARS; items that do not fit are counted instead."""
    head = ["CA brief: GST registration (REG-01), proprietorship", brief.outcome]
    counts = ", ".join(f"{status}: {n}" for status, n in brief.counts.items())
    tail = []
    if counts:
        tail.append(f"Documents: {counts}.")
    tail += [TEXT_FOOTER, f"Session date: {brief.session_date}."]
    lines = [
        *head,
        f"Open items: {len(brief.open_items)}" if brief.open_items else "Open items: none",
    ]
    for number, item in enumerate(brief.open_items, start=1):
        paras = ", ".join(quote.clause for quote in item.quotes) or "no paragraph"
        line = f"{number}. {item.title} ({paras})"
        left = len(brief.open_items) - number
        more = f"+{left} more in the full file." if left else ""
        if len("\n".join([*lines, line, more, *tail])) >= MAX_TEXT_CHARS:
            lines.append(f"+{left + 1} more in the full file.")
            break
        lines.append(line)
    text = "\n".join([*lines, *tail])
    assert len(text) < MAX_TEXT_CHARS
    return text
