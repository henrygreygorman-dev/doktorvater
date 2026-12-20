"""D5 (12): advising styles, dyad events, interaction tiers and contact, bond events, chains, expeditions."""

from doktorvater.engine import new_game
from doktorvater.engine.commands import QueueInteraction, ResolveDecision, SetAdvisingStyle
from doktorvater.engine.model import EventHook, Position
from doktorvater.engine.save import from_json, to_json
from doktorvater.engine.session import Session
from doktorvater.engine.systems import dyads, events, interactions, relationships
from doktorvater.engine.systems.relationships import friendship

from .helpers import play, resolve_all


def _played(content, terms=3 * 12, seed=3):
    state = new_game(content, seed)
    resolve_all(state, content)
    play(state, content, terms)
    return state


def _student(state):
    """One of the player's students; if they have none, someone else's is moved over (the tests need a pair)."""
    p = state.player
    mine = state.students_index().get(p.id, [])
    if mine:
        return mine[0]
    s = next(c for c in sorted(state.living_characters(), key=lambda c: c.id) if c.position == Position.STUDENT)
    s.advisor_ids = [p.id]
    s.university_id = p.university_id
    s.discipline_id = p.discipline_id
    return s


def test_interactions_have_tiers_and_touches_are_cheap(content):
    defs = content.interactions.interactions
    assert defs["write_to"].tier_name == "touch" and defs["write_to"].cost <= 0.15
    assert defs["visit"].tier_name == "invest"
    assert defs["host_evening"].tier_name == "engage"
    for new in ("ask_wants", "gift", "host_evening", "write_author"):
        assert new in defs and new in interactions.HANDLERS


def test_returns_fall_for_the_same_person_within_a_term(content):
    state = _played(content, 3 * 4)
    p = state.player
    other = next(c for c in state.living_characters()
                 if c.id != p.id and c.position in (Position.ORDINARIUS, Position.EXTRAORDINARIUS))
    idef = content.interactions.interactions["write_to"]
    gains = []
    for _ in range(3):
        before = friendship(state, p.id, other.id)
        k = dyads.contact_factor(state, content, other.id)
        interactions.HANDLERS["write_to"](state, content, idef, other, {}, idef.cost)
        g = friendship(state, p.id, other.id) - before
        if k < 1.0 and g > 0:
            relationships.change(state, p.id, other.id, -g * (1.0 - k))
            g *= k
        dyads.record_contact(state, other.id)
        gains.append(g)
    assert gains[0] > gains[1] > gains[2] > 0
    dyads.term_start(state)
    assert dyads.contact_factor(state, content, other.id) == 1.0


def test_contact_slows_the_fading_at_a_distance(content):
    state = _played(content, 3 * 4)
    p = state.player
    far = [c for c in state.living_characters() if c.university_id and c.university_id != p.university_id
           and c.position == Position.ORDINARIUS][:2]
    a, b = far
    state.relationship(p.id, a.id).friendship = 50
    state.relationship(p.id, b.id).friendship = 50
    p.correspond_months = 0.0
    a.correspond_months = b.correspond_months = 0.0
    dyads.record_contact(state, a.id)
    relationships.year_end(state, content)
    assert friendship(state, p.id, a.id) > friendship(state, p.id, b.id)


def test_advising_style_changes_affinity_and_is_a_command(content):
    from doktorvater.engine.systems.advising import advise_student

    state = _played(content)
    s = _student(state)
    if s is None:
        return
    p = state.player
    s.traits, s.hidden_traits = [], []  # (some students chafe under close supervision: not this one)
    out = {}
    luck = state.rng.get_state()
    for style in ("hands_off", "close"):
        Session(content, state).command(SetAdvisingStyle(style_id=style))
        s.affinity_to_advisor = 30.0
        state.rng.set_state(luck)  # the same luck for both: only the style differs
        advise_student(state, content, p, s, 1.0)
        out[style] = s.affinity_to_advisor
    assert out["close"] > out["hands_off"]


def test_students_as_labor_moves_months_to_the_master(content):
    state = _played(content)
    p = state.player
    s = _student(state)
    if s is None or p.current_problem_id is None:
        return
    p.advising_style = "exploiter"
    s.current_problem_id = None
    months = {p.id: 2.0, s.id: 3.0}
    out = dyads.labor(state, content, months)
    assert out[s.id] < 3.0 and out[p.id] > 2.0


def test_dyad_events_fit_the_pair(content):
    """An event can fire only for a pair it fits: a pedantic-student event never for a speculative student."""
    state = _played(content)
    s = _student(state)
    if s is None:
        return
    data = dyads.dyad_data(state, content, state.player, s)
    data["method"] = "student_speculative"
    state.pending_decisions.clear()
    for _ in range(30):
        state.event_hooks.append(EventHook(kind="dyad", roles={"student": s.id}, data=dict(data)))
        events.run_events(state, content)
    fired = {d.payload.get("event_id") for d in state.pending_decisions}
    assert "dyad_pedantic" not in fired
    assert len([d for d in state.pending_decisions if d.payload.get("event_id", "").startswith("dyad_")]) >= 1


def test_one_event_per_occasion(content):
    state = _played(content)
    s = _student(state)
    if s is None:
        return
    state.pending_decisions.clear()
    state.event_hooks.append(EventHook(kind="dyad", roles={"student": s.id},
                                       data=dyads.dyad_data(state, content, state.player, s)))
    events.run_events(state, content)
    assert len([d for d in state.pending_decisions if d.payload.get("event_id", "").startswith("dyad_")]) <= 1


def test_a_chain_fires_its_next_step_when_due(content):
    state = _played(content, 3 * 4)
    p = state.player
    other = next(c for c in state.living_characters() if c.id != p.id and c.position == Position.ORDINARIUS)
    state.pending_decisions.clear()
    state._work_begun = True  # scheduled by an event, in the middle of a term
    dyads.schedule(state, "chain_travel_quarrel", 1, {"other": other.id}, {})
    events.run_events(state, content)
    assert not any(d.payload.get("event_id") == "chain_travel_quarrel" for d in state.pending_decisions)
    state.date = state.date.next()
    events.run_events(state, content)
    state._work_begun = False
    d = next(d for d in state.pending_decisions if d.payload.get("event_id") == "chain_travel_quarrel")
    before = friendship(state, p.id, other.id)
    Session(content, state).command(ResolveDecision(decision_id=d.id, option_id="let_it"))
    assert friendship(state, p.id, other.id) < before  # friends can become rivals


def test_queue_the_new_interactions(content):
    state = _played(content)
    s = _student(state)
    if s is None:
        return
    Session(content, state).command(QueueInteraction(interaction_id="ask_wants", target_id=s.id))
    assert state.interaction_queue[-1].interaction_id == "ask_wants"


def test_expeditions_record_trips_and_traits_matter(content):
    from doktorvater.engine.systems import fieldwork

    state = _played(content, 3 * 2)
    p = state.player
    p.traits = [t for t in p.traits if t not in ("cautious", "courageous")] + ["courageous"]
    brave = fieldwork.fit(content, p)
    p.traits = [t for t in p.traits if t != "courageous"] + ["cautious"]
    careful = fieldwork.fit(content, p)
    assert brave > careful
    assert content.fieldwork.kinds["expedition"].windfall_chance > 0


def test_d5_state_survives_a_save(content):
    state = _played(content)
    dyads.schedule(state, "chain_travel_idea", 2, {"other": state.player_character_id}, {})
    again = from_json(to_json(state))
    assert again.chains == state.chains and again.contact == state.contact and again.trips == state.trips
