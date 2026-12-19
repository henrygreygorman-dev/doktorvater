"""The action budget: how a character's work-months are spent this term (docs/08)."""

from __future__ import annotations

from dataclasses import dataclass, field

from .. import formulas as F
from ..calendar import GameDate
from ..content import Content
from ..model import SCUTWORK_ACTIONS, ActionType, Character, GameState, Position

A = ActionType


@dataclass
class TermBudget:
    total_months: float  # work-months available this term
    teaching_months: float  # obligatory teaching actually delivered
    scutwork_multiplier: float
    slipped_months: float  # scutwork budget that drifted into research
    months: dict[ActionType, float] = field(default_factory=dict)  # effective months per action
    in_debt: bool = False
    terms: int = 1  # a background character's budget covers the whole year (10, M10 performance)


def year_budget(parts: list[TermBudget]) -> TermBudget:
    """Three terms' budgets as one, for a character simulated once a year."""
    months: dict[ActionType, float] = {}
    for p in parts:
        for k, v in p.months.items():
            months[k] = months.get(k, 0.0) + v
    return TermBudget(
        total_months=sum(p.total_months for p in parts),
        teaching_months=sum(p.teaching_months for p in parts),
        scutwork_multiplier=parts[-1].scutwork_multiplier,
        slipped_months=sum(p.slipped_months for p in parts),
        months=months,
        in_debt=any(p.in_debt for p in parts),
        terms=len(parts),
    )


def compute_budget(c: Character, content: Content, date: GameDate, *, has_students: bool,
                   office_months: float = 0.0) -> TermBudget:
    """Pure: obligations first (teaching, then offices), then the standing allocation, then slippage."""
    b = content.balance.budget
    from .stress import work_multiplier

    total = F.work_months_per_term(c.stats_true.sitzfleisch, b)
    total *= work_multiplier(content, c, date.index)  # stress and episodes (10, M9.3)
    episode = c.episode_until is not None and date.index <= c.episode_until
    in_debt = c.money < 0
    if in_debt:
        total *= 1.0 - content.balance.money.debt_work_penalty
    mult = max(0.25, F.scutwork_cost_multiplier(c.stats_true.forbearance, b))
    if c.fieldwork_until is not None and date.index <= c.fieldwork_until:
        # In the field (10, M11.3): no lectures, offices or advising; everything goes to the one problem, and
        # letters home count for less.
        alloc = c.allocation or dict(content.balance.default_allocation)
        corr = alloc.get(A.CORRESPOND, 0.0)
        factor = content.fieldwork.correspond_factor if content.fieldwork is not None else 0.5
        months = {a: 0.0 for a in ActionType}
        months[A.RESEARCH] = total * (1.0 - corr)
        months[A.CORRESPOND] = total * corr * factor / mult
        return TermBudget(total_months=total, teaching_months=0.0, scutwork_multiplier=mult, slipped_months=0.0,
                          months=months, in_debt=in_debt)

    teaching = 0.0 if episode else F.teaching_months(c.position, date.is_teaching, b)  # no lectures in an episode
    if not episode and c.career_id is not None and c.position.value == "none":  # a career's obligation (10, M10.4)
        from .careers import obligation

        teaching += obligation(content, c)
    teaching_cost = min(total, teaching * mult)
    teaching_delivered = teaching_cost / mult
    remaining = total - teaching_cost
    office_cost = min(remaining, office_months * mult)  # an editorship is scutwork too
    remaining -= office_cost

    alloc = c.allocation or dict(content.balance.default_allocation)
    budget = {a: remaining * alloc.get(a, 0.0) for a in ActionType}

    # Slippage: low Forbearance moves part of the scutwork budget into research.
    slip_frac = F.slippage_fraction(c.stats_true.forbearance, b)
    slipped = 0.0
    for a in sorted(SCUTWORK_ACTIONS):
        moved = budget[a] * slip_frac
        budget[a] -= moved
        slipped += moved
    budget[A.RESEARCH] += slipped

    # Without students, advising time goes to research.
    if not has_students:
        budget[A.RESEARCH] += budget[A.ADVISE]
        budget[A.ADVISE] = 0.0

    months = {a: (budget[a] / mult if a in SCUTWORK_ACTIONS else budget[a]) for a in ActionType}
    return TermBudget(
        total_months=total,
        teaching_months=teaching_delivered,
        scutwork_multiplier=mult,
        slipped_months=slipped,
        months=months,
        in_debt=in_debt,
    )


def npc_allocation(c: Character, content: Content) -> dict[ActionType, float]:
    """08 'NPC behavior': allocation by traits and stats."""
    w = {a: v for a, v in content.balance.default_allocation.items()}
    s = c.stats_true
    traits = set(c.traits) | set(c.hidden_traits)
    if "solitary" in traits:
        w[A.RESEARCH] += 0.15
    if "gregarious" in traits:
        w[A.ADVISE] += 0.1
        w[A.CULTIVATE] += 0.05
    if "contented" in traits:
        w[A.RESEARCH] += 0.05
    if "ambitious" in traits:
        w[A.CULTIVATE] += 0.05
        w[A.ADMINISTRATION] += 0.05
    if s.charm >= 13:
        w[A.CULTIVATE] += 0.1
    if s.forbearance >= 12:
        w[A.ADMINISTRATION] += 0.05
        w[A.FUNDRAISE] += 0.05
    if c.money < 0:
        w[A.LECTURE] += 0.15
        w[A.FUNDRAISE] += 0.1
    if c.position == Position.EMERITUS:
        w[A.LECTURE] = 0.0
        w[A.ADMINISTRATION] = 0.0
    total = sum(w.values())
    return {a: w[a] / total for a in ActionType}


def students_of(state: GameState, character_id: str) -> list[Character]:
    return [
        c
        for c in state.living_characters()
        if c.position == Position.STUDENT and character_id in c.advisor_ids
    ]
