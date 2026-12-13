"""Automated player policies for headless simulation.

A policy sees only the ``PlayerView``, exactly like a human player, and acts
only through commands. Policies are deliberately simple; they exist to
explore the balance space (docs/08, "Balance testing").
"""

from __future__ import annotations

from doktorvater.engine.commands import Command, PublishFinding
from doktorvater.engine.model import ActionType, Decision
from doktorvater.engine.systems.research import CHOOSE_PROBLEM, PUBLISH_OR_HOLD, READ_OPTION
from doktorvater.engine.view import PlayerView

A = ActionType


def _normalized(alloc: dict[ActionType, float]) -> dict[ActionType, float]:
    total = sum(alloc.values())
    return {a: alloc.get(a, 0.0) / total for a in ActionType}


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
    hold_terms = 0  # how long to hold a finished result before publishing

    def choose_allocation(self, view: PlayerView) -> dict[ActionType, float] | None:
        """Return a new standing allocation, or None to keep the current one."""
        target = _normalized(self.allocation)
        current = view.player.allocation
        if any(abs(current.get(a, 0.0) - target[a]) > 1e-9 for a in ActionType):
            return target
        return None

    def decide(self, view: PlayerView, decision: Decision) -> str:
        if decision.kind == CHOOSE_PROBLEM:
            return self.choose_problem(view, decision)
        if decision.kind == PUBLISH_OR_HOLD:
            return "hold" if self.hold_terms > 0 else "publish"
        return next(o.id for o in decision.options if o.enabled)

    def choose_problem(self, view: PlayerView, decision: Decision) -> str:
        """Best importance per research-month, preferring problems nobody else is known to be on."""
        best, best_score = READ_OPTION, 0.0
        for o in decision.options:
            p = view.problems.get(o.id)
            if p is None or not o.enabled:
                continue
            months = p.player_months_left or 1e9
            score = p.importance_estimate / (1.0 + months / 12.0) / (1.0 + len(p.rumors))
            if score > best_score:
                best, best_score = o.id, score
        return best

    def commands(self, view: PlayerView) -> list[Command]:  # type: ignore[valid-type]
        """Extra commands to issue before advancing (e.g. publishing held results)."""
        out: list[Command] = []  # type: ignore[valid-type]
        if self.hold_terms > 0:
            now = view.date.index
            for f in view.findings.values():
                if f.held and view.player.id in f.authors and now - f.completed_term >= self.hold_terms:
                    out.append(PublishFinding(finding_id=f.id))
        return out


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
    hold_terms = 2


class ProdigyHunter(Policy):
    name = "prodigy_hunter"
    allocation = {A.RESEARCH: 0.45, A.ADVISE: 0.3, A.FUNDRAISE: 0.15, A.CULTIVATE: 0.1}


POLICIES: dict[str, type[Policy]] = {
    p.name: p for p in (NullPolicy, MaxResearch, SchoolBuilder, Cautious, ProdigyHunter)
}
