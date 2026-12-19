"""M8: offices — journals, the editor's desk, academies, prize questions, the Nobel (03, 08 M8)."""

import json

import pytest

from doktorvater.engine import (
    CommandError, ResignEditorship, ResolveDecision, apply_command, new_game, player_view,
)
from doktorvater.engine.characters import generate_character
from doktorvater.engine.model import Position
from doktorvater.engine.systems import offices as O
from doktorvater.engine.systems import research
from doktorvater.engine.systems.budget import compute_budget

from .helpers import clear_npc_traits


def _game(content, seed=1, year=1850):
    state = new_game(content, seed)
    state.pending_decisions.clear()
    state.date = state.date.model_copy(update={"year": year})
    O.seed(state, content)
    return state


def _person(state, content, discipline="physics", uni="berlin", position=Position.ORDINARIUS, age=45, prestige=10.0,
            advisor=None, sex=None):
    c = generate_character(state, content, university=content.universities[uni], discipline_id=discipline,
                           position=position, birth_year=state.date.year - age)
    clear_npc_traits(c)
    c.prestige = prestige
    if sex is not None:
        c.sex = sex
    if advisor is not None:
        c.advisor_ids = [advisor.id]
    state.characters[c.id] = c
    return c


def _minor(state, content, discipline="physics"):
    from doktorvater.engine.systems.problems import generate_minor_problem

    prog = next(p for p in content.programs.values() if discipline in p.discipline_ids)
    return generate_minor_problem(state, content, prog, discipline)


def _always(state, value=True):
    state.rng.bernoulli = lambda p: value  # type: ignore[method-assign]


def _make_player_editor(state, content, jid="annalen_physik"):
    jd, js = content.journals[jid], state.journals[jid]
    O._install(state, jd, js, state.player, quiet=True)
    return js


# --- content and setup ------------------------------------------------------------------------------


def test_content_has_journals_academies_and_the_nobel(content):
    assert {"crelle", "annalen_physik", "hermes"} <= set(content.journals)
    assert all(j.disciplines for j in content.journals.values())
    assert {"berlin_academy", "goettingen_society"} <= set(content.academies)
    assert content.balance.offices.nobel_disciplines == ["physics", "chemistry", "physiology"]


def test_a_new_game_has_editors_and_half_full_academies(content):
    state = new_game(content, 2)
    assert set(state.journals) == {j for j, d in content.journals.items() if d.founded <= 1810}
    for jid, js in state.journals.items():
        ed = state.characters[js.editor_id]
        assert ed.discipline_id in content.journals[jid].disciplines and ed.id != state.player_character_id
    for aid, a in state.academies.items():
        assert len(a.member_ids) == content.academies[aid].seats // 2
    members = [m for a in state.academies.values() for m in a.member_ids]
    assert len(members) == len(set(members))  # one academy each
    assert not any(d.kind == O.EDITOR_OFFER for d in state.pending_decisions)


def test_journals_are_founded_in_their_year(content):
    state = _game(content, year=1826)
    assert "crelle" in state.journals and "hermes" not in state.journals


# --- submission and venue -------------------------------------------------------------------------------


def test_a_field_without_a_journal_prints_in_proceedings(content):
    state = _game(content, year=1815)
    state.journals = {k: v for k, v in state.journals.items() if "mathematics" not in content.journals[k].disciplines}
    c = _person(state, content, discipline="mathematics")
    f = research.create_finding(state, content, c, _minor(state, content, "mathematics"))
    research.publish(state, content, f)
    assert f.published and f.venue_kind == "proceedings"


def test_acceptance_favors_important_work_and_is_choosier_at_good_journals(content):
    state = _game(content)
    c = _person(state, content)
    f = research.create_finding(state, content, c, _minor(state, content))
    js = state.journals["annalen_physik"]
    f.importance_estimate = 1.0
    base = O.acceptance(state, content, f, js, None)
    f.importance_estimate = 4.0
    assert O.acceptance(state, content, f, js, None) > base
    f.importance_estimate = 1.0
    js.reputation = 90
    assert O.acceptance(state, content, f, js, None) < base


def test_an_editor_who_resists_a_challenger_is_cold_to_its_work(content):
    state = _game(content, year=1880)
    ps = state.paradigms["field_theory"]
    ps.status = "challenging"
    ed = _person(state, content)
    author = _person(state, content)
    p = state.problems["em_waves"]
    f = research.create_finding(state, content, author, p)
    js = state.journals["annalen_physik"]
    ps.stances[ed.id] = "converts"
    warm = O.acceptance(state, content, f, js, ed)
    ps.stances[ed.id] = "resists"
    assert O.acceptance(state, content, f, js, ed) < warm


def test_a_good_venue_adds_prestige_and_belief(content):
    state = _game(content)
    b = content.balance.offices
    a1, a2 = _person(state, content, prestige=0.0), _person(state, content, prestige=0.0)
    f1 = research.create_finding(state, content, a1, _minor(state, content))
    f2 = research.create_finding(state, content, a2, _minor(state, content))
    f1.importance_estimate = f2.importance_estimate = 1.0
    js = state.journals["annalen_physik"]
    js.reputation = 90
    c1 = f1.confidence_logodds
    O._set_venue(f1, "annalen_physik", "journal")
    O._set_venue(f2, None, "private")
    research.print_finding(state, content, f1)
    research.print_finding(state, content, f2)
    assert a1.prestige > a2.prestige
    assert f1.confidence_logodds == pytest.approx(c1 + b.venue_confidence * 40 / 50, abs=1e-3)
    assert f1.venue_reputation == 90 and js.printed == 1 and js.reputation > 90


def test_a_rejected_paper_goes_to_the_next_journal(content):
    state = _game(content, year=1890)
    c = _person(state, content, discipline="chemistry")
    f = research.create_finding(state, content, c, _minor(state, content, "chemistry"))
    seq = iter([False, True, False])  # the best journal says no, the next yes, and no delay
    state.rng.bernoulli = lambda p: next(seq)  # type: ignore[method-assign]
    best = O.journals_for(state, content, "chemistry")[0][0].id
    research.publish(state, content, f)
    assert f.published and f.venue_kind == "journal" and f.venue_id != best
    assert f.tried_journal_ids == [best] and f.id in state.journals[best].rejected


def test_turned_down_everywhere_is_printed_privately(content):
    state = _game(content)
    c = _person(state, content)
    f = research.create_finding(state, content, c, _minor(state, content))
    _always(state, False)
    research.publish(state, content, f)
    assert f.published and f.venue_kind == "private"


def test_a_refutation_costs_the_journal(content):
    from doktorvater.engine.systems import testing

    state = _game(content)
    c = _person(state, content)
    f = research.create_finding(state, content, c, _minor(state, content))
    O._set_venue(f, "annalen_physik", "journal")
    research.print_finding(state, content, f)
    rep = state.journals["annalen_physik"].reputation
    testing.refute(state, content, f)
    assert state.journals["annalen_physik"].reputation == pytest.approx(rep - content.balance.offices.reputation_refuted)


# --- the editor's desk ---------------------------------------------------------------------------


def _desk_case(content, option, sound=True):
    state = _game(content)
    _make_player_editor(state, content)
    student = _person(state, content, position=Position.PRIVATDOZENT, advisor=state.player, age=30)
    f = research.create_finding(state, content, student, _minor(state, content))
    f.sound_true = sound
    research.publish(state, content, f)
    d = next(d for d in state.pending_decisions if d.kind == O.EDITOR_DESK)
    assert f.in_press and not f.published and "your student" in d.prompt
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id=option))
    return state, student, f


def test_the_desk_shows_your_students_papers_and_accepting_prints_them(content):
    state, _, f = _desk_case(content, "accept")
    assert f.published and not f.in_press and f.venue_id == "annalen_physik"


def test_routine_papers_and_your_own_skip_the_desk(content):
    state = _game(content)
    _make_player_editor(state, content)
    stranger = _person(state, content)
    f = research.create_finding(state, content, stranger, _minor(state, content))
    research.publish(state, content, f)
    g = research.create_finding(state, content, state.player, _minor(state, content, state.player.discipline_id))
    if state.player.discipline_id in content.journals["annalen_physik"].disciplines:
        research.publish(state, content, g)
        assert g.published
    assert f.published and not any(d.kind == O.EDITOR_DESK for d in state.pending_decisions)


def test_turning_a_paper_down_sends_it_elsewhere_and_costs_friendship(content):
    state, student, f = _desk_case(content, "reject")
    assert f.published and f.venue_id != "annalen_physik"
    assert state.relationship(state.player_character_id, student.id).friendship < 0


def test_a_referee_can_catch_an_unsound_result(content):
    state = _game(content)
    _make_player_editor(state, content)
    state.player.stats_true.rigor = 20
    student = _person(state, content, position=Position.PRIVATDOZENT, advisor=state.player, age=30)
    p = _minor(state, content)
    f = research.create_finding(state, content, student, p)
    f.sound_true = False
    research.publish(state, content, f)
    d = next(d for d in state.pending_decisions if d.kind == O.EDITOR_DESK)
    _always(state, True)
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id="revise"))
    assert f.withdrawn and not f.published and not p.closed
    assert p.progress_true[student.id] == pytest.approx(content.balance.offices.revise_progress * p.difficulty)


def test_a_sound_paper_sent_to_a_referee_is_printed_next_term(content):
    state, _, f = _desk_case(content, "revise", sound=True)
    assert f.in_press and not f.published
    state.date = state.date.next()
    O.tick_press(state, content)
    assert f.published


def test_sitting_on_a_paper_that_is_then_scooped_goes_on_the_ledger(content):
    state, student, f = _desk_case(content, "sit")
    assert f.in_press
    rival = _person(state, content)
    g = research.create_finding(state, content, rival, state.problems[f.problem_id])
    O._set_venue(g, None, "proceedings")
    research.print_finding(state, content, g)
    assert f.scooped and not f.in_press
    assert any(e.kind == "act" and "Sat on" in e.text for e in state.ledger)


def test_resigning_hands_the_journal_on(content):
    state = _game(content)
    _make_player_editor(state, content)
    apply_command(state, content, ResignEditorship(journal_id="annalen_physik"))
    assert state.journals["annalen_physik"].editor_id != state.player_character_id
    with pytest.raises(CommandError):
        apply_command(state, content, ResignEditorship(journal_id="annalen_physik"))


# --- editorships -----------------------------------------------------------------------------------------


def _vacant_annalen(content):
    state = _game(content)
    pl = state.player
    pl.discipline_id, pl.position, pl.prestige = "physics", Position.ORDINARIUS, 10_000.0
    pl.birth_year = state.date.year - 50
    other = _person(state, content, prestige=500.0)
    js = state.journals["annalen_physik"]
    state.characters[js.editor_id].death_year = state.date.year
    O._journals_year_end(state, content)
    return state, other


def test_the_player_is_offered_a_vacant_editorship_and_told_who_else_would_get_it(content):
    state, other = _vacant_annalen(content)
    d = next(d for d in state.pending_decisions if d.kind == O.EDITOR_OFFER)
    assert other.name in d.prompt and state.journals["annalen_physik"].offer_pending
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id="accept"))
    assert state.journals["annalen_physik"].editor_id == state.player_character_id


def test_declining_hands_it_to_the_next_in_line(content):
    state, other = _vacant_annalen(content)
    d = next(d for d in state.pending_decisions if d.kind == O.EDITOR_OFFER)
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id="decline"))
    assert state.journals["annalen_physik"].editor_id == other.id


def test_an_editorship_costs_months(content):
    state = _game(content)
    pl = state.player
    before = compute_budget(pl, content, state.date, has_students=False,
                            office_months=O.office_months(state, content, pl))
    _make_player_editor(state, content)
    after = compute_budget(pl, content, state.date, has_students=False,
                           office_months=O.office_months(state, content, pl))
    assert after.months[next(iter(after.months))] <= before.months[next(iter(before.months))]
    assert sum(after.months.values()) < sum(before.months.values())


def test_a_vindicated_rejection_costs_the_journal(content):
    state = _game(content)
    c = _person(state, content)
    f = research.create_finding(state, content, c, _minor(state, content))
    js = state.journals["annalen_physik"]
    js.rejected[f.id] = js.editor_id
    O._set_venue(f, None, "private")
    research.print_finding(state, content, f)
    f.built_on = content.balance.offices.vindicated_built_on
    f.importance_estimate = content.balance.offices.vindicated_importance
    rep = js.reputation
    O._check_vindicated(state, content, content.journals["annalen_physik"], js)
    assert f.id in js.vindicated and js.reputation < rep


# --- academies -----------------------------------------------------------------------------------------


def test_elections_fill_seats_and_exclude_women(content):
    state = _game(content)
    ad, ast = content.academies["berlin_academy"], state.academies["berlin_academy"]
    ast.member_ids = ast.member_ids[:1]
    woman = _person(state, content, prestige=10_000.0, sex="female")
    O._election(state, content, ad, ast)
    assert len(ast.member_ids) == 2 and woman.id not in ast.member_ids


def test_a_member_votes_when_their_school_is_on_the_slate_and_favoritism_is_recorded(content):
    state = _game(content)
    pl = state.player
    ad, ast = content.academies["berlin_academy"], state.academies["berlin_academy"]
    for a in state.academies.values():
        a.member_ids = [m for m in a.member_ids if m != pl.id]
    ast.member_ids = [pl.id]
    student = _person(state, content, prestige=2000.0, advisor=pl)
    star = _person(state, content, prestige=2010.0)
    star.stats_true.respectability = student.stats_true.respectability
    state.rng.lognormal_noise = lambda sd: 1.0  # type: ignore[method-assign]
    f = research.create_finding(state, content, star, _minor(state, content))
    f.sound_true, f.importance_true = True, 50.0
    O._set_venue(f, None, "proceedings")
    research.print_finding(state, content, f)
    O._election(state, content, ad, ast)
    d = next(d for d in state.pending_decisions if d.kind == O.ACADEMY_VOTE)
    assert {student.id, star.id} <= {o.id for o in d.options}
    assert "__true" not in json.dumps(d.model_dump())
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id=student.id))
    assert student.id in ast.member_ids
    assert state.favors and star.name in state.favors[-1]


# --- prize questions ------------------------------------------------------------------------------------


def test_a_prize_question_is_heard_of_and_a_solution_wins_it(content):
    state = _game(content, year=1830)
    ad, ast = content.academies["berlin_academy"], state.academies["berlin_academy"]
    O._pose(state, content, ad, ast)
    q = state.prize_questions[-1]
    p = state.problems[q.problem_id]
    solver = _person(state, content, discipline=p.discipline_id, prestige=0.0)
    assert q.problem_id in solver.known_problem_ids or p.minor is False
    money = solver.money
    f = research.create_finding(state, content, solver, p)
    O._set_venue(f, None, "proceedings")
    research.print_finding(state, content, f)
    assert q.status == "awarded" and q.winner_ids == [solver.id] and solver.money == pytest.approx(money + ad.prize_money)


def test_at_the_deadline_the_best_essay_may_win_or_the_prize_lapses(content):
    state = _game(content, year=1830)
    ad, ast = content.academies["berlin_academy"], state.academies["berlin_academy"]
    O._pose(state, content, ad, ast)
    q = state.prize_questions[-1]
    p = state.problems[q.problem_id]
    state.date = state.date.model_copy(update={"year": q.deadline_year})
    O._deadline(state, content, q)
    assert q.status == "lapsed"
    O._pose(state, content, ad, ast)
    q2 = state.prize_questions[-1]
    p2 = state.problems[q2.problem_id]
    entrant = _person(state, content, discipline=p2.discipline_id)
    p2.progress_true[entrant.id] = 0.6 * p2.difficulty
    if state.player.id in ast.member_ids:
        ast.member_ids.remove(state.player.id)  # a member would be asked to judge
    O._deadline(state, content, q2)
    assert q2.status == "accessit" and q2.winner_ids == [entrant.id]
    assert p.closed is False


# --- the Nobel -------------------------------------------------------------------------------------------


def test_the_nobel_goes_to_visible_work_and_never_twice(content):
    state = _game(content, year=1901)
    a = _person(state, content)
    f = research.create_finding(state, content, a, _minor(state, content))
    f.importance_estimate = 100.0
    O._set_venue(f, None, "proceedings")
    research.print_finding(state, content, f)
    O._award_nobel(state, content, "physics")
    assert state.nobels[-1].laureate_id == a.id and a.prestige >= content.balance.offices.nobel_prestige
    state.date = state.date.model_copy(update={"year": 1902})
    O._award_nobel(state, content, "physics")
    assert len(state.nobels) == 1 or state.nobels[-1].laureate_id != a.id


def test_the_player_nominates_and_passed_over_stays_hidden_until_the_end(content):
    state = _game(content, year=1900)
    pl = state.player
    pl.discipline_id, pl.position = "physics", Position.ORDINARIUS
    a = _person(state, content)
    f = research.create_finding(state, content, a, _minor(state, content))
    O._set_venue(f, None, "proceedings")
    research.print_finding(state, content, f)
    O._open_nomination(state, content)
    d = next(d for d in state.pending_decisions if d.kind == O.NOBEL_NOMINATE)
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id=a.id))
    assert state.nobel_nominations["physics"] == a.id
    from doktorvater.engine.model import NobelPrize

    state.nobels.append(NobelPrize(year=1901, discipline_id="physics", laureate_id=a.id, passed_over_true=pl.id))
    v = player_view(state, content)
    assert all(n.passed_over is None for n in v.offices.nobels)
    assert "_true" not in json.dumps(v.offices.model_dump())


def test_offices_survive_a_save_round_trip(content):
    from doktorvater.engine import to_json
    from doktorvater.engine.model import GameState

    state = _game(content)
    _make_player_editor(state, content)
    again = GameState.model_validate_json(to_json(state))
    assert again.journals == state.journals and again.academies == state.academies
