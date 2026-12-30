"""Generate the PPOB journey's rules.yaml from the expected table below (REQS).

rules.yaml for packages/rules/manzoor_rules/journeys/gst_registration_proprietorship/ is GENERATED.
Edit this file, never the YAML by hand, then regenerate:

    python tools/gen_ppob_rules.py            # writes the committed rules.yaml
    python tools/gen_ppob_rules.py OUT.yaml   # writes somewhere else

tests/rules/test_ppob_journey.py checks that the output is byte-identical to the committed file.

Every quote in Q must be verbatim from S1 para 6A in docs/sources.md (also checked by a test).
Status codes in REQS: C confirmed, I inapplicable, S inapplicable *.should_not_be_sought (only
where the cited paragraph says so), N unresolved (not_stated_in_source).
"""

import sys
from pathlib import Path

DEFAULT_OUT = (
    Path(__file__).resolve().parents[1]
    / "packages/rules/manzoor_rules/journeys/gst_registration_proprietorship/rules.yaml"
)

TITLE = "CBIC Instruction No. 03/2025-GST"
URL = "https://cbic-gst.gov.in/pdf/ins-gst-no-03-2025.pdf"
RETRIEVED = "2026-12-27"

OWNED, RENTED = "owned_by_applicant", "rented_or_leased"
SPOUSE, SHARED = "owned_by_spouse_or_relative_or_other", "shared"


def P(v):
    return ("eq", "premises_type", v)


def A(v):
    return ("eq", "rent_agreement_available", v)


def R(v):
    return ("eq", "rent_agreement_registered", v)


def U(v):
    return ("eq", "utility_in_applicant_name", v)


def S(v):
    return ("eq", "in_sez", v)


# pathway tag -> (plain label, condition leaves)
PATH = {
    "owned": ("Owned premises", [P(OWNED)]),
    "rented_with_agreement": ("Rented, agreement available", [P(RENTED), A(True)]),
    "rented_agreement_no_utility": (
        "Rented, agreement available, utility not in applicant's name",
        [P(RENTED), A(True), U(False)],
    ),
    "rented_unregistered": (
        "Rented, unregistered agreement, utility not in applicant's name",
        [P(RENTED), A(True), U(False), R(False)],
    ),
    "rented_registered": (
        "Rented, registered agreement, utility not in applicant's name",
        [P(RENTED), A(True), U(False), R(True)],
    ),
    "rented_utility": (
        "Rented, agreement available, utility in applicant's name",
        [P(RENTED), A(True), U(True)],
    ),
    "rented_no_agreement": ("Rented, no agreement", [P(RENTED), A(False)]),
    "spouse": ("Premises of spouse, relative or other", [P(SPOUSE)]),
    "shared_with_agreement": ("Shared, agreement available", [P(SHARED), A(True)]),
    "shared_unregistered": ("Shared, unregistered agreement", [P(SHARED), A(True), R(False)]),
    "shared_registered": ("Shared, registered agreement", [P(SHARED), A(True), R(True)]),
    "shared_no_agreement": ("Shared, no agreement", [P(SHARED), A(False)]),
    "rented_or_shared": (
        "Rented or shared premises",
        [("in", "premises_type", [RENTED, SHARED])],
    ),
    "in_sez": ("In SEZ or SEZ developer", [S(True)]),
    "not_in_sez": ("Not in SEZ and not an SEZ developer", [S(False)]),
}

# Verbatim fragments of S1 para 6A (docs/sources.md). A test checks each one is really there.
Q = {
    "i_upload": "the applicant has to upload the document as listed in the above-mentioned list",
    "i_any_one": "Any one document uploaded on the portal will be sufficient",
    "i_physical": "query should not be raised by the officer seeking original physical copy of these documents",
    "iia_upload": "the applicant is required to upload the valid Rent/Lease agreement",
    "iia_lessor": "to establish the ownership of the premise by the lessor",
    "iia_sufficient": "should be sufficient proof of the principal place of business",
    "iib_unreg": "in case where Rent/Lease Agreement is not registered, then agreement alongwith any one of the documents mentioned in the above list and a copy of the identity proof of the lessor should be sufficient",
    "iib_reg": "In case where Rent/Lease Agreement is registered, agreement alongwith any one of the documents mentioned in the above list should suffice",
    "iib_no_id": "no identity proof of the lessor should be sought",
    "iib_util_if": "in case the electricity or water connection is in the name of the applicant tenant",
    "iib_accept": "the document evidencing the same alongwith the rent agreement should be accepted as a valid proof",
    "iib_no_lessor_docs": "no additional documents pertaining to the lessor should be sought",
    "iii_letter": "a consent letter in plain paper by the concerned owner of the premises",
    "iii_id": "a copy of the identity proof of the person granting consent",
    "iii_owner": "any one of the documents as mentioned in list of documents appended to FORM GST REG-01 in support of ownership of the premises of the consenter",
    "iii_no_additional": "no additional documents from the applicant should be sought",
    "iva_upload": "the applicant may upload copy of the agreement alongwith any one of the documents in the said list relating to the ownership of the premises",
    "iva_unreg": "In cases where Rent/Lease Agreement is not registered, then agreement alongwith any one of the documents mentioned in the above list and a copy of the identity proof of the lessor should be sufficient",
    "iva_reg": "In case where Rent/Lease Agreement is registered, agreement alongwith any one of the documents mentioned in the above list should suffice",
    "iva_no_id": "no identity proof of the lessor should be sought",
    "iva_scope": "In respect of shared premises, where Rent/Lease agreement is available",
    "ivb_scope": "In cases where Rent/Lease agreement is not available",
    "ivb_letter": "a consent letter in plain paper from the consenter",
    "ivb_id": "his identity proof of the consenter",
    "ivb_owner": "any of the said documents in support of ownership of the premises of the consenter",
    "ivb_no_additional": "no additional document should be sought from the applicant for proof of ownership of the premises by the consenter",
    "v_affidavit": "where rent or lease agreement is not available, an affidavit to that effect",
    "v_possession": "any document prescribed in the FORM GST REG-01 in support of the possession of the premises of the applicant",
    "v_suffice": "such as copy of Electricity Bill in the name of the applicant should suffice",
    "vi_required": "necessary documents/certificates issued by the Government of India are required to be uploaded",
    "vi_scope": "If the principal place of business is located in the Special Economic Zone or the applicant is a Special Economic Zone developer",
}

# status codes: C confirmed, I inapplicable (not on pathway), S inapplicable.should_not_be_sought,
# N unresolved (not_stated_in_source). Optional 5th item overrides the explanation suffix.
CONSENT_OTHERS = [
    ("owned", "I", "i", "i_any_one"),
    ("rented_with_agreement", "I", "iia", "iia_sufficient"),
    ("rented_no_agreement", "I", "v", "v_suffice"),
    ("shared_with_agreement", "I", "iva", "iva_scope"),
]

REQS = {
    "ownership_proof_applicant": [
        ("owned", "C", "i", "i_upload"),
        ("rented_with_agreement", "I", "iia", "iia_sufficient"),
        ("rented_no_agreement", "I", "v", "v_suffice"),
        ("spouse", "S", "iii", "iii_no_additional"),
        ("shared_with_agreement", "I", "iva", "iva_scope"),
        ("shared_no_agreement", "I", "ivb", "ivb_scope"),
    ],
    "rent_or_lease_agreement": [
        ("owned", "I", "i", "i_any_one"),
        ("rented_with_agreement", "C", "iia", "iia_upload"),
        ("rented_no_agreement", "I", "v", "v_affidavit"),
        ("spouse", "S", "iii", "iii_no_additional"),
        ("shared_with_agreement", "C", "iva", "iva_upload"),
        ("shared_no_agreement", "I", "ivb", "ivb_scope"),
    ],
    "ownership_proof_lessor": [
        ("owned", "I", "i", "i_any_one"),
        ("rented_agreement_no_utility", "C", "iia", "iia_lessor"),
        ("rented_utility", "S", "iib", "iib_no_lessor_docs"),
        ("rented_no_agreement", "I", "v", "v_suffice"),
        ("spouse", "S", "iii", "iii_no_additional"),
        ("shared_with_agreement", "C", "iva", "iva_upload"),
        ("shared_no_agreement", "I", "ivb", "ivb_scope"),
    ],
    "identity_proof_lessor": [
        ("owned", "I", "i", "i_any_one"),
        ("rented_unregistered", "C", "iib", "iib_unreg"),
        ("rented_registered", "S", "iib", "iib_no_id"),
        ("rented_utility", "S", "iib", "iib_no_lessor_docs"),
        ("rented_no_agreement", "I", "v", "v_suffice"),
        ("spouse", "S", "iii", "iii_no_additional"),
        ("shared_unregistered", "C", "iva", "iva_unreg"),
        ("shared_registered", "S", "iva", "iva_no_id"),
        ("shared_no_agreement", "I", "ivb", "ivb_scope"),
    ],
    "utility_document_applicant": [
        ("owned", "I", "i", "i_any_one"),
        ("rented_agreement_no_utility", "I", "iib", "iib_util_if"),
        ("rented_utility", "C", "iib", "iib_accept"),
        ("rented_no_agreement", "I", "v", "v_suffice"),
        ("spouse", "S", "iii", "iii_no_additional"),
        ("shared_with_agreement", "I", "iva", "iva_scope"),
        ("shared_no_agreement", "I", "ivb", "ivb_scope"),
    ],
    "consent_letter": CONSENT_OTHERS
    + [("spouse", "C", "iii", "iii_letter"), ("shared_no_agreement", "C", "ivb", "ivb_letter")],
    "identity_proof_consenter": CONSENT_OTHERS
    + [("spouse", "C", "iii", "iii_id"), ("shared_no_agreement", "C", "ivb", "ivb_id")],
    "ownership_proof_consenter": CONSENT_OTHERS
    + [("spouse", "C", "iii", "iii_owner"), ("shared_no_agreement", "C", "ivb", "ivb_owner")],
    "affidavit_no_agreement": [
        ("owned", "I", "i", "i_any_one"),
        ("rented_with_agreement", "I", "iia", "iia_sufficient"),
        ("rented_no_agreement", "C", "v", "v_affidavit"),
        ("spouse", "S", "iii", "iii_no_additional"),
        ("shared_with_agreement", "I", "iva", "iva_scope"),
        ("shared_no_agreement", "I", "ivb", "ivb_scope"),
    ],
    "possession_proof_applicant": [
        ("owned", "I", "i", "i_any_one"),
        ("rented_with_agreement", "I", "iia", "iia_sufficient"),
        ("rented_no_agreement", "C", "v", "v_possession"),
        ("spouse", "S", "iii", "iii_no_additional"),
        ("shared_with_agreement", "I", "iva", "iva_scope"),
        ("shared_no_agreement", "I", "ivb", "ivb_scope"),
    ],
    "sez_government_documents": [
        ("in_sez", "C", "vi", "vi_required"),
        ("not_in_sez", "I", "vi", "vi_scope"),
    ],
    "original_physical_copies": [
        ("owned", "I", "i", "i_physical", "query_should_not_be_raised"),
        ("rented_or_shared", "N", "i", None),
        ("spouse", "N", "i", None, "consent_path.not_stated_in_source"),
    ],
    "registered_rent_agreement_demand": [
        ("owned", "N", "i", None),
        ("rented_unregistered", "I", "iib", "iib_unreg", "unregistered_agreement_sufficient"),
        ("rented_registered", "I", "iib", "iib_reg", "agreement_registered"),
        ("rented_utility", "I", "iib", "iib_accept", "rent_agreement_accepted_with_utility"),
        ("rented_no_agreement", "N", "v", None),
        ("spouse", "S", "iii", "iii_no_additional"),
        ("shared_unregistered", "I", "iva", "iva_unreg", "unregistered_agreement_sufficient"),
        ("shared_registered", "I", "iva", "iva_reg", "agreement_registered"),
        ("shared_no_agreement", "I", "ivb", "ivb_scope", "consent_route_no_agreement"),
    ],
}

# preflight_priority: OUR choice of which "should not be asked" items the pre-flight shows first
# (lowest first; unmarked rules follow in rulebook order). It is not a CBIC statement about which
# demands are common. Marked: the registered rent agreement and the rent agreement on the
# spouse/relative consent path, the deck's example.
PRIORITY = {
    "registered_rent_agreement_demand.spouse": 1,
    "rent_or_lease_agreement.spouse": 2,
}

# unresolved_reason: why an UNRESOLVED rule is unresolved, for the CA brief: (the clauses it
# rests on, the rule's own source clause among them; OUR one-line reading). The reading is
# ours, not CBIC's words; the brief quotes every listed clause verbatim.
UNRESOLVED_REASON = {
    "original_physical_copies.rented_or_shared": (
        ["i", "iia", "iib", "iva", "ivb", "v"],
        "6A(i) says officers should not seek original physical copies for owned premises; "
        "the paragraphs for rented and shared premises do not say this.",
    ),
    "original_physical_copies.spouse": (
        ["i", "iii"],
        "6A(i) says officers should not seek original physical copies for owned premises; "
        "6A(iii), which covers this applicant's consent path, does not say this.",
    ),
    "registered_rent_agreement_demand.owned": (
        ["i"],
        "6A(i) says no additional document should be requested for proof of ownership of owned "
        "premises, but it does not expressly mention a rent agreement, so whether that sentence "
        "covers this demand is a judgement for a CA.",
    ),
    "registered_rent_agreement_demand.rented_no_agreement": (
        ["v"],
        "6A(v) says an affidavit with a possession document, such as an electricity bill in the "
        "applicant's name, should suffice, but it does not expressly say officers should not ask "
        "for a registered rent agreement.",
    ),
}

NOT_STATED = {
    "original_physical_copies": "Para 6A(i) says this only for owned premises; S1 is silent here.",
    "registered_rent_agreement_demand": "S1 says nothing about agreement registration on this pathway.",
}

STATUS = {
    "C": ("CONFIRMED", "required"),
    "I": ("INAPPLICABLE", "not_on_this_pathway"),
    "S": ("INAPPLICABLE", "should_not_be_sought"),
    "N": ("UNRESOLVED", "not_stated_in_source"),
}


def yv(v):
    return "true" if v is True else "false" if v is False else str(v)


def leaf(c):
    op, fact, v = c
    if op == "in":
        return f"in: {{fact: {fact}, values: [{', '.join(v)}]}}"
    return f"eq: {{fact: {fact}, value: {yv(v)}}}"


def sq(text):
    return "'" + text.replace("'", "''") + "'"


def emit():
    out = [
        "# GENERATED by tools/gen_ppob_rules.py. Do not edit by hand: edit the generator.",
        "# GST registration (FORM GST REG-01), proprietorship.",
        "# Slice 1: proof of principal place of business (PPOB), from S1 para 6A ONLY.",
        "# Each description quotes S1 verbatim (see docs/sources.md); a test checks every quote.",
        "# Status codes: should_not_be_sought = 6A says the document should not be sought;",
        "# not_stated_in_source = UNRESOLVED, S1 is silent (listed under TO VERIFY).",
        "# preflight_priority = OUR display order for the pre-flight's should-not-be-asked list",
        "# (lowest first, then rulebook order). It is our choice, not a CBIC statement.",
        "# unresolved_reason = OUR one-line reading of why a rule is UNRESOLVED, with the clauses",
        "# it rests on (its own source clause among them). Not CBIC's words.",
        "rules:",
    ]
    for req, rows in REQS.items():
        out.append(f"\n  # ---- {req}")
        for row in rows:
            tag, code, para, qkey = row[:4]
            status, suffix = STATUS[code]
            if len(row) > 4:
                suffix = row[4]
            label, leaves = PATH[tag]
            clause = f"Para 6A({para})"
            if qkey is None:
                desc = f"{label} ({clause}): {NOT_STATED[req]}"
            else:
                desc = f'{label} ({clause}): "{Q[qkey]}"'
            rule_id = f"{req}.{tag}"
            out.append(f"  - id: {rule_id}")
            out.append(f"    description: {sq(desc)}")
            out.append(f"    requirement_id: {req}")
            out.append("    when:")
            if len(leaves) == 1:
                out.append(f"      {leaf(leaves[0])}")
            else:
                out.append("      all:")
                out += [f"        - {leaf(c)}" for c in leaves]
            then = f"status: {status}, explanation_key: {req}.{para}.{suffix}"
            if code == "N":
                then += ", reason: not_stated_in_source"
            out.append(f"    then: {{{then}}}")
            out += [
                "    source:",
                f'      title: "{TITLE}"',
                f'      clause: "{clause}"',
                f'      url: "{URL}"',
                f'      retrieved_on: "{RETRIEVED}"',
            ]
            if rule_id in UNRESOLVED_REASON:
                paras, reading = UNRESOLVED_REASON[rule_id]
                listed = ", ".join(f'"Para 6A({para})"' for para in paras)
                out += [
                    "    # our reading of these clauses, not CBIC's words",
                    "    unresolved_reason:",
                    f"      clauses: [{listed}]",
                    f"      reading: {sq(reading)}",
                ]
            if rule_id in PRIORITY:
                out.append("    # our pre-flight display order, not a CBIC statement")
                out.append(f"    preflight_priority: {PRIORITY[rule_id]}")
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> None:
    out = Path(argv[1]) if len(argv) > 1 else DEFAULT_OUT
    out.write_bytes(emit().encode("utf-8"))


if __name__ == "__main__":
    main(sys.argv)
