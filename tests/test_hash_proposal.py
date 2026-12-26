import re

import pytest

from dispute_core.hashing import canonical_json, sha256_hex
from dispute_core.proposal import CustomerMessage, PolicyCitation, Proposal, approval_matches, proposal_hash
from dispute_core.tiers import Action, Direction


def test_canonical_sorts_keys_by_utf16_code_units():
    keys = ["\u20ac", "\r", "1", "\u0080", "\U0001F600", "\u00f6", "\ufb33"]
    out = canonical_json({k: 0 for k in keys})
    order = re.findall(r'"((?:[^"\\]|\\.)*)":0', out)
    expected = ["\\r", "1", "\u0080", "\u00f6", "\u20ac", "\U0001F600", "\ufb33"]
    assert order == expected


def test_canonical_has_no_whitespace_and_escapes_controls():
    assert canonical_json({"b": [1, 2, {"d": None, "c": True}], "a": "x\ny\"z"}) == \
        '{"a":"x\\ny\\"z","b":[1,2,{"c":true,"d":null}]}'
    assert canonical_json("\u001f") == '"\\u001f"'
    assert canonical_json("é") == '"é"'  # non-ASCII is not escaped


@pytest.mark.parametrize("bad", [1.5, {"a": 0.1}, [float("nan")], {1: "x"}, {"a": object()}])
def test_canonical_refuses_floats_and_unsupported_types(bad):
    with pytest.raises(TypeError):
        canonical_json(bad)


def test_sha256_known_value():
    assert sha256_hex("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_hash_is_64_hex_and_stable(make_proposal):
    h = proposal_hash(make_proposal())
    assert re.fullmatch(r"[0-9a-f]{64}", h)
    assert h == proposal_hash(make_proposal())


@pytest.mark.parametrize("field,value", [
    ("amount_pence", 42001),
    ("version", 2),
    ("calc_ref", "CALC-2026-000124"),
    ("dispute_type", "wrong_tariff"),
    ("action_type", Action.REFUND),
    ("direction", Direction.NEUTRAL),
    ("evidence_refs", ["EV-1"]),
    ("customer_message", CustomerMessage(template_id="TPL-BB-APPROVED-01", params={"amount_gbp": "999.00", "period": "x"})),
    ("policy_citations", []),
])
def test_changing_any_hashed_field_changes_the_hash(make_proposal, field, value):
    assert proposal_hash(make_proposal(**{field: value})) != proposal_hash(make_proposal())


@pytest.mark.parametrize("field,value", [
    ("reasoning_summary", "A different explanation."),
    ("confidence", 0.99),
    ("created_at", "2027-01-01T00:00:00Z"),
    ("proposal_id", "p-2"),
])
def test_informational_fields_do_not_change_the_hash(make_proposal, field, value):
    assert proposal_hash(make_proposal(**{field: value})) == proposal_hash(make_proposal())


def test_order_of_evidence_and_citations_does_not_change_the_hash(make_proposal):
    c1 = PolicyCitation(policy_id="A", version="1", passage_id="A-1", effective_from="2025-01-01")
    c2 = PolicyCitation(policy_id="B", version="2", passage_id="B-2", effective_from="2025-01-01")
    a = make_proposal(evidence_refs=["EV-1", "EV-2"], policy_citations=[c1, c2])
    b = make_proposal(evidence_refs=["EV-2", "EV-1"], policy_citations=[c2, c1])
    assert proposal_hash(a) == proposal_hash(b)


def test_approval_binds_to_exact_proposal(make_proposal):
    p = make_proposal()
    approved = proposal_hash(p)
    assert approval_matches(p, approved)
    edited = make_proposal(amount_pence=41999)
    assert not approval_matches(edited, approved)           # edit after approval recalls it
    assert not approval_matches(p, "0" * 64)


def test_money_requires_calc_ref(make_proposal):
    with pytest.raises(ValueError):
        make_proposal(calc_ref=None)
    assert make_proposal(amount_pence=0, calc_ref=None).amount_pence == 0


@pytest.mark.parametrize("over", [{"amount_pence": -1}, {"version": 0}, {"reasoning_summary": "x" * 1001}, {"unknown": 1}])
def test_proposal_validation(make_proposal, over):
    with pytest.raises(ValueError):
        make_proposal(**over)
