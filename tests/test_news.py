"""News of new questions comes when they can be taken up, and travel opens questions beyond the one it was for
(playtest notes after the fieldwork fixes)."""

import pytest

from doktorvater.engine import ResolveDecision, apply_command, new_game
from doktorvater.engine.characters import generate_character
from doktorvater.engine.model import Position
from doktorvater.engine.systems import awareness as AW
from doktorvater.engine.systems import events, fieldwork, problems
from doktorvater.engine.systems import research as R
from doktorvater.engine.turn import prepare_next_term

from .helpers import resolve_all


def _game(content, seed=1):
    state = new_game(content, seed)
    resolve_all(state, content)
    return state


def _notices(state):
    return [d for d in state.pending_decisions if d.kind == R.NOTICE]


def _unknown(state, n=1):
    p = state.player
    return [x for x in problems.open_problems(state) if not x.minor and not AW.knows(p, x)
            and x.discipline_id != p.discipline_id][:n]


def _away(content, pid="hi_saxon_charters", seed=1):
    state = _game(content, seed)
    p = state.problems[pid]
    p.requires, p.earliest_year = [], None
    AW.learn(state, state.player, p)
    AW.flush_notice(state, content)
    state.pending_decisions = []
    state.player.money = 1e5
    fieldwork.start(state, content, state.player, p, [])
    return state, p


# --- when the news comes ----------------------------------------------------------------------------------------

def test_what_a_publication_opens_is_told_at_once_and_offered(content):
    state = _game(content, 3)
    pc = state.player
    base = state.problems["em_needle_deflection"]
    base.requires, base.earliest_year = [], None
    nxt = next(q for q in state.problems.values() if q.requires == [base.id])
    nxt.earliest_year = None
    nxt.min_equipment = {}
    pc.known_problem_ids = [base.id]
    pc.current_problem_id = None
    for jd in state.journals.values():
        jd.editor_id = None  # nobody to sit on the paper: it is printed now
    f = R.create_finding(state, content, pc, base)
    state.pending_decisions = []
    R.open_publish_or_hold(state, content, f)
    R.open_choose_problem(state, content)  # drawn up before the result is out
    assert nxt.id not in [o.id for o in state.pending_decisions[-1].options]
    apply_command(state, content, ResolveDecision(decision_id=state.pending_decisions[0].id, option_id="publish"))
    assert base.closed
    kinds = [d.kind for d in state.pending_decisions]
    assert kinds.index(R.NOTICE) < kinds.index(R.CHOOSE_PROBLEM)  # the news, then the choice
    assert any(nxt.name in d.prompt for d in _notices(state))
    assert nxt.id in [o.id for o in state.pending_decisions[-1].options]
    assert not state.question_news


def test_a_question_not_yet_possible_is_told_when_it_is(content):
    state = _game(content)
    q = _unknown(state)[0]
    q.earliest_year = state.date.year + 5
    AW.learn(state, state.player, q, "Your result opens a new question")
    AW.flush_notice(state, content)
    assert not _notices(state)
    state.date = state.date.model_copy(update={"year": state.date.year + 5})
    prepare_next_term(state, content)
    assert [d for d in _notices(state) if q.name in d.prompt]
    state.pending_decisions = []
    AW.flush_notice(state, content)
    assert not _notices(state)  # once


def test_a_question_answered_before_it_was_told_is_no_news(content):
    state = _game(content)
    q = _unknown(state)[0]
    AW.learn(state, state.player, q, "x")
    q.closed = True
    AW.flush_notice(state, content)
    assert not _notices(state) and not state.question_news


def test_an_old_save_with_news_waiting_still_tells_it(content):
    state = _game(content)
    state.new_discoveries = ["Reading widely: “X”"]
    AW.flush_notice(state, content)
    assert "“X”" in _notices(state)[0].prompt and not state.new_discoveries


# --- what travel opens ------------------------------------------------------------------------------------------

def test_travel_opens_real_questions_often_in_other_programs(content):
    state, p = _away(content)
    n = len(content.fieldwork.places["state_archives"].finds)
    found = [fieldwork.find(state, content, state.player) for _ in range(n + 4)]
    assert all(q is not None and not q.minor and problems.is_open(state, q) for q in found)
    assert len({q.name for q in found}) == len(found)  # each of the place's own turns up once, and no name twice
    assert any(q.program_id != p.program_id for q in found)
    assert all(AW.knows(state.player, q) for q in found)
    AW.flush_notice(state, content)
    assert all(q.name in _notices(state)[0].prompt for q in found)


def test_the_whole_party_learns_of_it(content):
    state, p = _away(content)
    s = generate_character(state, content, university=content.universities[state.player.university_id],
                           discipline_id="history", position=Position.STUDENT, birth_year=state.date.year - 22)
    state.characters[s.id] = s
    fieldwork._set_away(s, p.id, state.date.index, state.player_character_id)
    q = fieldwork.find(state, content, state.player)
    assert AW.knows(s, q)


def test_a_find_nobody_expected_is_an_anomaly(content):
    state, _ = _away(content)
    q = fieldwork.find(state, content, state.player, anomaly=True)
    assert q.is_anomaly and "don't explain" in state.question_news[q.id]


@pytest.mark.parametrize("event_id,option", [("field_manuscript", None), ("field_find", None), ("field_local_scholar", "learn")])
def test_lucky_events_name_the_question_the_same_term(content, event_id, option):
    pid = "po_relazioni"  # Venice: an archive with local scholars
    state, p = _away(content, pid)
    state.pending_decisions = []
    data = {"kind": "archive", "place": "venice", "place_name": "Venice", "problem": p.name}
    events.try_fire(state, content, content.events[event_id], {"traveller": state.player_character_id}, data, force=True)
    if option is not None:
        d = next(d for d in state.pending_decisions if d.kind == "event")
        apply_command(state, content, ResolveDecision(decision_id=d.id, option_id=option))
    else:
        AW.flush_notice(state, content)
    assert len(_notices(state)) == 1 and "In the Venetian state archives" in _notices(state)[0].prompt


def test_luck_with_the_work_nearly_done_opens_another_question(content):
    kinds = {k: v.model_copy(update={"windfall_chance": 5.0, "find_chance": 0.0, "risk": 0.0, "event_chance": 0.0})
             for k, v in content.fieldwork.kinds.items()}
    lucky = content.model_copy(update={"fieldwork": content.fieldwork.model_copy(update={"kinds": kinds})})
    for share, opens in ((0.0, False), (0.95, True)):
        for seed in range(1, 6):  # (the chance is capped at 0.9)
            state, p = _away(lucky, "ge_basalt", seed)
            p.progress_true[state.player_character_id] = share * p.difficulty
            fieldwork.term_update(state, lucky)
            if _notices(state):
                break
        assert bool(state.question_news) == opens


def test_a_students_trip_is_news_in_the_chronicle_not_a_notice(content):
    state, p = _away(content)
    s = generate_character(state, content, university=content.universities[state.player.university_id],
                           discipline_id="history", position=Position.PRIVATDOZENT, birth_year=state.date.year - 28)
    state.characters[s.id] = s
    state.pending_decisions = []
    fieldwork._set_away(s, p.id, state.date.index, s.id)
    data = {"kind": "archive", "place": "state_archives", "place_name": "the archives", "problem": p.name}
    assert events.try_fire(state, content, content.events["field_robbed"], {"traveller": s.id}, data, force=True)
    assert not _notices(state)
    assert any(s.name in e.text and "Robbed" in e.text for e in state.log[-3:])


def test_every_place_has_finds_near_the_work_done_there(content):
    for pl in content.fieldwork.places.values():
        assert len(pl.finds) >= 4, pl.id
        assert len({x.program for x in pl.finds}) >= 2, pl.id
    names = [x.name for pl in content.fieldwork.places.values() for x in pl.finds]
    assert len(names) == len(set(names))
