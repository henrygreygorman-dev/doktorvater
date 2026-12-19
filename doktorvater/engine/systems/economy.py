"""Money, the non-research actions, and prestige decay."""

from __future__ import annotations

from .. import formulas as F
from ..content import Content
from ..model import ActionType, Character, GameState, Position
from .budget import TermBudget

A = ActionType


def lecture_fee_per_month(state: GameState, content: Content, c: Character) -> float:
    a = content.balance.actions
    uni_prestige = 0.0
    if c.university_id is not None:
        uni_prestige = state.universities[c.university_id].prestige_by_discipline.get(c.discipline_id, 0.0)
    fee = (
        content.economy.lecture_fee_per_month
        * (1.0 + a.lecture_fee_inspiration_factor * c.stats_true.inspiration)
        * (1.0 + a.lecture_fee_prestige_factor * uni_prestige)
    )
    if c.public_rep:  # D1.4: a public that likes you fills the hall
        from . import currents

        fee *= currents.lecture_factor(content, c)
    return fee


def term_income_and_need(state: GameState, content: Content, c: Character, b: TermBudget) -> tuple[float, float]:
    """(income, household need) in marks for one term."""
    e = content.economy
    s = c.stats_true
    from .careers import contract_income
    from .careers import income as career_income

    yearly = career_income(content, c)
    # A career's obligation is not lecturing at a university: no Kolleggeld for it.
    lecturing = (b.teaching_months if yearly is None else 0.0) + b.months.get(A.LECTURE, 0.0)
    share = b.terms / 3.0  # a term, or a background character's whole year
    income = ((e.salary[c.position] if yearly is None else yearly) + c.private_income + contract_income(content, c)) * share
    income += lecturing * lecture_fee_per_month(state, content, c)
    income += b.months.get(A.FUNDRAISE, 0.0) * content.balance.actions.fundraise_per_month * (s.charm + s.respectability) / 20.0
    need = F.yearly_household_need(c.position, c.age(state.date.year), e) * share
    return income, need


def apply_actions_and_money(state: GameState, content: Content, budgets: dict[str, TermBudget]) -> None:
    a = content.balance.actions
    for cid in sorted(budgets):
        c = state.characters[cid]
        if not c.alive:
            continue
        b = budgets[cid]
        s = c.stats_true
        if c.position != Position.STUDENT:  # students live on family money or the advisor's stipend
            income, need = term_income_and_need(state, content, c, b)
            c.money = round(c.money + income - need, 2)

        lecture = b.months.get(A.LECTURE, 0.0)
        if lecture > 0:
            c.prestige += lecture * a.lecture_prestige_per_month * (0.5 + s.inspiration / 20.0)
            if c.university_id is not None:
                uni = state.universities[c.university_id]
                uni.prestige_by_discipline[c.discipline_id] = (
                    uni.prestige_by_discipline.get(c.discipline_id, 0.0)
                    + lecture * a.lecture_university_prestige_per_month
                )
        gained = b.months.get(A.CULTIVATE, 0.0) * a.cultivate_favor_per_month * (0.5 + s.charm / 20.0)
        if gained and c.public_rep:  # D1.4: the ministry's goodwill, by how its camp sees you
            from . import currents

            gained *= currents.favor_factor(state, content, c)
        c.favor = c.favor * a.mana_decay + gained
        c.influence = c.influence * a.mana_decay + b.months.get(A.ADMINISTRATION, 0.0) * a.administration_influence_per_month * (
            0.5 + s.forbearance / 20.0
        )


def decay_prestige(state: GameState, content: Content) -> None:
    pb = content.balance.prestige
    for c in state.living_characters():
        c.prestige *= pb.individual_decay
    for uid in sorted(state.universities):
        u = state.universities[uid]
        for d in sorted(u.prestige_by_discipline):
            u.prestige_by_discipline[d] *= pb.university_decay
