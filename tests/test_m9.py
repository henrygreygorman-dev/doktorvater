"""M9 (docs/10): people. Knowledge with sources and evidence, interactions paid from the pools, stress."""

import json

import pytest

from doktorvater.engine import load_content, new_game
from doktorvater.engine.calendar import Term
from doktorvater.engine.characters import generate_character
from doktorvater.engine.commands import CancelInteraction, CommandError, QueueInteraction, apply_command
from doktorvater.engine.content import EventOptionDef
from doktorvater.engine.model import ActionType, Position
from doktorvater.engine.save import from_json, to_json
from doktorvater.engine.session import Session
from doktorvater.engine.systems import events, interactions, knowledge, relationships, stress
from doktorvater.engine.systems.budget import compute_budget
from doktorvater.engine.turn import advance_term
from doktorvater.engine.view import person_view, player_view

from .helpers import play, resolve_all

A = ActionType


def _game(content, seed=1):
    state = new_game(content, seed)
    resolve_all(state, content)
    return state


def _person(state, content, uni="berlin", discipline="physics", position=Position.ORDINARIUS, age=45, traits=None):
    c = generate_character(state, content, university=content.universities[uni], discipline_id=discipline,
                           position=position, birth_year=state.date.year - age)
    if traits is not None:
        c.traits, c.hidden_traits = list(traits), []
    state.characters[c.id] = c
    return c


# --- knowledge ----------------------------------------------------------------------------------


def test_a_better_account_replaces_a_worse_one_but_not_the_reverse(content):
    state = _game(content)
    c = _person(state, content, traits=["vain"])
    assert knowledge.learn(state, c.id, "trait", "vain", True, "rumor")
    assert knowledge.learn(state, c.id, "trait", "vain", True, "visit")  # better
    assert not knowledge.learn(state, c.id, "trait", "vain", True, "rumor")  # worse, same value
    (f,) = knowledge.known_traits(state, c.id)
    assert f.source == "visit" and f.reliability == pytest.approx(0.9)


def test_traits_are_seen_only_with_evidence(content):
    state = _game(content)
    c = _person(state, content, traits=["combative"])
    view = player_view(state, content, eager=True)
    assert view.characters[c.id].traits == []
    assert not knowledge.observe(state, c, "generous", "public", "nothing")  # they aren't
    assert knowledge.observe(state, c, "combative", "public", "refuted Weber's result, 1842")
    pv = person_view(state, content, c.id)
    assert [(t.key, t.evidence) for t in pv.traits] == [("combative", "refuted Weber's result, 1842")]
    assert player_view(state, content).characters[c.id].traits == ["combative"]


def test_the_founder_knows_some_of_their_colleagues(content):
    state = new_game(content, 3)
    p = state.player
    colleagues = [c for c in state.living_characters() if c.university_id == p.university_id and c.id != p.id]
    assert colleagues and any(knowledge.known_traits(state, c.id) for c in colleagues if c.traits)
    for c in colleagues:
        for f in knowledge.known_traits(state, c.id):
            assert f.source == "colleague" and f.key in c.traits


def test_the_heir_inherits_knowledge_at_half_reliability(content):
    state = _game(content)
    old = state.player
    stranger = _person(state, content, uni="leipzig", traits=["honest"])
    knowledge.learn(state, stranger.id, "trait", "honest", True, "visit")
    heir = _person(state, content, uni=old.university_id, discipline=old.discipline_id,
                    position=Position.PRIVATDOZENT, age=35)
    heir.advisor_ids = [old.id]
    state.player_character_id = heir.id  # as succession does, before inheriting
    knowledge.inherit(state, content, old, heir)
    (f,) = knowledge.known_traits(state, stranger.id)
    assert f.source == "inherited" and f.reliability == pytest.approx(0.45) and f.via_id == old.id
    # The heir knows their own teacher first-hand.
    assert {f.key for f in knowledge.known_traits(state, old.id)} == set(old.traits)
    assert all(f.source == "advised" for f in knowledge.known_traits(state, old.id))


def test_the_person_view_shows_ranges_not_true_gifts(content):
    state = _game(content)
    c = _person(state, content)
    pv = person_view(state, content, c.id)
    assert "insight" not in pv.stats_visible and "rigor" not in pv.stats_visible
    lo, hi = pv.estimate_ranges["insight"]
    assert lo < hi and pv.estimate_source == "reputation"
    dump = pv.model_dump_json()
    assert "stats_true" not in dump and "vulnerability" not in dump and "hidden_traits" not in dump


# --- interactions -------------------------------------------------------------------------------


def _give_months(state, content, pool=A.CORRESPOND, share=0.3):
    p = state.player
    p.allocation = {a: 0.0 for a in ActionType}
    p.allocation[A.RESEARCH] = 1.0 - share
    p.allocation[pool] = share


def test_a_letter_is_paid_from_correspondence_and_warms_the_friendship(content):
    state = _game(content)
    c = _person(state, content, uni="leipzig")
    _give_months(state, content)
    apply_command(state, content, QueueInteraction(interaction_id="write_to", target_id=c.id))
    assert len(state.interaction_queue) == 1
    view = player_view(state, content)
    assert view.player.budget.reserved_months == {"correspond": 0.1}  # a touch (D5.2)
    play(state, content, 1)
    assert not state.interaction_queue
    assert relationships.friendship(state, state.player.id, c.id) > 0
    assert any(e.kind == "interaction" and c.name in e.text for e in state.log)
    assert knowledge.fact(state, c.id, "work", "problem") is not None


def test_a_thin_pool_pays_over_several_terms(content):
    state = _game(content)
    c = _person(state, content, uni="leipzig")
    _give_months(state, content, share=0.02)
    apply_command(state, content, QueueInteraction(interaction_id="write_to", target_id=c.id))
    play(state, content, 1)
    (q,) = state.interaction_queue
    assert 0 < q.paid < 0.25 and "under way" in q.waiting
    play(state, content, 6)
    assert not state.interaction_queue


def test_a_visit_away_waits_for_the_vacation(content):
    state = _game(content)
    assert state.date.term != Term.VACATION
    c = _person(state, content, uni="leipzig", age=35)
    _give_months(state, content, pool=A.CULTIVATE, share=0.4)
    apply_command(state, content, QueueInteraction(interaction_id="visit", target_id=c.id))
    play(state, content, 1)
    if state.date.term != Term.VACATION:
        assert state.interaction_queue and state.interaction_queue[0].waiting == "waits for the vacation"
    play(state, content, 3)
    assert not state.interaction_queue
    assert relationships.friendship(state, state.player.id, c.id) >= 8


def test_gates_say_why(content):
    state = _game(content)
    c = _person(state, content, uni="leipzig")
    with pytest.raises(CommandError, match="nothing to repair"):
        apply_command(state, content, QueueInteraction(interaction_id="reconcile", target_id=c.id))
    with pytest.raises(CommandError, match="only your own students"):
        apply_command(state, content, QueueInteraction(interaction_id="talk_future", target_id=c.id))
    with pytest.raises(CommandError, match="beaten or refuted"):
        apply_command(state, content, QueueInteraction(interaction_id="gracious_letter", target_id=c.id))
    relationships.change(state, state.player.id, c.id, -50)
    apply_command(state, content, QueueInteraction(interaction_id="reconcile", target_id=c.id))
    qid = state.interaction_queue[0].id
    apply_command(state, content, CancelInteraction(queue_id=qid))
    assert not state.interaction_queue


def test_the_person_view_lists_the_twelve_actions(content):
    state = _game(content)
    c = _person(state, content, uni="leipzig")
    pv = person_view(state, content, c.id)
    assert len(pv.actions) == len(content.interactions.interactions) + 1  # and the invitation to collaborate
    assert {a.id for a in pv.actions if a.locked is None} >= {"write_to", "ask_work", "visit"}


# --- stress -------------------------------------------------------------------------------------


def test_stress_costs_work_months_by_level_and_an_episode_stops_lectures(content):
    state = _game(content)
    p = state.player
    full = compute_budget(p, content, state.date, has_students=False)
    p.stress = 80
    strained = compute_budget(p, content, state.date, has_students=False)
    assert strained.total_months == pytest.approx(full.total_months * 0.7, rel=1e-6)
    p.episode_until = state.date.index + 1
    ill = compute_budget(p, content, state.date, has_students=False)
    assert ill.teaching_months == 0.0
    assert ill.total_months == pytest.approx(full.total_months * 0.3, rel=1e-6)


def test_acting_against_type_shows_its_price_and_costs_it(content):
    state = _game(content)
    p = state.player
    p.traits = ["perfectionist"]
    assert stress.price_label(content, p, "rush") == " (+12 stress)"
    assert "\u22123 stress" in stress.price_label(content, p, "hold")
    stress.choice(state, content, p, "rush")
    assert p.stress == 12 and state.stress_notes[-1].reason == "against your Perfectionist nature"


def test_acting_against_conviction_scales_with_conviction(content):
    state = _game(content)
    p = state.player
    p.ideology, p.conviction, p.stress = "liberal", 0.5, 0.0
    o = EventOptionDef(id="x", label="Sign the loyal address", against_ideologies=["liberal"])
    assert events.option_price(content, o, p) == pytest.approx(15.0)
    events._option_stress(state, content, o, p)
    assert p.stress == pytest.approx(15.0)


def test_chronic_stress_does_not_spoil_a_vacation(content):
    state = _game(content)
    c = state.player
    stress.add(state, content, c, 5, "debt", chronic=True)
    assert not c.stressed_this_term
    stress.add(state, content, c, 5, "scooped")
    assert c.stressed_this_term


def test_the_player_sees_their_stress_and_why(content):
    state = _game(content)
    p = state.player
    stress.circumstance(state, content, p, "scooped", "scooped")
    view = player_view(state, content)
    assert view.player.stress == 12 and view.player.stress_level == 0
    assert view.player.stress_notes[0].reason == "scooped"
    assert "vulnerability" not in view.model_dump_json()


def test_only_one_coping_trait_below_level_three(content):
    c2 = load_content(overrides={"stress.coping.chance_per_year": 1.0})
    state = _game(c2)
    npc = _person(state, c2, traits=["honest"])
    npc.stress = 60
    for _ in range(5):
        stress.year_end(state, c2)
    assert sum(m.startswith("coping:") for m in npc.marks) == 1


def test_an_episode_of_a_colleague_asks_the_player(content):
    state = _game(content)
    p = state.player
    c = _person(state, content, uni=p.university_id, discipline=p.discipline_id, traits=["honest"])
    c.stress, c.vulnerability = 90, 1.0
    c2 = load_content(overrides={"stress.episode.chance_per_term": 1.0})
    stress._episodes(state, c2, c, state.date.index)
    assert c.episode_until is not None
    assert state.event_hooks and state.event_hooks[-1].kind == "episode"


# --- determinism and saves ----------------------------------------------------------------------


def _run(seed, terms):
    content = load_content()
    s = Session.new(seed, content)
    state = s._state
    c = next(x for x in state.living_characters() if x.id != state.player.id and x.position == Position.ORDINARIUS)
    _give_months(state, content)
    apply_command(state, content, QueueInteraction(interaction_id="write_to", target_id=c.id))
    play(state, content, terms)
    return to_json(state)


def test_people_are_deterministic_and_survive_a_save():
    a, b = _run(5, 30), _run(5, 30)
    assert a == b
    state = from_json(a)
    assert to_json(state) == a
    data = json.loads(a)
    assert data["knowledge"] and "interaction_queue" in data and "stress_notes" in data


def test_the_web_bridge_serves_a_person():
    from doktorvater.web.bridge import WebGame

    g = WebGame()
    g.new(2)
    view = json.loads(g.view())
    cid = next(iter(view["characters"]))
    pv = json.loads(g.person(cid))
    assert pv["id"] == cid and "actions" in pv
    assert json.loads(g.person("nobody")) is None
