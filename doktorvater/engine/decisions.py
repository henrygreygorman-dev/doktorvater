"""Pending decisions: choices the player must make between terms.

Systems create decisions with ``open_decision``. Each decision kind registers a
resolver that applies the chosen option's effects. The UI and the headless
policies resolve decisions through the same command (``ResolveDecision``).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .content import Content
from .model import Decision, DecisionOption, GameState

Resolver = Callable[[GameState, Content, Decision, str], None]

_RESOLVERS: dict[str, Resolver] = {}


def register_resolver(kind: str) -> Callable[[Resolver], Resolver]:
    def deco(fn: Resolver) -> Resolver:
        if kind in _RESOLVERS and _RESOLVERS[kind] is not fn:
            raise ValueError(f"resolver for {kind!r} already registered")
        _RESOLVERS[kind] = fn
        return fn

    return deco


def resolver_for(kind: str) -> Resolver:
    try:
        return _RESOLVERS[kind]
    except KeyError:
        raise KeyError(f"no resolver registered for decision kind {kind!r}") from None


def open_decision(
    state: GameState,
    kind: str,
    prompt: str,
    options: list[DecisionOption],
    *,
    character_id: str | None = None,
    payload: dict[str, Any] | None = None,
    epigraph: str | None = None,
) -> Decision:
    resolver_for(kind)  # fail early if nobody can resolve it
    if not any(o.enabled for o in options):
        raise ValueError(f"decision {kind!r} has no enabled option")
    d = Decision(
        id=state.new_id("d"),
        kind=kind,
        character_id=character_id,
        created_term=state.date.index,
        prompt=prompt,
        options=options,
        payload=payload or {},
        epigraph=epigraph,
    )
    state.pending_decisions.append(d)
    return d


_KEEP = frozenset({"notice", "shattering", "succession"})  # a death may be what they are about


def prune_dead(state: GameState) -> None:
    """Choices opened earlier in a term that someone in them has since died (end of every term).

    A choice about someone dead (the colleague who asked, the student, an event's people) is dropped; an option that
    names someone dead (a candidate, an heir, a nominee) is locked; a choice left with no open option is dropped.
    """
    def dead(x: object) -> bool:
        c = state.characters.get(x) if isinstance(x, str) else None
        return c is not None and not c.alive

    keep = []
    for d in state.pending_decisions:
        if d.kind in _KEEP:
            keep.append(d)
            continue
        about = [v for k, v in d.payload.items() if k.endswith("_id") or k == "offered_to"]
        about += [v for r, v in d.payload.get("roles", {}).items() if r != "deceased"]
        if dead(d.character_id) or any(dead(v) for v in about):
            continue
        for o in d.options:
            if o.enabled and dead(o.id.split(":", 1)[-1]):
                o.enabled, o.locked_reason = False, "has died"
        if any(o.enabled for o in d.options):
            keep.append(d)
    state.pending_decisions = keep
