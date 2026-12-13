"""Shared test helpers."""

from doktorvater.engine import ResolveDecision, advance_term, apply_command
from doktorvater.engine.systems.research import CHOOSE_PROBLEM, PUBLISH_OR_HOLD


def resolve_all(state, content, publish=True):
    """Resolve pending decisions the simple way: first option, publish results."""
    while state.pending_decisions:
        d = state.pending_decisions[0]
        if d.kind == PUBLISH_OR_HOLD:
            option = "publish" if publish else "hold"
        elif d.kind == CHOOSE_PROBLEM:
            option = d.options[0].id
        else:
            option = next(o.id for o in d.options if o.enabled)
        apply_command(state, content, ResolveDecision(decision_id=d.id, option_id=option))


def play(state, content, terms, publish=True):
    """Advance up to ``terms`` terms, resolving decisions in between."""
    for _ in range(terms):
        if state.game_over is not None:
            return state
        resolve_all(state, content, publish)
        advance_term(state, content)
    return state


def clear_npc_traits(character):
    character.traits = [t for t in character.traits if t != "perfectionist"]
    character.hidden_traits = [t for t in character.hidden_traits if t != "perfectionist"]
