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
