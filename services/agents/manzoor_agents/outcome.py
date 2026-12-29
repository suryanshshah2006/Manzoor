"""Questions that ask whether he will get the registration ("Manzoor ho jaayega?").

Only the officer decides that, so neither the chat nor the what-if box sends such a question
to the LLM: both show system.outcome_question from messages.yaml instead. The what-if box
takes any approval word (asks_about_outcome). The chat takes an approval word only with a
question cue (chat_asks_about_outcome), so an answer such as "haan pakka" is read as usual.
A leading address to the app ("Manzoor, ...", "Manzoor ji ...", "मंज़ूर जी ...") is dropped
first, so calling the app by name is not read as asking for an outcome.
"""

from __future__ import annotations

import re
import unicodedata

from manzoor_rules import find_banned_wording

OUTCOME_QUESTION = "outcome_question"  # a REJECTIONS / WHATIF_REJECTIONS code and system key

# The app's name, then a comma or "ji" / "जी". A bare space is not an address: "Manzoor ho
# jaayega?" asks for an outcome.
_ADDRESS = re.compile(
    unicodedata.normalize(
        "NFC", r"^\s*(?:manzoor|मंज़ूर|मंजूर)(?:\s*,|\s+(?:ji|जी)(?=[\s,.!?]|$))[\s,]*"
    ),
    re.IGNORECASE,
)

# "pass" as in "pass hoga?", but not "mere pass" (I have) or "ghar ke pass" (near).
_PASS = re.compile(r"(\w+\s+)?\bpass(?:ed)?\b", re.IGNORECASE)
_POSSESSIVE = frozenset(
    "ke mere hamare humare tumhare aapke apke apne uske unke iske inke kiske".split()
)

# Devanagari पास, the same way: not "मेरे पास" or "घर के पास". Only the chat looks for it.
_EDGE_BEFORE, _EDGE_AFTER = r"(?<![^\s,.!?।])", r"(?![^\s,.!?।])"  # Devanagari word edges
_PASS_DEVA = re.compile(rf"(?:(\S+)\s+)?{_EDGE_BEFORE}पास{_EDGE_AFTER}")
_POSSESSIVE_DEVA = frozenset("के मेरे हमारे तुम्हारे आपके उसके उनके इसके इनके अपने किसके".split())

# A question cue: a closing "?", or a word that asks about what will happen.
_CUE = re.compile(
    unicodedata.normalize(
        "NFC",
        r"\?\s*$"
        r"|\b(?:hog[ai]|ho\s+ja(?:aye|ye|e)ga|milega|will)\b"
        r"|\bkya\b.*\bho\b"
        rf"|{_EDGE_BEFORE}(?:होगा|होगी|हो\s+जाएगा|मिलेगा|क्या){_EDGE_AFTER}",
    ),
    re.IGNORECASE,
)


def without_address(text: str) -> str:
    """The text without one leading address to the app."""
    return _ADDRESS.sub("", unicodedata.normalize("NFC", text), count=1)


def asks_about_outcome(text: str) -> bool:
    """True if the text, after the address, has an approval word ("approved", "manzoor",
    "pakka", "pass hoga", ...)."""
    rest = without_address(text)
    if find_banned_wording(rest):
        return True
    return any(
        (match.group(1) or "").strip().lower() not in _POSSESSIVE for match in _PASS.finditer(rest)
    )


def chat_asks_about_outcome(text: str) -> bool:
    """For a chat answer: True if it has an approval word (as asks_about_outcome, or
    Devanagari "पास") together with a question cue ("?", hoga, ho jaayega, milega, will,
    kya ... ho, होगा, क्या, ...). "haan pakka" has no cue: it is an answer."""
    rest = without_address(text)
    deva_pass = any(
        (match.group(1) or "") not in _POSSESSIVE_DEVA for match in _PASS_DEVA.finditer(rest)
    )
    return (asks_about_outcome(text) or deva_pass) and bool(_CUE.search(rest))
