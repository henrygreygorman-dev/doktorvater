"""M7: paradigm shifts (04 "Paradigm shifts")."""

import pytest

from doktorvater.engine import CommandError, DeclareStance, ResolveDecision, apply_command, new_game, player_view
from doktorvater.engine.characters import generate_character
from doktorvater.engine.model import Position
from doktorvater.engine.systems import paradigms as PA
from doktorvater.engine.systems import problems, research, testing

from .helpers import clear_npc_traits

CHEM = "structure_theory"


def _game(content, seed=1, year=1855):
    state = new_game(content, seed)
    state.date = state.date.model_copy(update={"year": year})
    return state


def _person(state, content, position=Position.ORDINARIUS, discipline="chemistry", uni="berlin", age=40, advisor=None):
    c = generate_character(state, content, university=content.universities[uni], discipline_id=discipline,
                           position=position, birth_year=state.date.year - age)
    clear_npc_traits(c)
    c.traits = [t for t in c.traits if t not in ("courageous", "cautious")]
    c.hidden_traits = [t for t in c.hidden_traits if t not in ("courageous", "cautious")]
    if advisor is not None:
        c.advisor_ids = [advisor.id]
    state.characters[c.id] = c
    return c


def _solve(state, content, c, problem_id):
    """Publish a finding by c on a problem (requirements aside)."""
    p = state.problems[problem_id]
    f = research.create_finding(state, content, c, p)
    research.publish(state, content, f)
    return f


def _chairs(state, discipline="chemistry"):
    return [c for c in state.living_characters() if c.position == Position.ORDINARIUS and c.discipline_id == discipline]


# --- content --------------------------------------------------------------------------------


def test_content_names_three_challengers_with_their_hinges(content):
    hinges = content.challenger_by_hinge()
    assert {pd.id for pd in hinges.values()} == {"field_theory", "structure_theory", "neogrammarian",  # D6:
                                                 "descent_with_modification", "uniformitarianism", "neo_kantianism",
                                                 "marginalism"}
    assert hinges["ch_valence"].challenges == "dualism"
    for prog in content.programs.values():
        assert prog.paradigm_id in content.paradigms
    # a challenger's named problems all rest on its hinge, directly or not
    for pd in hinges.values():
        for k in PA.programs_of(content, pd.id):
            for p in content.programs[k].problems:
                seen, todo = set(), list(p.requires)
                while todo:
                    r = todo.pop()
                    seen.add(r)
                    todo += content.problem_def(r)[1].requires
                assert pd.hinge in seen, (pd.id, p.id)


def test_new_games_start_with_challengers_dormant(content):
    state = new_game(content, 1)
    assert state.paradigms["dualism"].status == "reigning"
    assert state.paradigms[CHEM].status == "dormant"


# --- strain ---------------------------------------------------------------------------------


def test_strain_grows_with_open_anomalies_and_the_wrong_kind_of_answer(content):
    state = _game(content)
    b = content.balance.paradigms
    pd = content.paradigms["dualism"]
    anomaly = state.problems["ch_substitution"]
    for r in anomaly.requires:  # make it open
        _solve(state, content, _person(state, content), r) if not state.problems[r].closed else None
    assert problems.is_open(state, anomaly)
    PA.update_strain(state, content)
    assert state.paradigms["dualism"].strain_true == pytest.approx(b.anomaly_open)
    state.date = state.date.model_copy(update={"year": state.date.year + 10})
    assert PA.compute_strain(state, content, pd) == pytest.approx(b.anomaly_open + 10 * b.anomaly_per_year)
    _solve(state, content, _person(state, content), anomaly.id)  # "deepens": the answer doesn't fit
    assert PA.compute_strain(state, content, pd) == pytest.approx(b.anomaly_deepened)


def test_an_anomaly_explained_inside_the_paradigm_relieves_it(content):
    state = _game(content, year=1850)
    pd = content.paradigms["newtonian_mechanics"]
    assert pd.anomalies["cm_uranus_anomaly"] == "relieves"
    _solve(state, content, _person(state, content, discipline="mathematics"), "cm_uranus_anomaly")
    assert PA.compute_strain(state, content, pd) == 0.0


def test_refutations_in_a_paradigms_programs_add_strain_up_to_a_cap(content):
    state = _game(content)
    b = content.balance.paradigms
    pd = content.paradigms["dualism"]
    c = _person(state, content)
    base = PA.compute_strain(state, content, pd)
    minors = [p for p in state.problems.values() if p.minor and p.program_id in PA.programs_of(content, "dualism") and not p.closed]
    for p in minors[:3]:
        testing.refute(state, content, _solve(state, content, c, p.id))
    assert PA.compute_strain(state, content, pd) == pytest.approx(base + 3 * b.refutation_weight)


def test_the_players_reading_of_strain_is_noisy_and_sharper_with_insight_and_rigor(content):
    state = _game(content)
    pl = state.player
    pl.stats_true.insight = pl.stats_true.rigor = 2.0
    dull = PA.reading_sd(content, pl)
    pl.stats_true.insight = pl.stats_true.rigor = 14.0
    assert PA.reading_sd(content, pl) < dull
    PA.update_strain(state, content)
    ps = state.paradigms["dualism"]
    assert ps.strain_estimate is not None
    v = player_view(state, content)
    pv = next(x for x in v.paradigms if x.id == "dualism")
    assert pv.strain_label in ("quiet", "murmurs", "strained", "in crisis")
    assert "strain_true" not in type(pv).model_fields  # hidden truth stays in the engine


# --- the new foundation ---------------------------------------------------------------------


def test_a_premature_foundation_is_a_cranks(content):
    state = _game(content)
    state.journals.clear()  # no venue effect on belief here
    b = content.balance.paradigms
    founder = _person(state, content)
    founder.stats_true.respectability = resp = 10.0
    assert PA.premature(state, content, "ch_valence")
    f = research.create_finding(state, content, founder, state.problems["ch_valence"])
    conf = f.confidence_logodds
    research.publish(state, content, f)
    ps = state.paradigms[CHEM]
    assert ps.status == "challenging" and ps.founder_id == founder.id and ps.crank
    assert f.confidence_logodds == pytest.approx(conf + b.crank_confidence)
    assert founder.stats_true.respectability == pytest.approx(resp - b.crank_respectability)
    assert ps.stances[founder.id] == "converts"


def test_a_timely_foundation_is_taken_seriously(content):
    state = _game(content)
    state.paradigms["dualism"].strain_true = 5.0
    founder = _person(state, content)
    _solve(state, content, founder, "ch_valence")
    assert not state.paradigms[CHEM].crank


def test_npcs_leave_a_premature_hinge_alone_unless_courageous(content):
    state = _game(content)
    hinge = state.problems["ch_valence"]
    c = _person(state, content)
    for _ in range(20):
        c.current_problem_id = None
        research.choose_problem_for_npc(state, content, c, 4.0, [hinge])
        assert c.current_problem_id is None
    c.traits.append("courageous")
    research.choose_problem_for_npc(state, content, c, 4.0, [hinge])
    assert c.current_problem_id == hinge.id
    state.paradigms["dualism"].strain_true = 5.0
    c.traits.remove("courageous")
    c.current_problem_id = None
    research.choose_problem_for_npc(state, content, c, 4.0, [hinge])
    assert c.current_problem_id == hinge.id


def test_new_minor_work_only_in_founded_and_living_paradigms(content):
    state = _game(content)
    assert not PA.program_active(state, content, "structural_chemistry")
    assert PA.program_active(state, content, "analytic_chemistry")
    state.paradigms[CHEM].status = "challenging"
    assert PA.program_active(state, content, "structural_chemistry")
    state.paradigms["dualism"].status = "superseded"
    old = PA.programs_of(content, "dualism")
    assert old and not any(PA.program_active(state, content, k) for k in old)


def test_refuting_the_founding_result_collapses_the_challenge(content):
    state = _game(content)
    f = _solve(state, content, _person(state, content), "ch_valence")
    testing.refute(state, content, f)
    ps = state.paradigms[CHEM]
    assert ps.status == "dormant" and ps.founder_id is None and not ps.stances
    assert not state.problems["ch_valence"].closed


# --- the campaign -----------------------------------------------------------------------------


def _challenge(content, seed=1):
    state = _game(content, seed)
    state.paradigms["dualism"].strain_true = 1.5
    founder = _person(state, content, position=Position.EXTRAORDINARIUS, age=35)
    _solve(state, content, founder, "ch_valence")
    return state, founder, content.paradigms[CHEM], state.paradigms[CHEM]


def test_the_old_and_invested_resist_more_than_the_young(content):
    state, founder, pd, ps = _challenge(content)
    young = _person(state, content, age=35)
    old = _person(state, content, age=68)
    old_credit = {old.id: 4.0}
    s_young = PA.stance_score(state, content, pd, ps, young, 3, {}, {})
    s_old = PA.stance_score(state, content, pd, ps, old, 3, old_credit, {})
    assert s_old < s_young


def test_students_lean_with_their_teacher(content):
    state, founder, pd, ps = _challenge(content)
    teacher = _person(state, content, age=60)
    student = _person(state, content, age=35, advisor=teacher)
    neutral = PA.stance_score(state, content, pd, ps, student, 3, {}, {})
    ps.stances[teacher.id] = "resists"
    assert PA.stance_score(state, content, pd, ps, student, 3, {}, {}) < neutral
    ps.stances[teacher.id] = "converts"
    assert PA.stance_score(state, content, pd, ps, student, 3, {}, {}) > neutral
    founders_student = _person(state, content, age=35, advisor=founder)
    assert PA.stance_score(state, content, pd, ps, founders_student, 3, {}, {}) > neutral


def test_rivals_of_the_founder_lean_away(content):
    state, founder, pd, ps = _challenge(content)
    c = _person(state, content, age=40)
    neutral = PA.stance_score(state, content, pd, ps, c, 3, {}, {})
    state.relationship(c.id, founder.id).friendship = -60.0
    assert PA.stance_score(state, content, pd, ps, c, 3, {}, {}) < neutral


def test_a_founder_who_reaches_a_chair_counts_as_a_convert(content):
    state, founder, pd, ps = _challenge(content)
    assert founder.id not in ps.stances  # an extraordinarius has no vote
    founder.position = Position.ORDINARIUS
    founder.stats_true.respectability = 0.0
    state.relationships = {}
    PA.campaign(state, content, pd)
    assert ps.stances[founder.id] == "converts"


def test_converts_stay_converted_and_a_majority_adopts(content):
    state, founder, pd, ps = _challenge(content)
    chairs = sorted(_chairs(state), key=lambda c: c.id)
    assert chairs
    for c in chairs[: len(chairs) // 2]:
        PA._convert(state, content, pd, ps, c.id)
    assert ps.status == "challenging"
    for c in chairs:
        PA._convert(state, content, pd, ps, c.id)
    PA.campaign(state, content, pd)
    assert ps.status == "adopted" and state.paradigms["dualism"].status == "superseded"


def test_the_scramble(content):
    state, founder, pd, ps = _challenge(content)
    b = content.balance.paradigms
    old_progs = set(PA.programs_of(content, "dualism"))
    open_old = next(p for p in state.problems.values() if p.program_id in old_progs and not p.closed)
    imp = open_old.importance_true
    for u in state.universities.values():
        u.equipment["galvanic_apparatus"] = 3
    holdout = _person(state, content, age=60)
    learned = holdout.stats_true.erudition
    early, late = _person(state, content, age=40), _person(state, content, age=40)
    for c in sorted(_chairs(state), key=lambda c: c.id):
        if c.id not in (holdout.id, late.id):
            PA._convert(state, content, pd, ps, c.id)
    ps.converted_at[early.id] = 0.0
    ps.converted_at[late.id] = 0.6
    ps.stances[late.id] = "converts"
    ps.stances[holdout.id] = "resists"
    pre = {c.id: c.prestige for c in (founder, early, late, holdout)}
    hinge = state.findings[ps.hinge_finding_id]
    hinge_imp = hinge.importance_true
    PA.adopt(state, content, pd)
    assert open_old.importance_true == pytest.approx(imp * b.importance_fall)
    assert all(u.equipment["galvanic_apparatus"] == 3 - pd.devalues["galvanic_apparatus"] for u in state.universities.values())
    assert holdout.stats_true.erudition == pytest.approx(learned * (1 - b.erudition_discount))
    assert founder.prestige == pytest.approx(pre[founder.id] + b.founder_prestige)
    assert early.prestige - pre[early.id] > late.prestige - pre[late.id] > 0  # early pays
    assert holdout.prestige == pytest.approx(max(0.0, pre[holdout.id] - b.resist_prestige))
    assert hinge.importance_true == pytest.approx(hinge_imp * b.hinge_importance_bonus, abs=1e-3)


# --- the player ----------------------------------------------------------------------------------


def test_the_player_declares_a_stand(content):
    state, founder, pd, ps = _challenge(content)
    pl = state.player
    pl.discipline_id, pl.university_id, pl.position = "philology", "berlin", Position.ORDINARIUS
    with pytest.raises(CommandError):
        apply_command(state, content, DeclareStance(paradigm_id=CHEM, stance="converts"))
    pl.discipline_id = "chemistry"
    apply_command(state, content, DeclareStance(paradigm_id=CHEM, stance="resists"))
    assert ps.stances[pl.id] == "resists"
    apply_command(state, content, DeclareStance(paradigm_id=CHEM, stance="converts"))
    assert ps.stances[pl.id] == "converts" and pl.id in ps.converted_at
    v = player_view(state, content)
    pv = next(x for x in v.paradigms if x.id == CHEM)
    assert pv.player_stance == "converts" and pv.can_declare and pv.founder == founder.name
    PA.campaign(state, content, pd)  # the campaign never decides for the player
    assert ps.stances.get(pl.id) == "converts"


def test_a_chair_in_the_field_is_asked_when_a_challenge_opens(content):
    state = _game(content)
    pl = state.player
    pl.discipline_id, pl.university_id, pl.position = "chemistry", "berlin", Position.ORDINARIUS
    _solve(state, content, _person(state, content), "ch_valence")
    d = next(d for d in state.pending_decisions if d.kind == PA.STANCE)
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id="waits"))
    assert state.paradigms[CHEM].stances[pl.id] == "waits"


def _student_on_hinge(content, seed=1):
    state = _game(content, seed)
    pl = state.player
    pl.discipline_id, pl.university_id, pl.position = "chemistry", "berlin", Position.ORDINARIUS
    s = _person(state, content, position=Position.PRIVATDOZENT, age=30, advisor=pl)
    s.current_problem_id = "ch_valence"
    PA.check_students_on_hinges(state, content)
    d = next(d for d in state.pending_decisions if d.kind == PA.HINGE_STUDENT)
    return state, pl, s, d


def test_backing_your_student_on_the_new_foundation(content):
    state, pl, s, d = _student_on_hinge(content)
    b = content.balance.paradigms
    p = state.problems["ch_valence"]
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id="back"))
    assert p.progress_true[s.id] == pytest.approx(b.back_progress * p.difficulty)
    assert state.relationship(pl.id, s.id).friendship == pytest.approx(b.back_friendship)
    PA.check_students_on_hinges(state, content)  # asked once per hinge
    assert not any(x.kind == PA.HINGE_STUDENT for x in state.pending_decisions)


def test_blocking_your_student_goes_on_the_ledger(content):
    blocked = defied = 0
    for seed in range(1, 15):
        state, pl, s, d = _student_on_hinge(content, seed)
        apply_command(state, content, ResolveDecision(decision_id=d.id, option_id="block"))
        assert any(e.kind == "act" and s.id in e.affected_ids for e in state.ledger)
        assert state.relationship(pl.id, s.id).friendship < 0
        if s.current_problem_id is None:
            blocked += 1
            state.paradigms["dualism"].strain_true = 5.0  # even once it's timely, they stay away while you live
            research.choose_problem_for_npc(state, content, s, 4.0, [state.problems["ch_valence"]])
            assert s.current_problem_id is None
        else:
            defied += 1
    assert blocked and defied  # some students go on without your blessing


# --- each run's temper of a field (variance) -------------------------------------------------------


def test_each_run_draws_its_own_temper(content):
    draws = set()
    for seed in range(1, 6):
        state = new_game(content, seed)
        ps = state.paradigms[CHEM]
        assert ps.threshold_true is not None and ps.threshold_true > 0
        assert state.paradigms["dualism"].threshold_true is None  # only challengers have one
        draws.add((ps.threshold_true, ps.conservatism_true, state.problems["ch_valence"].difficulty))
    assert len(draws) == 5


def test_the_drawn_threshold_decides_what_is_premature(content):
    state = _game(content)
    ps, old = state.paradigms[CHEM], state.paradigms["dualism"]
    old.strain_true = 1.0
    ps.threshold_true = 0.5
    assert not PA.premature(state, content, "ch_valence")
    ps.threshold_true = 1.5
    assert PA.premature(state, content, "ch_valence")
    assert PA.threshold(state, content.paradigms[CHEM]) == 1.5


def test_a_conservative_field_resists_harder(content):
    state = _game(content)
    pd = content.paradigms[CHEM]
    ps = state.paradigms[CHEM]
    chair = _person(state, content)
    ps.conservatism_true = 0.0
    open_minded = PA.stance_score(state, content, pd, ps, chair, 5, {}, {})
    ps.conservatism_true = 1.0
    assert PA.stance_score(state, content, pd, ps, chair, 5, {}, {}) == pytest.approx(open_minded - 1.0)


def test_the_temper_stays_hidden_from_the_view(content):
    import json

    state = new_game(content, 3)
    blob = json.dumps(player_view(state, content).model_dump(mode="json"))
    assert "threshold_true" not in blob and "conservatism" not in blob
