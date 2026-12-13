import pytest

from doktorvater.engine import (
    CommandError,
    ResolveDecision,
    SetAllocation,
    TurnError,
    advance_term,
    apply_command,
    new_game,
)
from doktorvater.engine.decisions import open_decision, register_resolver
from doktorvater.engine.model import ActionType, DecisionOption

from .helpers import resolve_all


@register_resolver("test_choice")
def _resolve_test_choice(state, content, decision, option_id):
    state.add_flag(f"chose_{option_id}")


def _open(state):
    return open_decision(
        state,
        "test_choice",
        "Pick one.",
        [
            DecisionOption(id="a", label="A"),
            DecisionOption(id="b", label="B", enabled=False, locked_reason="Requires Charm 12"),
        ],
    )


def test_allocation_is_normalized(content):
    state = new_game(content, 1)
    apply_command(state, content, SetAllocation(allocation={ActionType.RESEARCH: 3, ActionType.ADVISE: 1}))
    alloc = state.player.allocation
    assert alloc[ActionType.RESEARCH] == pytest.approx(0.75)
    assert alloc[ActionType.ADVISE] == pytest.approx(0.25)
    assert alloc[ActionType.LECTURE] == 0.0


def test_bad_allocation_rejected(content):
    state = new_game(content, 1)
    with pytest.raises(CommandError):
        apply_command(state, content, SetAllocation(allocation={ActionType.RESEARCH: -1}))
    with pytest.raises(CommandError):
        apply_command(state, content, SetAllocation(allocation={}))


def test_pending_decision_blocks_advance_until_resolved(content):
    state = new_game(content, 1)
    d = _open(state)
    with pytest.raises(TurnError):
        advance_term(state, content)
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id="a"))
    assert state.has_flag("chose_a")
    assert all(x.id != d.id for x in state.pending_decisions)
    resolve_all(state, content)  # the opening choose-a-problem prompt
    advance_term(state, content)


def test_locked_option_rejected(content):
    state = new_game(content, 1)
    d = _open(state)
    with pytest.raises(CommandError, match="Charm 12"):
        apply_command(state, content, ResolveDecision(decision_id=d.id, option_id="b"))
    assert any(x.id == d.id for x in state.pending_decisions)  # unchanged


def test_unknown_decision_kind_cannot_be_opened(content):
    state = new_game(content, 1)
    with pytest.raises(KeyError):
        open_decision(state, "nobody_handles_this", "?", [DecisionOption(id="x", label="x")])


def test_content_mismatch_blocks_advance(content):
    state = new_game(content, 1)
    state.content_fingerprint = "something-else"
    with pytest.raises(TurnError, match="content"):
        advance_term(state, content)
