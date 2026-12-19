"""Chair growth: the university system expands where reputation and standing are."""

from doktorvater.engine import load_content, new_game
from doktorvater.engine.systems import institutions


def test_reputation_and_standing_raise_the_chance_of_new_chairs(content):
    state = new_game(content, 1)
    base = institutions.chair_growth_chance(state, content, "goettingen", "chemistry")
    state.discipline_reputation["chemistry"] = 50.0
    assert institutions.chair_growth_chance(state, content, "goettingen", "chemistry") > base
    state.universities["goettingen"].prestige_by_discipline["chemistry"] *= 4
    assert institutions.chair_growth_chance(state, content, "goettingen", "chemistry") > base * 2


def test_new_chairs_are_founded_and_capped(content):
    eager = load_content(overrides={"balance.institutions.chair_growth_base": 10.0})
    state = new_game(eager, 1)
    for _ in range(10):
        institutions.year_end(state, eager)
    cap = eager.balance.institutions.max_chairs_per_discipline
    from doktorvater.engine.systems.disciplines import active
    for u in state.universities.values():
        for d in active(state, eager):  # (fields that haven't emerged get no chairs)
            if u.prestige_by_discipline.get(d, 0.0) > 0:  # (nor where the university has no standing in them: D6)
                assert sum(ch.discipline_id == d for ch in u.chairs) == cap
    assert any(e.kind == "institution" for e in state.log)


def test_reputation_decays(content):
    state = new_game(content, 1)
    state.discipline_reputation["physics"] = 10.0
    institutions.year_end(state, content)
    assert state.discipline_reputation["physics"] == 10.0 * content.balance.institutions.reputation_decay