from dataclasses import replace

import pytest

from dispute_core.audit import GENESIS, AuditLog


def build():
    log = AuditLog()
    log.append("C1", "agent", "agent-1", "tool_call", {"tool": "get_bill"}, ts="2026-12-26T10:00:00+00:00")
    log.append("C2", "system", "sys", "state_change", {"to": "Verified"}, ts="2026-12-26T10:00:01+00:00")
    log.append("C1", "agent", "agent-1", "calculation", {"calc_ref": "CALC-1"}, ts="2026-12-26T10:00:02+00:00")
    log.append("C1", "human", "priya", "approval_decision", {"decision": "approved"}, ts="2026-12-26T10:00:03+00:00")
    return log


def test_chains_are_per_case_and_start_at_genesis():
    log = build()
    c1, c2 = log.events("C1"), log.events("C2")
    assert c1[0].prev_hash == GENESIS and c2[0].prev_hash == GENESIS
    assert c1[1].prev_hash == c1[0].chain_hash and c1[2].prev_hash == c1[1].chain_hash
    assert log.verify() == []


def test_unknown_types_are_refused():
    log = AuditLog()
    with pytest.raises(ValueError):
        log.append("C1", "robot", "x", "tool_call", {})
    with pytest.raises(ValueError):
        log.append("C1", "agent", "x", "made_up_event", {})


def tamper(log, i, **changes):
    log._events[i] = replace(log._events[i], **changes)


@pytest.mark.parametrize("changes", [
    {"payload": {"decision": "rejected"}},
    {"actor_id": "mallory"},
    {"ts": "2020-01-01T00:00:00+00:00"},
    {"event_type": "handoff"},
    {"case_id": "C9"},
    {"chain_hash": "f" * 64},
])
def test_any_change_to_an_event_is_detected(changes):
    log = build()
    tamper(log, 3, **changes)
    assert log.verify(), f"tampering with {changes} was not detected"


def test_changing_an_early_event_breaks_the_rest_of_the_chain():
    log = build()
    tamper(log, 0, payload={"tool": "get_other"})
    problems = log.verify("C1")
    assert any("[0]" in p for p in problems)


def test_deleting_a_middle_event_is_detected():
    log = build()
    del log._events[2]   # the calculation event for C1
    assert any("prev_hash" in p for p in log.verify("C1"))


def test_reordering_events_is_detected():
    log = build()
    log._events[0], log._events[2] = log._events[2], log._events[0]
    assert log.verify("C1")


def test_same_inputs_give_same_hashes():
    def one():
        log = AuditLog()
        return log.append("C1", "agent", "a", "tool_call", {"x": 1}, ts="2026-12-26T10:00:00+00:00", event_id="e-1")
    assert one().chain_hash == one().chain_hash
    assert one().payload_hash == one().payload_hash


def test_known_limit_dropping_the_newest_event_is_not_detectable_by_the_chain_alone():
    """A chain proves order and content, not completeness. The real store therefore grants
    INSERT only and the nightly job compares each chain head with a copy held elsewhere."""
    log = build()
    log._events.pop()   # drop the newest event for C1
    assert log.verify("C1") == []
