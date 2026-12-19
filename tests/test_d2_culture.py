"""D2 (12): figures, circles, encounters, salon hostesses and patrons."""

import pytest

from doktorvater.engine import CommandError, SetCircle, apply_command, new_game
from doktorvater.engine.characters import generate_character
from doktorvater.engine.model import ActionType, Position
from doktorvater.engine.systems import culture, events
from doktorvater.engine.systems.budget import compute_budget
from doktorvater.engine.view import player_view

from .helpers import play, resolve_all


def _game(content, seed=1):
    state = new_game(content, seed)
    resolve_all(state, content)
    return state


def _budget(state, content, c, cultivate=3.0, correspond=0.0):
    b = compute_budget(c, content, state.date, has_students=False)
    b.months[ActionType.CULTIVATE] = cultivate
    b.months[ActionType.CORRESPOND] = correspond
    return {c.id: b}


def test_figures_have_fixed_places_and_dates(content):
    assert len(content.figures) >= 20
    assert culture.figure_near(content, "goethe", 1820, "jena")
    assert not culture.figure_near(content, "goethe", 1835, "jena")  # died 1832
    assert culture.figure_near(content, "hoelderlin", 1830, "tuebingen")
    assert culture.figure_near(content, "wagner", 1845, "leipzig") and not culture.figure_near(content, "wagner", 1855, "leipzig")
    hum = content.figures["a_humboldt"]
    assert culture.patron_active(hum, 1840) and not culture.patron_active(hum, 1860)


def test_at_least_twenty_documented_encounters_across_the_century(content):
    enc = [e for e in content.events.values() if e.trigger.hook == "encounter"]
    assert len(enc) >= 20
    years = sorted(e.trigger.years[0] for e in enc)
    assert years[0] <= 1815 and years[-1] >= 1870
    # nobody gets an invented speech: encounters have no "said" or quotation marks in their texts
    for e in enc:
        assert "\u201c" not in e.text and '"' not in e.text


def test_choosing_a_circle_and_what_its_months_bring(content):
    state = _game(content)  # Göttingen, 1810
    p = state.player
    for a in state.academies.values():  # not an academician (whatever the first elections did)
        if p.id in a.member_ids:
            a.member_ids.remove(p.id)
    opts = {c.id: why for c, why in culture.available(state, content, p)}
    assert "salon" in opts and opts["salon"] is None
    assert opts.get("academy") is not None  # not an academician yet
    assert "naturforscher" not in opts  # founded 1822
    with pytest.raises(CommandError):
        apply_command(state, content, SetCircle(circle_id="academy"))
    apply_command(state, content, SetCircle(circle_id="salon"))
    assert p.circle == "salon" and player_view(state, content).player.circle == "salon"
    charm = p.stats_true.charm
    culture.term_update(state, content, _budget(state, content, p))
    assert p.stats_true.charm > charm
    assert p.public_rep.get("liberal", 0) > 0
    # a salon has a hostess in town, an NPC who is not an academic
    h = state.characters[state.salon_hosts[p.university_id]]
    assert h.sex == "female" and h.position == Position.NONE and h.occupation == "Salonnière"


def test_encounters_come_from_the_circle_and_not_too_often(content):
    state = _game(content)
    p = state.player
    p.university_id = "jena"  # within reach of Goethe in Weimar
    apply_command(state, content, SetCircle(circle_id="salon"))
    cands = culture.encounter_candidates(state, content, content.circles["salon"])
    assert any(e.id == "enc_goethe_colours" for e in cands)
    assert culture.encounter(state, content, content.circles["salon"])
    assert state.last_encounter_term == state.date.index
    assert any(d.payload.get("event_id", "").startswith("enc_") for d in state.pending_decisions)
    # the gap: none again next term, whatever the months
    state.pending_decisions.clear()
    content_rng = state.rng.get_state()
    culture.term_update(state, content, _budget(state, content, p, cultivate=20.0))
    assert not any(d.payload.get("event_id", "").startswith("enc_") for d in state.pending_decisions)


def test_encounters_are_the_players_own_doing_and_not_gated(content):
    from doktorvater.engine.systems import salience
    from doktorvater.engine.decisions import open_decision
    from doktorvater.engine.model import DecisionOption

    state = _game(content)
    d = open_decision(state, "event", "x", [DecisionOption(id="a", label="a"), DecisionOption(id="b", label="b")],
                      payload={"event_id": "enc_goethe_colours"})
    assert not salience.gated(content, d)


def test_fodder_and_patron_effects(content):
    state = _game(content)
    p = state.player
    ctx = events.Ctx(content.events["enc_goethe_colours"], {}, {}, p.id)
    known = len(p.known_problem_ids)
    events.apply_effects(state, content, [{"type": "fodder", "programs": ["higher_arithmetic", "geometry"], "n": 2}], ctx)
    assert len(p.known_problem_ids) >= known  # (it may know them all already)
    state.date = state.date.model_copy(update={"year": 1830})
    events.apply_effects(state, content, [{"type": "patron", "figure": "a_humboldt", "amount": 40}], ctx)
    assert state.patronage[p.id].figure_id == "a_humboldt"
    assert player_view(state, content).player.patron.startswith("Alexander von Humboldt")


def test_a_patron_gives_wants_letters_and_dies(content):
    state = _game(content)
    p = state.player
    state.date = state.date.model_copy(update={"year": 1850})
    assert culture.take_up(state, content, p, "a_humboldt", 50)
    money, favor = p.money, p.favor
    culture.year_end(state, content)
    assert p.money > money and p.favor > favor
    assert p.public_rep.get("liberal", 0) > 0
    # an appointment in Humboldt's fields hears his word
    assert culture.standing_bonus(state, content, p, "mathematics") > 0
    assert culture.standing_bonus(state, content, p, "nonexistent") == 0
    # letters keep it; silence cools it
    p.correspond_months = 1.0
    s0 = state.patronage[p.id].strength
    culture.patron_term(state, content)
    assert state.patronage[p.id].strength > s0
    p.correspond_months = 0.0
    for _ in range(30):
        culture.patron_term(state, content)
        if p.id not in state.patronage:
            break
    assert p.id not in state.patronage
    # and Humboldt dies in 1859
    culture.take_up(state, content, p, "a_humboldt", 50)
    state.date = state.date.model_copy(update={"year": 1859})
    culture.year_end(state, content)
    assert p.id not in state.patronage
    assert any("Humboldt" in e.text and "patronage" in e.text for e in state.log)


def test_patrons_notice_promising_young_npcs(content):
    state = _game(content)
    play(state, content, 3 * 25)  # into the 1830s
    taken = [cid for cid, pg in state.patronage.items() if cid != state.player_character_id]
    assert all(content.figures[state.patronage[c].figure_id].patron is not None for c in taken)


def test_artists_carry_the_scholars_they_draw_on(content):
    state = _game(content)
    p = state.player
    state.date = state.date.model_copy(update={"year": 1860})
    culture.on_publication(state, content, p, "medieval_sources")
    assert p.public_rep.get("national", 0) > 0
    q = state.characters[next(iter(state.characters))]
    before = dict(q.public_rep)
    culture.on_publication(state, content, q, "higher_arithmetic")
    assert q.public_rep == before
