"""When consequences take effect: answers given between terms, choices held over, people who die mid-term, and one
post a term (the audit after the game-over prompt)."""

from doktorvater.engine import ResolveDecision, apply_command, new_game
from doktorvater.engine.commands import CommandError, Retire
from doktorvater.engine.decisions import open_decision, prune_dead
from doktorvater.engine.model import Chair, DecisionOption, EventHook, Position, Vacancy
from doktorvater.engine.systems import appointments as AP
from doktorvater.engine.systems import dyads, events, lifecycle, salience

from .helpers import resolve_all


def _game(content):
    state = new_game(content, 1)
    resolve_all(state, content)
    return state


def _npc(state, uid=None, position=Position.ORDINARIUS, but=()):
    return next(c for c in state.living_characters()
                if c.id != state.player_character_id and c.id not in but and c.position == position
                and (uid is None or c.university_id == uid))


def _vacancy(state, uid, discipline, vid):
    chairs = state.universities[uid].chairs
    chairs.append(Chair(discipline_id=discipline))
    vac = Vacancy(id=vid, university_id=uid, chair_index=len(chairs) - 1, discipline_id=discipline,
                  rank="ordinarius", opened_term=state.date.index - 1, candidate_ids=[])
    state.vacancies.append(vac)
    return vac


def test_a_duration_counts_terms_of_work_whenever_it_begins(content):
    """An event at the end of a term and the player's answer between terms both start with the next term's work."""
    state = _game(content)
    between = state.until(2)  # between terms: the term about to run is the first
    first = state.date.index
    assert between == first + 1
    state._work_begun = True  # in the middle of the previous term, once its work had begun
    assert state.until(2) == state.date.index + 2
    state._work_begun = False
    p = state.player
    events.set_stat(state, content, p, "charm", 1.0, terms=2)
    assert p.modifiers[-1].until_term == first + 1  # reverted at the end of the second term of work
    dyads.schedule(state, "x", 1, {}, {})
    assert state.chains[-1].term == first  # the next step comes at the end of the term about to run


def test_a_term_restores_the_flag(content):
    from doktorvater.engine.turn import advance_term

    state = _game(content)
    advance_term(state, content)
    assert state._work_begun is False


def test_a_hook_about_someone_who_died_since_is_dropped(content, monkeypatch):
    state = _game(content)
    gone = _npc(state)
    alive = _npc(state, but=[gone.id])
    lifecycle.die(state, content, gone)
    fired = []
    monkeypatch.setattr(events, "try_fire", lambda st, ct, ev, roles=None, data=None, force=False: fired.append(
        (ev.trigger.hook, dict(roles or {}))) or False)
    state.event_hooks += [EventHook(kind="episode", roles={"sufferer": gone.id}),
                         EventHook(kind="episode", roles={"sufferer": alive.id})]
    events.run_events(state, content)
    who = [r.get("sufferer") for h, r in fired if h == "episode"]
    assert gone.id not in who and alive.id in who
    assert any(h == "death" and r.get("deceased") == gone.id for h, r in fired)  # the death itself still counts


def test_a_held_over_choice_comes_back_only_if_it_still_makes_sense(content):
    state = _game(content)
    other = _npc(state)
    ev = content.events["priority_dispute_won"]
    roles = {"loser": other.id, "finding": "f00001"}

    def held(character_id):
        return open_decision(state, events.EVENT, "x", [DecisionOption(id=o.id, label=o.id) for o in ev.options],
                             character_id=character_id, payload={"event_id": ev.id, "roles": roles, "data": {}})

    state.pending_decisions.clear()
    for who in (other.id, state.player_character_id):  # the first was asked of someone else (a predecessor)
        state.deferred_decisions.append(held(who))
    state.pending_decisions.clear()
    salience.gate(state, content)
    back = [d for d in state.pending_decisions if d.payload.get("held_over")]
    assert all(d.character_id == state.player_character_id for d in back)  # never the predecessor's
    lifecycle.die(state, content, other)
    state.pending_decisions.clear()
    state.deferred_decisions = [held(state.player_character_id)]
    state.pending_decisions.clear()
    salience.gate(state, content)
    assert not state.pending_decisions  # the other party has died


def test_a_choice_about_someone_who_died_this_term_is_dropped_or_locked(content):
    state = _game(content)
    state.pending_decisions.clear()
    a = _npc(state)
    b = _npc(state, but=[a.id])
    vote = open_decision(state, "academy_vote", "Whom?", [DecisionOption(id=a.id, label="a"), DecisionOption(id=b.id, label="b")],
                         character_id=state.player_character_id, payload={"academy_id": "x"})
    asked = open_decision(state, "npc_request", "A letter?", [DecisionOption(id="write", label="w"),
                                                              DecisionOption(id="decline", label="d")],
                          character_id=state.player_character_id, payload={"vacancy_id": "v", "candidate_id": a.id})
    lifecycle.die(state, content, a)
    prune_dead(state)
    assert asked not in state.pending_decisions
    assert vote in state.pending_decisions
    assert [o.enabled for o in vote.options] == [False, True] and vote.options[0].locked_reason == "has died"
    lifecycle.die(state, content, b)
    prune_dead(state)
    assert vote not in state.pending_decisions


def test_the_ministry_cannot_place_someone_already_placed_this_term(content):
    state = _game(content)
    p = state.player
    displaced = _npc(state)
    vac = _vacancy(state, "heidelberg", displaced.discipline_id, "v_min")
    vac.imposed_id, vac.displaced_id = p.id, displaced.id
    state.last_appointed[displaced.id] = state.work_index  # took another post in this round
    ev = content.events["ministry_imposes_on_you"]
    ctx = events.Ctx(ev, {"imposed": p.id, "displaced": displaced.id}, {"vacancy_id": vac.id}, p.id)
    events.apply_effects(state, content, [{"type": "appoint", "role": "displaced"}], ctx)
    assert state.universities["heidelberg"].chairs[vac.chair_index].holder_id is None
    assert vac.imposed_id is None and p.id in vac.declined_ids  # the faculty chooses again, not the player


def test_taking_a_call_turns_down_the_ministrys_offer(content):
    state = _game(content)
    p = state.player
    p.prestige = 2000
    state.universities["berlin"].prestige_by_discipline[p.discipline_id] = 200.0
    called = _vacancy(state, "berlin", p.discipline_id, "v_call")
    imposed = _vacancy(state, "leipzig", p.discipline_id, "v_min")
    displaced = _npc(state, "leipzig")
    imposed.imposed_id, imposed.displaced_id = p.id, displaced.id
    state.pending_decisions.clear()
    ev = content.events["ministry_imposes_on_you"]
    ctx = events.Ctx(ev, {"imposed": p.id, "displaced": displaced.id}, {"vacancy_id": imposed.id, "chair": "x"}, p.id)
    events.fire(state, content, ev, ctx)
    AP._offer_calls(state, content, [called])
    call = next(d for d in state.pending_decisions if d.kind == AP.CALL)
    apply_command(state, content, ResolveDecision(decision_id=call.id, option_id=AP.ACCEPT))
    assert p.university_id == "berlin"
    assert not any(d.kind == events.EVENT for d in state.pending_decisions)  # the ministry's offer is answered
    assert state.universities["leipzig"].chairs[imposed.chair_index].holder_id == displaced.id


def test_retiring_waits_for_the_open_choices(content):
    state = _game(content)
    state.player.birth_year = state.date.year - 80
    open_decision(state, "notice", "x", [DecisionOption(id="ok", label="ok")], character_id=state.player_character_id)
    try:
        apply_command(state, content, Retire())
    except CommandError as e:
        assert "choices" in str(e)
    else:
        raise AssertionError("retired with a choice open")
