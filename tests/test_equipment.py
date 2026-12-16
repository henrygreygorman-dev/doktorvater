"""M6: equipment and institutes (04 "Equipment and institutes")."""

import pytest

from doktorvater.engine import BuyEquipment, CommandError, PetitionInstitute, apply_command, new_game, player_view
from doktorvater.engine.characters import generate_character
from doktorvater.engine.model import Position
from doktorvater.engine.systems import equipment as EQ
from doktorvater.engine.systems import problems as PR
from doktorvater.engine.systems import research, students
from doktorvater.engine.systems.awareness import learn


def _physicist(state, content, uni="goettingen", position=Position.ORDINARIUS):
    p = state.player
    p.discipline_id, p.university_id, p.position = "physics", uni, position
    return p


def test_level_cost_rises_with_level(content):
    k = content.equipment["galvanic_apparatus"]
    assert EQ.level_cost(k, 0) == k.cost
    assert EQ.level_cost(k, 3) > EQ.level_cost(k, 1) > EQ.level_cost(k, 0)


def test_apparatus_speeds_only_the_programs_it_serves(content):
    state = new_game(content, 1)
    for u in state.universities.values():
        u.equipment = {}
    uni = state.universities["goettingen"]
    assert EQ.multiplier(state, content, uni.id, "electromagnetism") == 1.0
    uni.equipment = {"galvanic_apparatus": 3}
    k = content.equipment["galvanic_apparatus"]
    n = len(state.universities)
    # judged against the period norm: the mean level across universities
    assert EQ.multiplier(state, content, uni.id, "electromagnetism") == pytest.approx(1 + k.per_level * (3 - 3 / n))
    assert EQ.multiplier(state, content, "marburg", "electromagnetism") == pytest.approx(1 - k.per_level * 3 / n)
    assert EQ.multiplier(state, content, uni.id, "comparative_philology") == 1.0
    assert EQ.multiplier(state, content, None, "electromagnetism") == content.balance.equipment.min_multiplier


def test_a_problem_that_needs_apparatus_cannot_be_attempted_without_it(content):
    state = new_game(content, 1)
    p = _physicist(state, content, uni="marburg")
    pr = state.problems["em_absolute_units"]
    pr.requires, pr.earliest_year = [], None
    learn(state, p, pr, "test")
    state.universities["marburg"].equipment.pop("magnetic_observatory", None)
    assert EQ.lacking(state, p, pr) == {"magnetic_observatory": 1}
    assert pr.id not in {x.id for x in PR.attemptable_by(state, p.id)}
    assert research.expected_progress_per_month(state, content, p, pr) == 0.0
    v = player_view(state, content).problems[pr.id]
    assert not v.attemptable and v.needs_equipment == ["Magnetic observatory 1"]
    state.universities["marburg"].equipment["magnetic_observatory"] = 1
    assert pr.id in {x.id for x in PR.attemptable_by(state, p.id)}
    assert research.expected_progress_per_month(state, content, p, pr) > 0


def test_unpaid_upkeep_lets_apparatus_decay(content):
    state = new_game(content, 3)
    uni = state.universities["marburg"]
    uni.funding = 0.0
    uni.equipment = {"galvanic_apparatus": 5}
    uni.equipment_fund = 0.0
    for _ in range(12):
        EQ.year_end(state, content)
    assert uni.equipment["galvanic_apparatus"] < 5


def test_a_funded_university_buys_apparatus_its_professors_can_use(content):
    state = new_game(content, 3)
    uni = state.universities["berlin"]
    before = sum(uni.equipment.values())
    uni.funding = 200_000.0
    for _ in range(5):
        EQ.year_end(state, content)
    assert sum(uni.equipment.values()) > before
    used = {d for ch in uni.chairs for d in [ch.discipline_id]}
    for k, lvl in uni.equipment.items():
        kind = content.equipment[k]
        assert lvl <= kind.max_level
        assert set(kind.disciplines) & used
        assert kind.earliest_year is None or kind.earliest_year <= state.date.year


def test_buying_apparatus_costs_the_player_money(content):
    state = new_game(content, 1)
    p = _physicist(state, content)
    uni = state.universities["goettingen"]
    k = content.equipment["galvanic_apparatus"]
    level = uni.equipment.get(k.id, 0)
    p.money = 0.0
    with pytest.raises(CommandError, match="costs"):
        apply_command(state, content, BuyEquipment(kind_id=k.id))
    p.money = 10_000.0
    apply_command(state, content, BuyEquipment(kind_id=k.id))
    assert uni.equipment[k.id] == level + 1
    assert p.money == pytest.approx(10_000.0 - EQ.level_cost(k, level))
    with pytest.raises(CommandError, match="not apparatus for your field"):
        apply_command(state, content, BuyEquipment(kind_id="manuscript_collections"))


def test_the_workshop_view_lists_the_players_apparatus(content):
    state = new_game(content, 1)
    _physicist(state, content)
    w = player_view(state, content).workshop
    assert w is not None and w.university_name == "Göttingen"
    ids = {o.kind_id for o in w.offers}
    assert "galvanic_apparatus" in ids and "manuscript_collections" not in ids
    offer = next(o for o in w.offers if o.kind_id == "magnetic_observatory")
    assert offer.locked_reason and "1832" in offer.locked_reason  # the game starts in 1810


def test_petitioning_for_an_institute(content):
    state = new_game(content, 5)
    p = _physicist(state, content)
    state.date = state.date.model_copy(update={"year": 1850})
    uni = state.universities["goettingen"]
    uni.institutes = []
    p.prestige = 100.0
    p.stats_true.respectability = 20.0
    why, chance = EQ.petition_status(state, content, p)
    assert why is None and chance > 0.8
    won = EQ.petition(state, content, p)
    assert p.prestige == pytest.approx(100.0 - content.balance.equipment.petition_prestige)
    if won:
        assert "physics" in uni.institutes
        assert uni.equipment.get("magnetic_observatory", 0) >= 1
        assert "already has" in EQ.petition_status(state, content, p)[0]
    else:
        assert "refused" in EQ.petition_status(state, content, p)[0]


def test_only_an_ordinarius_may_petition(content):
    state = new_game(content, 5)
    _physicist(state, content, position=Position.PRIVATDOZENT)
    with pytest.raises(CommandError, match="Ordinarius"):
        apply_command(state, content, PetitionInstitute())


def test_an_institutes_assistants_do_not_drift_away(content):
    state = new_game(content, 7)
    uni = state.universities["leipzig"]
    content_pd = []
    for i in range(4):
        c = generate_character(state, content, university=content.universities["leipzig"], discipline_id="chemistry",
                               position=Position.PRIVATDOZENT, birth_year=state.date.year - 35)
        c.doctorate_term = state.date.index - 60 - i  # long past the attrition threshold
        state.characters[c.id] = c
        content_pd.append(c)
    EQ.found_institute(state, content, uni, "chemistry", None)
    keep = EQ.assistant_ids(state, content, uni, "chemistry")
    assert len(keep) == content.institutes["chemistry"].assistants
    for _ in range(30):
        students.privatdozent_attrition(state, content)
    for c in content_pd:
        if c.id in keep:
            assert c.position == Position.PRIVATDOZENT
