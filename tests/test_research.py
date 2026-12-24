"""M1 research: progress, findings, publish/hold/rush, shared problems and scooping."""

import pytest

from doktorvater.engine import (
    ChooseProblem,
    CommandError,
    PublishFinding,
    ResolveDecision,
    RushPublication,
    advance_term,
    apply_command,
    new_game,
    player_view,
)
from doktorvater.engine.model import Position
from doktorvater.engine.systems import problems as P
from doktorvater.engine.systems import research as R

from .helpers import clear_npc_traits, play, resolve_all


def _game(content, seed=1):
    state = new_game(content, seed)
    resolve_all(state, content)
    return state


def _npc_in(state, discipline):
    return next(
        c for c in state.living_characters()
        if c.id != state.player_character_id and c.discipline_id == discipline and c.position == Position.ORDINARIUS
    )


def _drive_to_finding(state, content, max_terms=60):
    """Advance until the player has a publish-or-hold decision."""
    for _ in range(max_terms):
        d = next((d for d in state.pending_decisions if d.kind == R.PUBLISH_OR_HOLD
                  and state.findings[d.payload["finding_id"]].authors[0].character_id == state.player_character_id), None)
        if d:
            return d
        resolve_all(state, content)
        advance_term(state, content)
    raise AssertionError("no finding produced")


def test_new_game_opens_with_a_problem_choice(content):
    state = new_game(content, 1)
    kinds = [d.kind for d in state.pending_decisions]
    assert kinds == [R.CHOOSE_PROBLEM]
    # Own-discipline problems come first.
    first = state.problems[state.pending_decisions[0].options[0].id]
    assert first.discipline_id == state.player.discipline_id


def test_problem_pool_is_topped_up(content):
    from doktorvater.engine.systems.disciplines import active
    state = new_game(content, 1)
    for d in active(state, content):  # (fields that haven't emerged have no open problems yet)
        assert len(P.open_problems(state, d)) >= content.balance.problems.open_min_per_discipline


def test_requirements_and_dates_gate_problems(content):
    state = new_game(content, 1)
    needle, force = state.problems["em_needle_deflection"], state.problems["em_force_law"]
    assert not P.is_open(state, needle)  # earliest_year 1818
    assert not P.is_open(state, force)  # requires the needle result
    state.date = state.date.model_copy(update={"year": 1818})
    assert P.is_open(state, needle)
    assert not P.is_open(state, force)


def test_research_produces_a_finding_and_publishing_pays(content):
    for seed in range(1, 10):  # a seed where the founder lives to see the finding
        state = _game(content, seed)
        founder = state.player_character_id
        d = _drive_to_finding(state, content)
        if state.player_character_id == founder:
            break
    player = state.player
    f = state.findings[d.payload["finding_id"]]
    assert f.held and f.authors[0].character_id == player.id
    p = state.problems[f.problem_id]
    assert not p.closed
    before = player.prestige
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id="publish"))
    assert p.closed and p.finding_id == f.id and f.published
    assert player.prestige == pytest.approx(before + f.importance_estimate * 10)
    assert f.depends_on == [state.problems[r].finding_id for r in p.requires]


def test_holding_grows_value(content):
    state = _game(content)
    d = _drive_to_finding(state, content)
    f = state.findings[d.payload["finding_id"]]
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id="hold"))
    true0, est0 = f.importance_true, f.importance_estimate
    resolve_all(state, content)
    advance_term(state, content)
    if f.held:  # nobody scooped it this term
        assert f.importance_true == pytest.approx(true0 * 1.03)
        assert f.importance_estimate == pytest.approx(est0 * 1.03)
        apply_command(state, content, PublishFinding(finding_id=f.id))
        assert f.published


def test_a_rival_publishing_scoops_a_held_result(content):
    state = _game(content)
    d = _drive_to_finding(state, content)
    f = state.findings[d.payload["finding_id"]]
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id="hold"))
    p = state.problems[f.problem_id]

    rival = _npc_in(state, p.discipline_id)
    clear_npc_traits(rival)
    state.background, state.background_year = [], state.date.year  # (they work this term, whatever their university)
    rival.current_problem_id = p.id
    p.progress_true[rival.id] = p.difficulty * 0.999
    resolve_all(state, content, publish=False)
    advance_term(state, content)

    assert f.scooped and not f.held and not f.published
    # The rival (or someone else who got there the same term) published first.
    assert p.closed and state.findings[p.finding_id].authors[0].character_id != state.player_character_id
    assert any(d.kind == R.NOTICE and "scooped" in d.prompt for d in state.pending_decisions)
    winner = state.findings[p.finding_id].authors[0].character_id
    assert state.relationship(winner, state.player_character_id).friendship < 0


def test_only_one_completion_per_problem_per_term(content):
    state = _game(content)
    problem = next(p for p in P.open_problems(state, "philology"))
    racers = [c for c in state.living_characters() if c.discipline_id == "philology"][:2]
    for c in racers:
        clear_npc_traits(c)
        c.current_problem_id = problem.id
        problem.progress_true[c.id] = problem.difficulty * 0.999
    resolve_all(state, content)
    advance_term(state, content)
    on_problem = [f for f in state.findings.values() if f.problem_id == problem.id]
    assert len(on_problem) == 1
    assert problem.closed


def test_rush_needs_enough_progress(content):
    state = _game(content)
    player = state.player
    p = state.problems[player.current_problem_id]
    p.progress_true[player.id] = p.difficulty * 0.5
    with pytest.raises(CommandError, match="80%"):
        apply_command(state, content, RushPublication())
    p.progress_true[player.id] = p.difficulty * 0.85
    apply_command(state, content, RushPublication())
    f = state.findings[p.finding_id]
    assert f.rushed and f.published and p.closed
    assert player.current_problem_id is None


def test_switching_problems_keeps_progress(content):
    state = _game(content)
    player = state.player
    first = player.current_problem_id
    state.problems[first].progress_true[player.id] = 42.0
    other = next(p.id for p in P.attemptable_by(state, player.id) if p.id != first)
    apply_command(state, content, ChooseProblem(problem_id=other))
    apply_command(state, content, ChooseProblem(problem_id=first))
    assert state.problems[first].progress_true[player.id] == 42.0


def test_choosing_to_read_stops_the_prompt(content):
    state = new_game(content, 1)
    d = state.pending_decisions[0]
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id=R.READ_OPTION))
    advance_term(state, content)
    assert not any(x.kind == R.CHOOSE_PROBLEM for x in state.pending_decisions)
    assert player_view(state, content).player.reading


def test_view_shows_rumors_not_true_progress(content):
    state = _game(content)
    player = state.player
    p = state.problems[player.current_problem_id]
    rival = _npc_in(state, p.discipline_id)
    rival.university_id = player.university_id  # colleagues down the hall are always known
    rival.current_problem_id = p.id
    p.progress_true[rival.id] = p.difficulty * 0.3
    play(state, content, 1)
    view = player_view(state, content)
    if p.id in view.problems and not p.closed:
        pv = view.problems[p.id]
        assert rival.id in pv.rumors
        assert player.id not in pv.rumors


def test_npc_held_findings_are_invisible(content):
    state = _game(content)
    play(state, content, 30)
    view = player_view(state, content)
    for f in state.findings.values():
        mine = any(a.character_id == state.player_character_id for a in f.authors)
        if f.held and not mine:
            assert f.id not in view.findings


def test_milestone_rewards_contributors(content):
    state = _game(content)
    play(state, content, 30)
    reached = sum(ps.milestones_reached for ps in state.programs.values())
    assert reached >= 1
    assert any(e.kind == "milestone" and "milestone" in e.text for e in state.log)


def test_a_problem_whose_foundation_is_refuted_is_set_aside(content):
    """A refuted prerequisite reopens; the player's problem resting on it is set aside with a notice, its progress
    kept, and the view never names a current problem it doesn't show (the web UI crashed on that)."""
    from doktorvater.engine.systems import testing
    from doktorvater.engine.turn import prepare_next_term
    from doktorvater.engine.view import player_view

    state = new_game(content, 1)
    resolve_all(state, content)
    pl = state.player
    dep = next(p for p in state.problems.values() if len(p.requires) == 1 and not p.minor
               and p.discipline_id == pl.discipline_id and p.earliest_year is None)
    req = state.problems[dep.requires[0]]
    other = next(x for x in state.living_characters() if x.id != pl.id and x.discipline_id == pl.discipline_id)
    req.progress_true[other.id] = req.difficulty
    f = R.create_finding(state, content, other, req)
    R.publish(state, content, f)
    assert P.is_open(state, dep)
    pl.current_problem_id = dep.id
    dep.progress_true[pl.id] = dep.difficulty * 0.5

    testing.refute(state, content, f)
    assert not P.is_open(state, dep)
    state.pending_decisions.clear()
    prepare_next_term(state, content)
    assert pl.current_problem_id is None
    assert dep.progress_true[pl.id] == dep.difficulty * 0.5  # kept
    kinds = [d.kind for d in state.pending_decisions]
    assert "notice" in kinds and R.CHOOSE_PROBLEM in kinds
    assert any("set aside" in d.prompt for d in state.pending_decisions)
    v = player_view(state, content)
    assert v.player.current_problem_id is None or v.player.current_problem_id in v.problems


def _race(content, shares, player_share=None):
    """The player (or, if player_share is given, someone else) prints first; the others stood at these shares."""
    state = new_game(content, 1)
    p = next(x for x in state.problems.values() if not x.closed)
    p.progress_true.clear()
    others = [c for c in state.living_characters() if c.id != state.player_character_id]
    winner = state.player if player_share is None else others.pop()
    # The lowest ids are the furthest behind, so picking by id instead of by progress would show.
    rivals = sorted(others, key=lambda c: c.id)[:len(shares)]
    for c, share in zip(rivals, sorted(shares)):
        p.progress_true[c.id] = share * p.difficulty
    if player_share is not None:
        p.progress_true[state.player_character_id] = player_share * p.difficulty
        state.player.current_problem_id = p.id
    f = R.create_finding(state, content, winner, p)
    before = {c.id: state.relationship(c.id, winner.id).friendship for c in rivals}
    state.event_hooks.clear()
    R.print_finding(state, content, f)
    hooks = {h.roles["loser"] for h in state.event_hooks if h.kind == "near_tie"}
    logged = {e.character_ids[0] for e in state.log if e.kind == "near_tie"}
    cooled = {c.id for c in rivals if state.relationship(c.id, winner.id).friendship < before[c.id]}
    return state, [c.id for c in rivals], hooks, logged, cooled


def test_only_the_two_closest_dispute_priority(content):
    _, rivals, hooks, logged, cooled = _race(content, [0.82, 0.85, 0.9, 0.95])
    assert hooks == logged == cooled == set(rivals[-2:])


def test_a_dispute_still_needs_a_near_tie(content):
    _, rivals, hooks, logged, cooled = _race(content, [0.3, 0.5, 0.9])
    assert hooks == logged == cooled == {rivals[-1]}


def test_the_player_third_in_line_has_no_claim_but_is_told(content):
    state, rivals, hooks, logged, _ = _race(content, [0.9, 0.95], player_share=0.85)
    assert not hooks and logged == set(rivals)
    assert any("% of the way there" in d.prompt for d in state.pending_decisions)
    state, rivals, hooks, logged, _ = _race(content, [0.82, 0.95], player_share=0.9)
    assert hooks == {state.player_character_id} and logged == {rivals[-1], state.player_character_id}
