"""Core formulas from docs/08_mvp_spec.md, as pure functions.

Everything here is deterministic and side-effect free: randomness and state
changes happen in the systems that call these. Constants come from
``content.balance`` / ``content.economy`` so they can be tuned without code changes.
"""

from __future__ import annotations

import math

from .content import AgingBalance, Balance, BudgetBalance, Economy, MortalityBalance, StatWeights
from .model import Position


def sigmoid(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    e = math.exp(x)
    return e / (1.0 + e)


# --- action budget -------------------------------------------------------------


def work_months_per_term(sitzfleisch: float, b: BudgetBalance) -> float:
    """``2 + 0.2 * sitzfleisch``: 0 -> 2, 10 -> 4, 20 -> 6."""
    return b.base_months + b.months_per_sitzfleisch * sitzfleisch


def scutwork_cost_multiplier(forbearance: float, b: BudgetBalance) -> float:
    """``1.5 - 0.05 * forbearance``: 0 -> 1.5x, 10 -> 1.0x, 20 -> 0.5x."""
    return b.scutwork_base - b.scutwork_per_forbearance * forbearance


def slippage_fraction(forbearance: float, b: BudgetBalance) -> float:
    """Fraction of scutwork months that slip into research for low Forbearance."""
    return max(0.0, (b.slippage_forbearance_pivot - forbearance) * b.slippage_rate)


def teaching_months(position: Position, is_teaching_term: bool, b: BudgetBalance) -> float:
    return b.teaching_months[position] if is_teaching_term else 0.0


# --- aging and mortality -------------------------------------------------------


def yearly_aging_deltas(age: int, a: AgingBalance) -> dict[str, float]:
    """Stat changes for one year at the given age (applied at year end)."""
    d: dict[str, float] = {}
    if age < a.insight_growth_until:
        d["insight"] = a.insight_growth
    elif age > a.insight_decline_after:
        d["insight"] = -a.insight_decline
    if age < a.rigor_growth_until:
        d["rigor"] = a.rigor_growth
    if age > a.sitzfleisch_decline_after:
        d["sitzfleisch"] = -a.sitzfleisch_decline
    if age > a.forbearance_decline_after:
        d["forbearance"] = -a.forbearance_decline
    return d


def yearly_death_probability(age: int, m: MortalityBalance) -> float:
    if age < m.min_age:
        return 0.0
    return min(1.0, m.base_hazard * 2.0 ** ((age - m.base_age) / m.doubling_years))


# --- research ------------------------------------------------------------------


def soundness_probability(rigor: float, balance: Balance) -> float:
    r = balance.research
    return sigmoid((rigor - r.soundness_rigor_pivot) / r.soundness_rigor_scale)


def off_discipline_multiplier(breadth: float, balance: Balance) -> float:
    r = balance.research
    return min(1.0, r.breadth_base + r.breadth_per_point * breadth)


def effective_skill(
    insight: float,
    erudition: float,
    rigor: float,
    weights: StatWeights,
    *,
    off_discipline: bool,
    breadth: float,
    balance: Balance,
) -> float:
    """08: weighted Insight/Erudition/Rigor, penalized outside one's own discipline."""
    skill = weights.insight * insight + weights.erudition * erudition + weights.rigor * rigor
    if off_discipline:
        skill *= off_discipline_multiplier(breadth, balance)
    return skill


def equipment_multiplier(level: float, experimental: bool, balance: Balance) -> float:
    return 1.0 + balance.research.equipment_per_level * level if experimental else 1.0


def inspiration_multiplier(advisor_inspiration: float | None, balance: Balance) -> float:
    if advisor_inspiration is None:
        return 1.0
    return 1.0 + balance.research.inspiration_per_point * advisor_inspiration


def initial_confidence_logodds(apparent_rigor: float, author_prestige: float, balance: Balance) -> float:
    r = balance.research
    return (apparent_rigor - r.soundness_rigor_pivot) / r.soundness_rigor_scale + r.confidence_prestige_weight * math.log(
        1.0 + max(0.0, author_prestige)
    )


def per_term_probability(yearly: float) -> float:
    """Convert a yearly probability to a per-term one (three terms a year)."""
    return 1.0 - (1.0 - yearly) ** (1.0 / 3.0)


# --- estimates -----------------------------------------------------------------


def bayes_update(mean: float, sd: float, observation: float, obs_sd: float, sd_floor: float) -> tuple[float, float]:
    """Fold one noisy observation into a normal estimate (a 1-D Kalman step)."""
    prior_var = sd * sd
    obs_var = obs_sd * obs_sd
    gain = prior_var / (prior_var + obs_var)
    new_mean = mean + gain * (observation - mean)
    new_sd = max(sd_floor, math.sqrt(prior_var * obs_var / (prior_var + obs_var)))
    return new_mean, new_sd


# --- economy -------------------------------------------------------------------


def yearly_household_need(position: Position, age: int, e: Economy) -> float:
    """What a character must spend per year: by station, plus a family that forms with age."""
    need = e.household_need[position]
    if position == Position.STUDENT:
        return need
    f = e.family_need
    if age >= f.full_age:
        need += f.amount
    elif age > f.start_age:
        need += f.amount * (age - f.start_age) / (f.full_age - f.start_age)
    return need


def equipment_level_cost(current_level: float, e: Economy) -> float:
    return e.equipment_level_cost * (1.0 + e.equipment_level_cost_growth * current_level)
