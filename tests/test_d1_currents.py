"""D1 (12): currents, positions, public reputation, and the salience gate."""

import pytest

from doktorvater.engine import CommandError, SetPromptCap, apply_command, new_game
from doktorvater.engine.save import from_json, to_json
from doktorvater.engine.characters import generate_character
from doktorvater.engine.decisions import open_decision
from doktorvater.engine.model import DecisionOption, Position
from doktorvater.engine.systems import currents, economy, events, relationships, salience
from doktorvater.engine.view import player_view, person_view

from .helpers import play, resolve_all


def _game(content, seed=1):
    state = new_game(content, seed)
    resolve_all(state, content)
    return state


def _person(state, content, uni_id, discipline, position, *, prestige=10.0, age=40):
    c = generate_character(state, content, university=content.universities[uni_id], discipline_id=discipline,
                           position=position, birth_year=state.date.year - age)
    c.prestige = prestige
    state.characters[c.id] = c
    return c


# --- currents and temperature ------------------------------------------------------------------------------------

def test_currents_load_and_run_hot_in_their_periods(content):
    assert len(content.currents) == 8 and set(content.factions) >= {"liberal", "conservative", "catholic", "national", "radical"}
    t = lambda cid, y: currents.base_temperature(content, cid, y)
    assert t("liberal_conservative", 1848) > 80 > t("liberal_conservative", 1856)
    assert t("national", 1870) > t("national", 1880) and t("national", 1813) > t("national", 1830)
    assert t("confession", 1874) > 70 > t("confession", 1830)
    assert t("emancipation", 1879) > 70 > t("emancipation", 1890)
    assert t("science_faith", 1855) > t("science_faith", 1820)


def test_heat_from_events_fades_and_tagged_events_fire_more_when_hot(content):
    state = _game(content)
    before = currents.temperature(state, content, "social_question")
    currents.add_heat(state, "social_question", 30)
    assert currents.temperature(state, content, "social_question") == pytest.approx(min(100, before + 30))
    currents.year_end(state, content)
    assert state.current_heat["social_question"] == pytest.approx(30 * content.current_settings.heat_decay)
    cold = currents.event_weight(state, content, ["bildung"])  # 1810: quiet
    hot = currents.event_weight(state, content, ["romanticism"])  # 1810: hot
    assert cold < 1.0 < hot
    assert currents.event_weight(state, content, []) == 1.0


def test_tagged_research_counts_for_more_when_its_debate_is_hot(content):
    state = _game(content)
    assert currents.importance_factor(state, content, "higher_arithmetic") == 1.0  # untagged
    f1810 = currents.importance_factor(state, content, "medieval_sources")  # national and Romantic, 1810: warm to hot
    state.date = state.date.model_copy(update={"year": 1857})
    state._term_cache.clear()
    assert currents.importance_factor(state, content, "medieval_sources") < f1810


# --- positions ------------------------------------------------------------------------------------------------------

def test_positions_derive_from_who_someone_is_and_drift_with_their_acts(content):
    state = _game(content)
    lib = _person(state, content, "goettingen", "physics", Position.PRIVATDOZENT)
    con = _person(state, content, "goettingen", "physics", Position.PRIVATDOZENT)
    lib.ideology, con.ideology = "liberal", "conservative"
    lib.conviction = con.conviction = 0.9
    assert currents.position(content, lib, "liberal_conservative") > 0.5
    assert currents.position(content, con, "liberal_conservative") < -0.5
    cath = _person(state, content, "goettingen", "physics", Position.PRIVATDOZENT)
    cath.registered_religion, cath.ideology, cath.conviction = "catholic", "political_catholic", 0.9
    assert currents.position(content, cath, "confession") < -0.7
    # lukewarm hold their views loosely
    luke = lib.model_copy(deep=True)
    luke.conviction = 0.0
    assert abs(currents.position(content, luke, "liberal_conservative")) < abs(currents.position(content, lib, "liberal_conservative"))
    # a stand moves one's position a little, and it fades
    p0 = currents.position(content, con, "liberal_conservative")
    currents.take_stand(state, content, con, {"liberal_conservative": 1.0})
    assert currents.position(content, con, "liberal_conservative") > p0
    assert con.current_drift["liberal_conservative"] > 0
    for _ in range(80):
        currents.year_end(state, content)
    assert "liberal_conservative" not in con.current_drift


def test_far_apart_on_hot_currents_colleagues_drift_apart_but_friends_less(content):
    state = _game(content)
    a = _person(state, content, "leipzig", "physics", Position.PRIVATDOZENT)
    b = _person(state, content, "leipzig", "physics", Position.PRIVATDOZENT)
    a.romantic_axis, b.romantic_axis = 0.9, -0.9  # 1810: Romanticism runs hot
    f = relationships._friction(state, content)
    assert f is not None and f(a, b) > 0.5
    relationships.change(state, a.id, b.id, 60)
    friendly = relationships._friction(state, content)(a, b)
    state.relationships.clear()
    stranger = relationships._friction(state, content)(a, b)
    assert friendly == pytest.approx(stranger * content.current_settings.friend_shelter)


# --- public reputation ---------------------------------------------------------------------------------------------

def test_a_public_stand_moves_reputation_by_faction_and_has_effects(content):
    state = _game(content)
    p = state.player
    fee0 = economy.lecture_fee_per_month(state, content, p)
    currents.take_stand(state, content, p, {"liberal_conservative": 1.0})
    assert p.public_rep["liberal"] > 0 > p.public_rep["conservative"]
    assert "catholic" in p.public_rep and p.public_rep["catholic"] < 0
    assert economy.lecture_fee_per_month(state, content, p) > fee0  # the liberal public fills the hall
    # Göttingen's ministry (Hanover) favors conservatives: a loud liberal gets less goodwill from it
    assert currents.favor_factor(state, content, p) < 1.0
    # it's shown roughly, as words, never the number
    v = player_view(state, content)
    names = {s.faction: s for s in v.public_standing}
    assert "liberal" in names and names["liberal"].word in ("little known", "well regarded", "admired")
    assert not any(ch.isdigit() for ch in names["liberal"].word)
    # and it fades
    for _ in range(60):
        currents.year_end(state, content)
    assert not p.public_rep


def test_public_reputation_varies_and_is_not_prestige(content):
    state = _game(content)
    a = _person(state, content, "berlin", "history", Position.ORDINARIUS, prestige=90)
    b = _person(state, content, "berlin", "history", Position.ORDINARIUS, prestige=5)
    currents.take_stand(state, content, a, {"national": 1.0})
    currents.take_stand(state, content, b, {"national": 1.0})
    assert a.public_rep["national"] > b.public_rep["national"] > 0  # the eminent are watched more
    assert a.prestige == 90 and b.prestige == 5  # reputation with the public is its own score
    other = person_view(state, content, a.id)
    assert other.public_standing == [] or all(abs(a.public_rep[s.faction]) >= 20 for s in other.public_standing)


def test_event_options_with_a_stance_show_it_and_charge_stress_against_ones_position(content):
    state = _game(content)
    p = state.player
    p.ideology, p.conviction = "conservative", 0.9
    ev = content.events["public_declaration"]
    ctx = events.Ctx(ev, {}, {"current": "liberal_conservative", "current_name": "Liberal and conservative",
                             "pole_a": "constitution", "pole_b": "throne and altar"}, p.id)
    lib = next(o for o in ev.options if o.id == "for_first")
    con = next(o for o in ev.options if o.id == "for_second")
    assert events.stance_of(lib, ctx) == {"liberal_conservative": 1.0}
    parts = events.option_parts(state, content, lib, p, ctx)
    assert any("where you stand" in why and v > 0 for v, why in parts)
    assert not any("where you stand" in why for _, why in events.option_parts(state, content, con, p, ctx))
    tip = events._stress_tip(state, content, lib, p, ctx)
    assert "public stand" in tip and "liberals" in tip.lower()
    # people take the side they stand on
    assert events.temperament_weight(state, content, con, p, ctx) > events.temperament_weight(state, content, lib, p, ctx)


def test_hot_currents_bring_public_declarations(content):
    state = _game(content)
    state.date = state.date.model_copy(update={"year": 1848})
    state._term_cache.clear()
    hooks = 0
    for _ in range(20):
        state.event_hooks.clear()
        currents.year_end(state, content)
        hooks += sum(1 for h in state.event_hooks if h.kind == "hot_current" and h.data["current"] == "liberal_conservative")
    assert hooks >= 3


# --- the salience gate -----------------------------------------------------------------------------------------------

def _event_decision(state, content, ev_id, roles=None, data=None):
    ev = content.events[ev_id]
    return open_decision(state, events.EVENT, ev.text, [DecisionOption(id=o.id, label=o.label) for o in ev.options],
                         character_id=state.player_character_id,
                         payload={"event_id": ev_id, "title": ev.title, "roles": roles or {}, "data": data or {},
                                  "npc_choice": ev.options[-1].id})


def test_the_gate_caps_choices_holds_some_over_once_and_settles_the_rest(content):
    state = _game(content)
    p = state.player
    student = _person(state, content, p.university_id, p.discipline_id, Position.STUDENT, age=24)
    student.advisor_ids = [p.id]
    stranger = _person(state, content, "berlin", "chemistry", Position.ORDINARIUS)
    for i in range(5):
        _event_decision(state, content, "mensur", roles={"student": stranger.id})
    near = _event_decision(state, content, "mensur", roles={"student": student.id})
    salience.gate(state, content)
    kept = [d for d in state.pending_decisions if salience.gated(content, d)]
    assert len(kept) == state.prompt_cap
    assert near in kept  # their own student comes first
    assert len(state.deferred_decisions) == 6 - state.prompt_cap
    resolve_all(state, content)
    # next term: held-over choices come back once; outranked again, they are settled by temperament
    for i in range(3):
        _event_decision(state, content, "mensur", roles={"student": student.id})
    salience.gate(state, content)
    kept = [d for d in state.pending_decisions if salience.gated(content, d)]
    assert len(kept) == state.prompt_cap and not any(d.payload.get("held_over") for d in kept)
    assert not state.deferred_decisions
    assert any(e.kind == "digest" and "Settled without you" in e.text for e in state.log)


def test_own_doing_is_not_gated_and_the_cap_can_be_changed(content):
    state = _game(content)
    d = open_decision(state, "notice", "x", [DecisionOption(id="ok", label="Noted")])
    assert not salience.gated(content, d)
    with pytest.raises(CommandError):
        apply_command(state, content, SetPromptCap(cap=9))
    apply_command(state, content, SetPromptCap(cap=5))
    assert state.prompt_cap == 5 and player_view(state, content).prompt_cap == 5
    assert content.events["field_fever"].trigger.hook == "fieldwork"
    fever = _event_decision(state, content, "field_fever")
    assert not salience.gated(content, fever)


def test_saves_round_trip_with_currents_and_deferred_choices(content):
    state = _game(content)
    currents.add_heat(state, "national", 12)
    currents.take_stand(state, content, state.player, {"national": 1})
    for _ in range(6):
        _event_decision(state, content, "mensur", roles={"student": state.player.id})
    salience.gate(state, content)
    again = from_json(to_json(state))
    assert again.current_heat == state.current_heat and again.player.public_rep == state.player.public_rep
    assert [d.id for d in again.deferred_decisions] == [d.id for d in state.deferred_decisions]


def test_a_few_years_play_with_currents_is_deterministic(content):
    a, b = new_game(content, 7), new_game(content, 7)
    play(a, content, 9)
    play(b, content, 9)
    assert to_json(a) == to_json(b)
    assert player_view(a, content).currents[0].temperature >= player_view(a, content).currents[-1].temperature
