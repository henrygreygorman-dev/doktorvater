"""Automated player policies for headless simulation.

A policy sees only the ``PlayerView``, exactly like a human player, and acts
only through commands. Policies are deliberately simple; they exist to
explore the balance space (docs/08, "Balance testing").
"""

from __future__ import annotations

from doktorvater.engine.model import ActionType, Decision
from doktorvater.engine.view import PlayerView

A = ActionType


class Policy:
    name = "base"
    allocation: dict[ActionType, float] = {
        A.RESEARCH: 0.6,
        A.ADVISE: 0.1,
        A.LECTURE: 0.1,
        A.FUNDRAISE: 0.05,
        A.CULTIVATE: 0.1,
        A.ADMINISTRATION: 0.05,
    }

    def choose_allocation(self, view: PlayerView) -> dict[ActionType, float] | None:
        """Return a new standing allocation, or None to keep the current one."""
        if dict(view.player.allocation) != self.allocation:
            return dict(self.allocation)
        return None

    def decide(self, view: PlayerView, decision: Decision) -> str:
        """Pick an option id. Default: the first enabled option."""
        return next(o.id for o in decision.options if o.enabled)


class NullPolicy(Policy):
    name = "null"

    def choose_allocation(self, view: PlayerView) -> dict[ActionType, float] | None:
        return None


class MaxResearch(Policy):
    name = "max_research"
    allocation = {A.RESEARCH: 1.0}


class SchoolBuilder(Policy):
    name = "school_builder"
    allocation = {A.RESEARCH: 0.3, A.ADVISE: 0.45, A.LECTURE: 0.1, A.CULTIVATE: 0.15}


class Cautious(Policy):
    name = "cautious"
    allocation = {A.RESEARCH: 0.55, A.ADVISE: 0.2, A.LECTURE: 0.1, A.CULTIVATE: 0.1, A.ADMINISTRATION: 0.05}


class ProdigyHunter(Policy):
    name = "prodigy_hunter"
    allocation = {A.RESEARCH: 0.45, A.ADVISE: 0.3, A.FUNDRAISE: 0.15, A.CULTIVATE: 0.1}


POLICIES: dict[str, type[Policy]] = {
    p.name: p for p in (NullPolicy, MaxResearch, SchoolBuilder, Cautious, ProdigyHunter)
}


def _normalized(alloc: dict[ActionType, float]) -> dict[ActionType, float]:
    total = sum(alloc.values())
    return {a: alloc.get(a, 0.0) / total for a in ActionType}


for _p in POLICIES.values():
    _p.allocation = _normalized(_p.allocation)
