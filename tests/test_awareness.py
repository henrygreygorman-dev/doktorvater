"""M6: who knows which problems (04 "Finding problems"), and how close the disciplines are."""

import pytest

from doktorvater.engine import AssignStudentProblem, CommandError, apply_command, new_game, player_view
from doktorvater.engine.characters import generate_character
from doktorvater.engine.model import Position
from doktorvater.engine.systems import awareness as AW
from doktorvater.engine.systems import problems as PR
from doktorvater.engine.systems import research, succession


def _hand_authored_open(state, discipline=None):
    return [p for p in PR.open_problems(state, discipline) if not p.minor]


def _student(state, content, advisor):
    s = generate_character(state, content, university=content.universities[advisor.university_id],
                           discipline_id=advisor.discipline_id, position=Position.STUDENT,
                           birth_year=state.date.year - 20)
    s.advisor_ids = [advisor.id]
    state.characters[s.id] = s
    return s


def test_minor_problems_of_your_own_field_are_always_known(content):
    state = new_game(content, 1)
    p = state.player
    for pr in PR.open_problems(state):
        if pr.minor:
            assert AW.knows(p, pr) == (pr.discipline_id == p.discipline_id)


def test_unknown_problems_cannot_be_attempted_or_seen(content):
    state = new_game(content, 1)
    p = state.player
    unknown = next(pr for pr in _hand_authored_open(state) if not AW.knows(p, pr))
    assert unknown.id not in {x.id for x in PR.attemptable_by(state, p.id)}
    assert unknown.id not in player_view(state, content).problems
    with pytest.raises(ValueError):
        research.set_current_problem(state, p, unknown.id)
    AW.learn(state, p, unknown)
    assert unknown.id in {x.id for x in PR.attemptable_by(state, p.id)}
    assert unknown.id in player_view(state, content).problems


def test_reading_finds_your_own_field_far_more_than_a_distant_one(content):
    state = new_game(content, 2)
    p = state.player
    p.known_problem_ids = []
    own = _hand_authored_open(state, p.discipline_id)
    far = _hand_authored_open(state, "philology")
    assert own and far
    found_own = found_far = 0
    for _ in range(40):
        p.known_problem_ids = []
        AW.read(state, content, p, 2.0, own + far)
        found_own += sum(1 for x in own if AW.knows(p, x))
        found_far += sum(1 for x in far if AW.knows(p, x))
    assert found_own / len(own) > 5 * found_far / len(far)


def test_insight_finds_important_problems_sooner(content):
    from doktorvater.engine.model import Problem

    state = new_game(content, 2)
    p = state.player
    big = Problem(id="x1", program_id="higher_arithmetic", discipline_id=p.discipline_id, name="big", difficulty=1,
                  importance_true=9, importance_estimate=9)
    small = big.model_copy(update={"id": "x2", "importance_true": 1, "importance_estimate": 1})
    assert AW.discovery_chance(content, p, big, 1.0, set(), 1810) > AW.discovery_chance(content, p, small, 1.0, set(), 1810)


def test_advisors_teach_their_best_questions_first(content):
    state = new_game(content, 3)
    p = state.player
    s = _student(state, content, p)
    mine = sorted((x for x in _hand_authored_open(state, p.discipline_id)), key=lambda x: -x.importance_estimate)
    for x in mine:
        AW.learn(state, p, x)
    s.known_problem_ids = []
    AW.teach(state, content, p, s, 2.0)  # teach_per_month 0.5 -> one question
    assert s.known_problem_ids == [mine[0].id]


def test_publishing_opens_the_next_questions_to_the_authors(content):
    state = new_game(content, 3)
    p = state.player
    base = state.problems["em_needle_deflection"]
    nxt = sorted(q.id for q in state.problems.values() if "em_needle_deflection" in q.requires)
    assert nxt
    p.known_problem_ids = []
    AW.on_publish(state, content, base.id, [p.id])
    assert all(q in p.known_problem_ids for q in nxt)


def test_assigning_a_problem_teaches_it(content):
    state = new_game(content, 3)
    p = state.player
    s = _student(state, content, p)
    s.known_problem_ids = []
    target = next(x for x in _hand_authored_open(state) if not AW.knows(p, x))
    with pytest.raises(CommandError):
        apply_command(state, content, AssignStudentProblem(student_id=s.id, problem_id=target.id))
    AW.learn(state, p, target)
    apply_command(state, content, AssignStudentProblem(student_id=s.id, problem_id=target.id))
    assert s.current_problem_id == target.id and AW.knows(s, target)


def test_an_heir_takes_over_the_agenda(content):
    state = new_game(content, 3)
    p = state.player
    heir = _student(state, content, p)
    heir.known_problem_ids = []
    for x in _hand_authored_open(state):
        AW.learn(state, p, x)
    state.pending_decisions = []
    succession.hand_over(state, content, heir, retiring=True)
    assert set(p.known_problem_ids) <= set(heir.known_problem_ids)


def test_discoveries_reach_the_player_as_one_notice_a_term(content):
    state = new_game(content, 3)
    state.pending_decisions = []
    p = state.player
    unknown = [x for x in _hand_authored_open(state) if not AW.knows(p, x)][:2]
    for x in unknown:
        AW.learn(state, p, x, "Reading widely, you notice a question")
    AW.flush_notice(state, content)
    notices = [d for d in state.pending_decisions if d.kind == research.NOTICE]
    assert len(notices) == 1 and all(x.name in notices[0].prompt for x in unknown)
    assert not state.question_news


def test_npcs_only_choose_problems_they_know(content):
    from .helpers import play

    state = play(new_game(content, 5), content, 12)
    for c in state.living_characters():
        pr = state.problems.get(c.current_problem_id or "")
        if pr is not None and c.id != state.player_character_id:
            assert AW.knows(c, pr), (c.name, pr.name)


def test_adjacency_interpolates_and_is_symmetric(content):
    assert content.adjacency("mathematics", "mathematics", 1850) == 1.0
    assert content.adjacency("mathematics", "physics", 1810) == pytest.approx(0.8)
    assert content.adjacency("physics", "mathematics", 1840) == pytest.approx(0.7)
    assert content.adjacency("mathematics", "physics", 1950) == pytest.approx(0.4)
    assert content.adjacency("philology", "chemistry", 1850) == content.DEFAULT_ADJACENCY
