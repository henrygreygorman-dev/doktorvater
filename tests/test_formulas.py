import math

import pytest

from doktorvater.engine import formulas as F
from doktorvater.engine.model import Position


def test_work_months_matches_spec(content):
    b = content.balance.budget
    assert F.work_months_per_term(0, b) == pytest.approx(2.0)
    assert F.work_months_per_term(10, b) == pytest.approx(4.0)
    assert F.work_months_per_term(20, b) == pytest.approx(6.0)


def test_scutwork_multiplier_matches_spec(content):
    b = content.balance.budget
    assert F.scutwork_cost_multiplier(0, b) == pytest.approx(1.5)
    assert F.scutwork_cost_multiplier(10, b) == pytest.approx(1.0)
    assert F.scutwork_cost_multiplier(20, b) == pytest.approx(0.5)


def test_slippage(content):
    b = content.balance.budget
    assert F.slippage_fraction(5, b) == pytest.approx(0.15)
    assert F.slippage_fraction(10, b) == 0.0
    assert F.slippage_fraction(15, b) == 0.0


def test_teaching_obligations(content):
    b = content.balance.budget
    assert F.teaching_months(Position.ORDINARIUS, True, b) == 1.0
    assert F.teaching_months(Position.PRIVATDOZENT, True, b) == 0.5
    assert F.teaching_months(Position.ORDINARIUS, False, b) == 0.0


def test_soundness_probability(content):
    assert F.soundness_probability(8, content.balance) == pytest.approx(0.5)
    assert F.soundness_probability(13, content.balance) == pytest.approx(0.881, abs=1e-3)


def test_sigmoid_is_stable_at_extremes():
    assert F.sigmoid(-1000) == 0.0
    assert F.sigmoid(1000) == 1.0
    assert F.sigmoid(0) == 0.5


def test_aging_deltas(content):
    a = content.balance.aging
    assert F.yearly_aging_deltas(25, a) == {"insight": 0.2, "rigor": 0.2}
    assert F.yearly_aging_deltas(35, a) == {"rigor": 0.2}
    assert F.yearly_aging_deltas(50, a) == {"insight": -0.15, "forbearance": -0.1}
    assert F.yearly_aging_deltas(60, a) == {"insight": -0.15, "sitzfleisch": -0.2, "forbearance": -0.1}


def test_mortality_doubles_every_eight_years(content):
    m = content.balance.mortality
    assert F.yearly_death_probability(40, m) == pytest.approx(0.01)
    assert F.yearly_death_probability(48, m) == pytest.approx(0.02)
    assert F.yearly_death_probability(10, m) == 0.0
    assert F.yearly_death_probability(200, m) == 1.0


def test_bayes_update_moves_toward_observation_and_respects_floor():
    mean, sd = F.bayes_update(10.0, 4.0, 14.0, 4.0, 1.0)
    assert mean == pytest.approx(12.0)
    assert sd == pytest.approx(math.sqrt(8.0))
    for _ in range(100):
        mean, sd = F.bayes_update(mean, sd, 14.0, 4.0, 1.0)
    assert sd == 1.0
    assert mean == pytest.approx(14.0, abs=0.01)


def test_estimate_reaches_floor_in_about_fifteen_months(content):
    e = content.balance.estimates
    sd, months = e.signal_sd, 0
    while sd > e.sd_floor:
        _, sd = F.bayes_update(0.0, sd, 0.0, e.observation_sd, e.sd_floor)
        months += 1
    assert 10 <= months <= 18


def test_household_need_rises_with_station_and_age(content):
    e = content.economy
    student = F.yearly_household_need(Position.STUDENT, 22, e)
    young_pd = F.yearly_household_need(Position.PRIVATDOZENT, 26, e)
    mid_pd = F.yearly_household_need(Position.PRIVATDOZENT, 34, e)
    ordinarius = F.yearly_household_need(Position.ORDINARIUS, 45, e)
    assert student < young_pd < mid_pd < ordinarius
    assert mid_pd == pytest.approx(e.household_need[Position.PRIVATDOZENT] + e.family_need.amount / 2)


def test_equipment_cost_rises_with_level(content):
    e = content.economy
    assert F.equipment_level_cost(0, e) == e.equipment_level_cost
    assert F.equipment_level_cost(4, e) > F.equipment_level_cost(1, e)
