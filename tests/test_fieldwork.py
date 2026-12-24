"""Coming home from the field, the error found before the work counts as done, and how NPCs pay for expeditions
(playtest notes after the priority-dispute cap)."""

import pytest

from doktorvater.engine import (
    ChooseProblem, ComeHome, CommandError, PublishFinding, ResolveDecision, RushPublication, advance_term, apply_command,
    new_game,
)
from doktorvater.engine.model import EventHook, Position
from doktorvater.engine.systems import awareness, collaboration, events, fieldwork, problems
from doktorvater.engine.systems import research as R
from doktorvater.sim.policies import POLICIES

from .helpers import resolve_all


def _game(content, seed=1):
    state = new_game(content, seed)
    resolve_all(state, content)
    return state


def _field(state, pid="hi_saxon_charters", who=None):
    p = state.problems[pid]
    p.requires, p.earliest_year = [], None
    awareness.learn(state, who or state.player, p)
    assert problems.is_open(state, p)
    return p


def _away(content, seed=1, pid="hi_saxon_charters", party=()):
    """The player in the field, with the work all but finished."""
    state = _game(content, seed)
    p = _field(state, pid)
    state.player.money = 1e5
    fieldwork.start(state, content, state.player, p, list(party))
    p.progress_true[state.player_character_id] = p.difficulty * 0.999
    return state, p


def _term(state, content):
    """The research phase of a term for the player alone, then the term in the field."""
    state._work_begun = True
    R.run_research(state, content, {state.player_character_id: 3.0})
    fieldwork.term_update(state, content)
    state._work_begun = False
    state.date = state.date.next()


def _pending(state, kind):
    return next((d for d in state.pending_decisions if d.kind == kind), None)


def _answer(state, content, d, option):
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id=option))


def _audit(monkeypatch, finds):
    monkeypatch.setattr(R, "_self_audit", lambda *a: finds)


# --- coming home ------------------------------------------------------------------------------------------------

def test_finished_work_brings_the_player_home_at_once_and_free(content, monkeypatch):
    _audit(monkeypatch, False)
    state, p = _away(content)
    money = state.player.money
    _term(state, content)
    assert state.player.fieldwork_until is None and not p.closed  # home, with the result still in hand
    assert state.player.money == money  # no further term paid for
    assert _pending(state, R.PUBLISH_OR_HOLD) is not None
    assert any("comes home" in e.text and "the work is done" in e.text for e in state.log)


def test_rushing_into_print_from_the_field_brings_the_player_home(content):
    state, p = _away(content)
    apply_command(state, content, RushPublication())
    assert state.player.fieldwork_until is None


def test_nothing_happens_on_the_way_to_someone_who_is_home(content, monkeypatch):
    _audit(monkeypatch, False)
    kinds = {k: v.model_copy(update={"event_chance": 1.0}) for k, v in content.fieldwork.kinds.items()}
    sure = content.model_copy(update={"fieldwork": content.fieldwork.model_copy(update={"kinds": kinds})})
    state, p = _away(sure)
    state.event_hooks.clear()
    _term(state, sure)
    assert not [h for h in state.event_hooks if h.kind == "fieldwork"]  # done, and home
    state, p = _away(sure)
    p.difficulty = 1e6
    state.event_hooks.clear()
    _term(state, sure)
    assert [h for h in state.event_hooks if h.kind == "fieldwork"]  # still out there
    # Home by the time the events come round (a war, a choice): it is dropped.
    data = {"kind": "dig", "place": "olympia", "place_name": "Olympia", "problem": "X"}
    state.event_hooks = [EventHook(kind="fieldwork", roles={"traveller": state.player_character_id}, data=data)]
    fieldwork.end(state, sure, state.player)
    fired = []
    monkeypatch.setattr(events, "try_fire", lambda st, ct, ev, roles=None, data=None, force=False: fired.append(ev.trigger.hook) or False)
    events.run_events(state, sure)
    assert "fieldwork" not in fired


def test_choices_from_the_field_are_answered_there_or_dropped(content):
    state, p = _away(content)
    ev = content.events["field_fever"]
    data = {"kind": "dig", "place": "olympia", "place_name": "Olympia", "problem": "X"}
    state.pending_decisions.clear()
    events.try_fire(state, content, ev, {"traveller": state.player_character_id}, data, force=True)
    assert len(state.pending_decisions) == 1
    with pytest.raises(CommandError):
        apply_command(state, content, ComeHome())  # not a way round the fever
    fieldwork.end(state, content, state.player, "the war")
    assert not state.pending_decisions


# --- the error in one's own work ----------------------------------------------------------------------------------

def test_the_error_is_found_before_credit_and_before_the_work_stops(content, monkeypatch):
    _audit(monkeypatch, True)
    state = _game(content)
    pl = state.player
    s = _npc(state)  # (nobody has students yet in the first term)
    s.position, s.advisor_ids, s.university_id = Position.STUDENT, [pl.id], pl.university_id
    p = next(q for q in problems.attemptable_by(state, pl.id))
    R.set_current_problem(state, pl, p.id)
    collaboration.join(state, s, pl)
    p.progress_true[pl.id] = p.difficulty * 0.999
    p.team_work[pl.id] = {pl.id: p.difficulty * 0.6, s.id: p.difficulty * 0.4}
    state.pending_decisions.clear()
    R.run_research(state, content, {pl.id: 3.0})
    assert [d.kind for d in state.pending_decisions] == [R.FOUND_ERROR]  # nothing yet about credit or publishing
    assert pl.current_problem_id == p.id and s.joined_id == pl.id
    f = state.findings[state.pending_decisions[0].payload["finding_id"]]
    for cmd in (PublishFinding(finding_id=f.id), RushPublication(), ChooseProblem(problem_id=None)):
        with pytest.raises(CommandError):
            apply_command(state, content, cmd)
    _answer(state, content, state.pending_decisions[0], "rework")
    assert f.withdrawn and not f.held and not state.pending_decisions
    assert pl.current_problem_id == p.id and s.joined_id == pl.id  # everyone goes on with it
    assert p.progress_true[pl.id] == pytest.approx(R.REWORK_KEEPS * p.difficulty)
    shares = collaboration.work_shares(p, pl.id)
    assert shares[s.id] == pytest.approx(0.4, abs=0.05)


def test_letting_the_error_stand_goes_on_to_credit_and_publication(content, monkeypatch):
    _audit(monkeypatch, True)
    state = _game(content)
    pl = state.player
    p = next(q for q in problems.attemptable_by(state, pl.id))
    R.set_current_problem(state, pl, p.id)
    p.progress_true[pl.id] = p.difficulty * 0.999
    state.pending_decisions.clear()
    R.run_research(state, content, {pl.id: 3.0})
    _answer(state, content, state.pending_decisions[0], "as_is")
    d = _pending(state, R.PUBLISH_OR_HOLD)
    assert d is not None and _pending(state, R.CHOOSE_PROBLEM) is not None and pl.current_problem_id is None
    _answer(state, content, d, "publish")
    assert any(e.source_event_id == "published_known_error" for e in state.ledger)


def test_an_old_save_can_still_go_back_to_work(content, monkeypatch):
    """Before the error had its own prompt, publish-or-hold offered it."""
    from doktorvater.engine.model import DecisionOption

    _audit(monkeypatch, False)
    state, p = _away(content)
    _term(state, content)
    d = _pending(state, R.PUBLISH_OR_HOLD)
    d.options.insert(0, DecisionOption(id="rework", label="Go back to work on it"))
    _answer(state, content, d, "rework")
    assert state.player.current_problem_id == p.id and p.progress_true[state.player_character_id] > 0
    assert state.findings[d.payload["finding_id"]].withdrawn


def test_reworking_keeps_the_player_in_the_field(content, monkeypatch):
    _audit(monkeypatch, True)
    state, p = _away(content)
    pl = state.player
    money = pl.money
    _term(state, content)
    assert fieldwork.in_field(pl, state.date.index) and pl.money == money  # waiting for the answer
    _answer(state, content, _pending(state, R.FOUND_ERROR), "rework")
    assert fieldwork.in_field(pl, state.date.index) and pl.current_problem_id == p.id
    assert pl.money == pytest.approx(money - fieldwork.term_cost(p))


def test_the_error_and_the_way_home(content, monkeypatch):
    _audit(monkeypatch, True)
    state, p = _away(content)
    _term(state, content)
    _answer(state, content, _pending(state, R.FOUND_ERROR), "as_is")
    assert state.player.fieldwork_until is None and _pending(state, R.PUBLISH_OR_HOLD) is not None
    state, p = _away(content)  # no money for another term: home, with what was kept
    _term(state, content)
    state.player.money = 0.0
    d = _pending(state, R.FOUND_ERROR)
    _answer(state, content, d, "rework")
    assert state.player.fieldwork_until is None and state.player.current_problem_id == p.id
    assert p.progress_true[state.player_character_id] == pytest.approx(R.REWORK_KEEPS * p.difficulty)


def test_the_error_in_a_whole_term(content, monkeypatch):
    """Through the real turn: no "needs a problem" prompt while the question is open."""
    _audit(monkeypatch, True)
    state = _game(content)
    pl = state.player
    p = state.problems[pl.current_problem_id]
    p.progress_true[pl.id] = p.difficulty * 0.999
    advance_term(state, content)
    if not pl.alive:
        pytest.skip("the founder died (rare)")
    kinds = [d.kind for d in state.pending_decisions]
    assert R.FOUND_ERROR in kinds and R.CHOOSE_PROBLEM not in kinds and R.PUBLISH_OR_HOLD not in kinds


# --- NPCs and the money --------------------------------------------------------------------------------------------

def _npc(state):
    return next(c for c in state.living_characters()
                if c.position == Position.ORDINARIUS and c.id != state.player_character_id)


def test_npcs_wait_until_they_have_saved_enough_to_finish(content):
    state = _game(content)
    npc = _npc(state)
    p = _field(state, who=npc)
    p.discipline_id = npc.discipline_id  # their own field, so they'd need a reasonable time
    terms, need = fieldwork.npc_plan(state, content, npc, p)
    assert terms >= 1 and need > terms * fieldwork.term_cost(p)
    p.fieldwork = {**p.fieldwork, "terms": 100, "cost": fieldwork.term_cost(p) * 100}  # never "too long"
    npc.money = need - 1
    assert "saving" in fieldwork.why_not(state, content, npc, p)
    npc.money = need
    assert fieldwork.why_not(state, content, npc, p) is None
    p.progress_true[npc.id] = 0.9 * p.difficulty  # nearly done: less to save for
    assert fieldwork.npc_plan(state, content, npc, p)[1] < need


def test_npcs_who_run_out_of_money_take_something_else_up_and_go_back(content):
    state = _game(content)
    npc = _npc(state)
    p = _field(state, who=npc)
    p.discipline_id = npc.discipline_id
    npc.current_problem_id = None
    npc.joined_id, npc.team_ids = None, []
    npc.money = fieldwork.term_cost(p) * 1.5
    fieldwork.start(state, content, npc, p)
    p.progress_true[npc.id] = 0.8 * p.difficulty
    state._work_begun = True
    fieldwork.term_update(state, content)
    state._work_begun = False
    assert npc.fieldwork_until is None and npc.current_problem_id is None  # not stuck on it at home
    assert npc.fieldwork_resume_id == p.id and p.progress_true[npc.id] > 0.7 * p.difficulty
    npc.money = 1e6
    fieldwork.npc_term_start(state, content, npc)
    assert npc.fieldwork_until is None  # only just home
    for _ in range(content.fieldwork.npc_rest_terms):
        state.date = state.date.next()
    npc.money = 0.0
    fieldwork.npc_term_start(state, content, npc)
    assert npc.fieldwork_until is None and npc.fieldwork_resume_id == p.id  # still saving
    npc.money = 1e6
    fieldwork.npc_term_start(state, content, npc)
    assert fieldwork.in_field(npc, state.date.index) and npc.current_problem_id == p.id
    assert any("sets out again" in e.text for e in state.log)


def test_npcs_forget_unfinished_work_that_someone_else_has_done(content):
    state = _game(content)
    npc = _npc(state)
    p = _field(state, who=npc)
    npc.fieldwork_resume_id, npc.fieldwork_home_term = p.id, 0
    p.closed = True
    fieldwork.npc_term_start(state, content, npc)
    assert npc.fieldwork_resume_id is None


def test_nobody_sits_at_home_over_work_that_only_moves_in_the_field(content):
    from doktorvater.sim.runner import play_game

    state = play_game(content, 3, POLICIES["career_arc"](), max_terms=24)
    for c in state.living_characters():
        p = state.problems.get(c.current_problem_id or "")
        if c.id == state.player_character_id or c.position == Position.STUDENT or c.joined_id or p is None:
            continue
        assert p.fieldwork is None or c.fieldwork_until is not None, c.name
