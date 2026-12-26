import itertools

import pytest

from dispute_core.states import ALLOWED, Actor, Status, TransitionError, check_transition
from dispute_core.tiers import Tier

S, A, P = Actor.SYSTEM, Actor.SYSTEM_AUTO, Actor.PERSON


def ok(frm, to, actor, **kw):
    check_transition(frm, to, actor, **kw)


def test_happy_path_tier_one():
    ok(Status.NEW, Status.VERIFIED, S)
    ok(Status.VERIFIED, Status.EVIDENCE_GATHERED, S)
    ok(Status.EVIDENCE_GATHERED, Status.PROPOSED, S)
    ok(Status.PROPOSED, Status.APPROVED, A, tier=Tier.ONE)
    ok(Status.APPROVED, Status.CUSTOMER_NOTIFIED, P)
    ok(Status.CUSTOMER_NOTIFIED, Status.RESOLVED, S)


def test_happy_path_tier_two_or_three():
    ok(Status.PROPOSED, Status.AWAITING_APPROVAL, S, tier=Tier.TWO)
    ok(Status.PROPOSED, Status.AWAITING_APPROVAL, S, tier=Tier.THREE)
    ok(Status.AWAITING_APPROVAL, Status.APPROVED, P, approval_hash_matches=True)
    ok(Status.AWAITING_APPROVAL, Status.PROPOSED, P)  # reviewer edit


def test_every_pair_not_in_the_table_is_refused():
    for frm, to in itertools.product(Status, Status):
        if (frm, to) in ALLOWED:
            continue
        for actor in Actor:
            with pytest.raises(TransitionError):
                check_transition(frm, to, actor, tier=Tier.ONE, approval_hash_matches=True)


def test_no_stage_can_be_skipped():
    for frm, to in [(Status.NEW, Status.EVIDENCE_GATHERED), (Status.VERIFIED, Status.PROPOSED),
                    (Status.EVIDENCE_GATHERED, Status.APPROVED), (Status.PROPOSED, Status.CUSTOMER_NOTIFIED),
                    (Status.AWAITING_APPROVAL, Status.CUSTOMER_NOTIFIED), (Status.APPROVED, Status.RESOLVED)]:
        with pytest.raises(TransitionError):
            check_transition(frm, to, P, tier=Tier.ONE, approval_hash_matches=True)


def test_agent_can_never_approve_tier_two_or_three():
    for t in (Tier.TWO, Tier.THREE, Tier.PERSON_ONLY, None):
        with pytest.raises(TransitionError):
            ok(Status.PROPOSED, Status.APPROVED, A, tier=t)
    for actor in (S, A):
        with pytest.raises(TransitionError):
            ok(Status.AWAITING_APPROVAL, Status.APPROVED, actor, approval_hash_matches=True)


def test_person_cannot_use_the_automatic_tier_one_path():
    with pytest.raises(TransitionError):
        ok(Status.PROPOSED, Status.APPROVED, P, tier=Tier.ONE)


def test_tier_one_does_not_wait_for_approval():
    for t in (Tier.ONE, None):
        with pytest.raises(TransitionError):
            ok(Status.PROPOSED, Status.AWAITING_APPROVAL, S, tier=t)


@pytest.mark.parametrize("matches", [False, None])
def test_approval_needs_a_matching_hash(matches):
    with pytest.raises(TransitionError):
        ok(Status.AWAITING_APPROVAL, Status.APPROVED, P, approval_hash_matches=matches)


def test_only_a_person_signs_off_the_final_response():
    for actor in (S, A):
        with pytest.raises(TransitionError):
            ok(Status.APPROVED, Status.CUSTOMER_NOTIFIED, actor)


def test_any_open_state_can_hand_off_but_needs_a_reason():
    for frm in Status:
        if frm in (Status.RESOLVED, Status.HANDED_OFF):
            with pytest.raises(TransitionError):
                ok(frm, Status.HANDED_OFF, S)
        else:
            for actor in (S, P):
                ok(frm, Status.HANDED_OFF, actor)
            with pytest.raises(TransitionError):
                ok(frm, Status.HANDED_OFF, S, has_handoff_reason=False)
            with pytest.raises(TransitionError):
                ok(frm, Status.HANDED_OFF, A)


def test_handed_off_and_resolved_are_terminal_for_the_agent():
    for to in Status:
        for actor in Actor:
            with pytest.raises(TransitionError):
                check_transition(Status.HANDED_OFF, to, actor, tier=Tier.ONE, approval_hash_matches=True)
            with pytest.raises(TransitionError):
                check_transition(Status.RESOLVED, to, actor, tier=Tier.ONE, approval_hash_matches=True)
