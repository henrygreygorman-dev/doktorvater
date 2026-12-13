"""M2: recruitment, advising, graduation, careers and succession."""

import pytest

from doktorvater.engine import (
    CommandError,
    ResolveDecision,
    Retire,
    SetAdvisingWeight,
    advance_term,
    apply_command,
    load_content,
    new_game,
    to_json,
)
from doktorvater.engine.calendar import Term
from doktorvater.engine.characters import generate_character
from doktorvater.engine.model import ActionType, Authorship, Finding, Position
from doktorvater.engine.systems import advising, lineage, research, students, succession
from doktorvater.engine.systems.budget import TermBudget
from doktorvater.engine.view import player_view

from .helpers import play, resolve_all

A = ActionType


def _vacation_game(content, seed=1):
    """A game at the end of the first vacation term, with the recruitment prompt open."""
    state = new_game(content, seed)
    resolve_all(state, content)
    state.date = state.date.model_copy(update={"term": Term.VACATION})
    students.generate_pools(state, content)
    students.open_recruitment(state, content)
    return state


def _recruit_decision(state):
    return next(d for d in state.pending_decisions if d.kind == students.RECRUIT)


def _new_student(state, content, advisor, *, age=22, affinity=50.0, terms=0):
    c = generate_character(
        state, content,
        university=content.universities[advisor.university_id],
        discipline_id=advisor.discipline_id,
        position=Position.NONE,
        birth_year=state.date.year - age,
    )
    state.characters[c.id] = c
    students.enroll(state, content, c, advisor)
    c.affinity_to_advisor = affinity
    c.enrolled_term = state.date.index - terms
    return c


def _publish_for(state, student, problem_id=None):
    p = state.problems[problem_id] if problem_id else next(
        p for p in state.problems.values() if not p.closed and p.discipline_id == student.discipline_id
    )
    f = Finding(
        id=state.new_id("F"), problem_id=p.id, program_id=p.program_id, type=p.type,
        authors=[Authorship(character_id=student.id, credit_share=1.0)], completed_term=state.date.index,
        held=True, sound_true=True, importance_true=1.0, confidence_logodds=0.0, importance_estimate=1.0,
    )
    state.findings[f.id] = f
    return f, p


# --- recruitment ---------------------------------------------------------------------------


def test_vacation_pools_offer_candidates_with_noisy_signals(content):
    state = _vacation_game(content)
    d = _recruit_decision(state)
    ids = d.payload["candidate_ids"]
    sb = content.balance.students
    assert sb.pool_min <= len(ids) <= sb.pool_max
    for cid in ids:
        c = state.characters[cid]
        assert c.position == Position.NONE and sb.age_min <= c.age(state.date.year) <= sb.age_max
        assert set(c.exam) == {"insight", "rigor"} and set(c.letter) == {"insight", "rigor"}
        # The player's starting estimate is the exam, not the truth.
        assert c.stats_estimate["insight"].mean == c.exam["insight"]
    assert d.options[-1].id == students.DONE_OPTION


def test_recruiting_enrolls_and_offers_the_rest(content):
    state = _vacation_game(content)
    d = _recruit_decision(state)
    first = d.payload["candidate_ids"][0]
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id=first))
    s = state.characters[first]
    assert s.position == Position.STUDENT and s.advisor_ids == [state.player_character_id]
    sb = content.balance.students
    assert sb.initial_affinity_min <= s.affinity_to_advisor <= sb.initial_affinity_max
    again = _recruit_decision(state)
    assert first not in again.payload["candidate_ids"]


def test_capacity_limits_recruitment(content):
    state = _vacation_game(content)
    state.pending_decisions = []
    for _ in range(students.capacity(state.player, content)):
        _new_student(state, content, state.player)
    students.open_recruitment(state, content)
    assert not any(d.kind == students.RECRUIT for d in state.pending_decisions)


def test_stipend_students_need_money_in_hand(content):
    state = _vacation_game(content)
    state.pending_decisions = []
    state.player.money = 0
    students.open_recruitment(state, content)
    d = _recruit_decision(state)
    for o in d.options[:-1]:
        assert o.enabled == state.characters[o.id].self_funded


def test_untaken_candidates_leave_and_npcs_recruit(content):
    state = _vacation_game(content)
    resolve_all(state, content)  # the player takes some
    ids = [cid for ids in state.recruitment_pools.values() for cid in ids]
    students.npc_recruitment(state, content)
    students.dispose_pools(state)
    taken = [cid for cid in ids if cid in state.characters]
    assert all(state.characters[cid].position == Position.STUDENT for cid in taken)
    assert state.recruitment_pools == {}


def test_stipends_are_paid_by_the_advisor(content):
    state = new_game(content, 1)
    p = state.player
    s = _new_student(state, content, p)
    s.self_funded = False
    before = p.money
    students.pay_stipends(state, content)
    assert p.money == pytest.approx(before - content.economy.student_stipend / 3)


# --- advising ---------------------------------------------------------------------------------


def test_advising_sharpens_estimates_teaches_and_builds_affinity(content):
    state = new_game(content, 1)
    p = state.player
    s = _new_student(state, content, p, affinity=30.0)
    s.stats_true.set("rigor", 5.0)  # the founder (Rigor 16) has a lot to teach
    s.stats_true.set("charm", 15.0)  # ...and no charm to teach (8)
    sd0 = s.stats_estimate["insight"].sd
    advising.advise_student(state, content, p, s, 2.0)
    assert s.stats_estimate["insight"].sd < sd0
    assert s.stats_true.rigor == pytest.approx(5.0 + 2.0 * content.balance.advising.rigor_per_month)
    assert s.stats_true.charm == 15.0
    assert s.affinity_to_advisor > 30.0


def test_npc_advising_does_not_inform_the_player(content):
    state = new_game(content, 1)
    npc = next(c for c in state.living_characters() if c.id != state.player_character_id)
    s = _new_student(state, content, npc)
    sd0 = s.stats_estimate["insight"].sd
    advising.advise_student(state, content, npc, s, 3.0)
    assert s.stats_estimate["insight"].sd == sd0


def test_neglect_costs_affinity_and_weights_split_time(content):
    state = new_game(content, 1)
    p = state.player
    a = _new_student(state, content, p, affinity=50.0)
    b = _new_student(state, content, p, affinity=50.0)
    apply_command(state, content, SetAdvisingWeight(student_id=a.id, weight=3.0))
    budget = TermBudget(total_months=4, teaching_months=0, scutwork_multiplier=1, slipped_months=0,
                        months={x: 0.0 for x in ActionType} | {A.ADVISE: 1.0}, in_debt=False)
    advising.run_advising(state, content, {p.id: budget})
    assert a.advised_months_last_term == pytest.approx(0.75)
    assert b.advised_months_last_term == pytest.approx(0.25)
    assert b.affinity_to_advisor < 50.0 + 0.25 * 2.0 * 1.25  # got some, but then lost the neglect penalty
    with pytest.raises(CommandError):
        apply_command(state, content, SetAdvisingWeight(student_id="nobody", weight=1.0))


# --- graduation and careers ----------------------------------------------------------------------


def test_graduation_needs_time_and_a_publication(content):
    state = new_game(content, 1)
    sb = content.balance.students
    s = _new_student(state, content, state.player, terms=sb.min_terms)
    students.graduation(state, content)
    assert s.position == Position.STUDENT  # no publication yet
    f, _ = _publish_for(state, s)
    research.publish(state, content, f)
    students.graduation(state, content)
    assert s.position == Position.PRIVATDOZENT and s.doctorate_term == state.date.index


def test_students_without_results_eventually_give_up(content):
    state = new_game(content, 1)
    s = _new_student(state, content, state.player, terms=content.balance.students.max_terms)
    students.graduation(state, content)
    assert s.position == Position.NONE and s.left_academia_term == state.date.index


def test_a_students_publication_reflects_on_the_teacher(content):
    state = new_game(content, 1)
    p = state.player
    s = _new_student(state, content, p)
    f, _ = _publish_for(state, s)
    before = p.prestige
    research.publish(state, content, f)
    pb = content.balance.prestige
    full = f.importance_estimate * pb.publish_author_multiplier
    assert p.prestige == pytest.approx(before + full * pb.teacher_share_student)


def test_alumni_credit_travels_up_the_lineage(content):
    state = new_game(content, 1)
    p = state.player
    s = _new_student(state, content, p)
    s.position = Position.PRIVATDOZENT  # graduated
    g = _new_student(state, content, s)  # a grand-student, still studying
    pb = content.balance.prestige
    f, _ = _publish_for(state, s)
    before = p.prestige
    research.publish(state, content, f)
    assert p.prestige == pytest.approx(before + f.importance_estimate * pb.publish_author_multiplier * pb.teacher_share_alumnus)
    f2, _ = _publish_for(state, g)
    before_p, before_s = p.prestige, s.prestige
    research.publish(state, content, f2)
    full = f2.importance_estimate * pb.publish_author_multiplier
    assert s.prestige == pytest.approx(before_s + full * pb.teacher_share_student)
    assert p.prestige == pytest.approx(before_p + full * pb.teacher_share_student * pb.teacher_share_decay)


def test_empty_chairs_go_to_privatdozenten_in_the_field(content):
    strict = load_content(overrides={"balance.careers.outsider_chance": 0.0})
    state = new_game(strict, 1)
    holder = next(c for c in state.living_characters() if c.id != state.player_character_id)
    pd = _new_student(state, strict, holder)
    pd.position = Position.PRIVATDOZENT
    pd.prestige = 500  # clearly the best candidate
    uni = state.universities[holder.university_id]
    idx = next(i for i, ch in enumerate(uni.chairs) if ch.holder_id == holder.id)
    uni.chairs[idx].holder_id = None
    students.fill_empty_chairs(state, strict)
    assert uni.chairs[idx].holder_id == pd.id and pd.position == Position.ORDINARIUS


# --- lineage and succession ----------------------------------------------------------------------


def test_heir_eligibility_follows_the_affinity_chain(content):
    state = new_game(content, 1)
    p = state.player
    loyal = _new_student(state, content, p, affinity=60.0)
    cool = _new_student(state, content, p, affinity=30.0)
    young = _new_student(state, content, p, affinity=90.0, age=18)
    grand = _new_student(state, content, loyal, affinity=80.0)
    assert lineage.chain_affinity(state, p.id, grand.id) == 60.0
    heirs = {h.character_id: h for h in lineage.heir_candidates(state, content)}
    assert heirs[loyal.id].eligible and heirs[grand.id].eligible
    assert not heirs[cool.id].eligible and not heirs[young.id].eligible


def test_lost_students_are_a_last_resort(content):
    state = new_game(content, 1)
    p = state.player
    s = _new_student(state, content, p, affinity=25.0)
    heirs = lineage.heir_candidates(state, content)
    assert [h.character_id for h in heirs if h.eligible] == [s.id]
    assert heirs[0].lost_student


def test_lost_student_loyalty_is_discounted_by_generation(content):
    state = new_game(content, 1)
    p = state.player
    s = _new_student(state, content, p, affinity=5.0)  # cold to you
    g = _new_student(state, content, s, affinity=30.0)  # fond of their own (NPC) advisor
    assert lineage.lost_student_loyalty(state, content, g) == (30.0 * content.balance.succession.lost_student_decay, 2)
    assert not any(h.eligible for h in lineage.heir_candidates(state, content))
    g.affinity_to_advisor = 45.0  # 22.5 after the discount: enough
    assert [h.character_id for h in lineage.heir_candidates(state, content) if h.eligible] == [g.id]


def test_death_with_an_heir_continues_the_game(content):
    state = new_game(content, 1)
    resolve_all(state, content)
    founder = state.player
    heir = _new_student(state, content, founder, affinity=70.0)
    heir.position = Position.PRIVATDOZENT
    founder.birth_year = 1600
    advance_term(state, content)
    assert not founder.alive and state.game_over is None
    d = next(d for d in state.pending_decisions if d.kind == succession.SUCCESSION)
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id=heir.id))
    assert state.player_character_id == heir.id
    assert state.player_history == [founder.id, heir.id]
    play(state, content, 3)
    assert state.game_over is None or state.game_over.reason == "time"


def test_death_without_an_heir_ends_the_lineage(content):
    state = new_game(content, 1)
    resolve_all(state, content)
    _new_student(state, content, state.player, affinity=5.0)
    state.player.birth_year = 1600
    play(state, content, 1)
    assert state.game_over is not None and state.game_over.reason == "extinction"


def test_retirement(content):
    state = new_game(content, 1)
    resolve_all(state, content)
    founder = state.player
    with pytest.raises(CommandError, match="too young"):
        apply_command(state, content, Retire())
    founder.birth_year = state.date.year - 70
    with pytest.raises(CommandError, match="no one"):
        apply_command(state, content, Retire())
    heir = _new_student(state, content, founder, affinity=70.0)
    apply_command(state, content, Retire())
    d = next(d for d in state.pending_decisions if d.kind == succession.SUCCESSION)
    assert d.options[-1].id == succession.NOT_YET
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id=heir.id))
    assert founder.position == Position.EMERITUS and founder.alive
    assert all(ch.holder_id != founder.id for u in state.universities.values() for ch in u.chairs)
    assert state.player_character_id == heir.id


# --- the view --------------------------------------------------------------------------------------


def test_view_shows_students_by_estimate_only(content):
    state = new_game(content, 1)
    s = _new_student(state, content, state.player)
    v = player_view(state, content)
    (sv,) = v.students
    assert sv.id == s.id
    assert "insight" not in sv.stats_visible and "rigor" not in sv.stats_visible
    assert sv.estimates["insight"].mean == s.stats_estimate["insight"].mean
    assert [n.id for n in v.lineage] == [state.player_character_id, s.id]


def test_a_long_game_with_students_is_deterministic(content):
    from doktorvater.engine import to_json

    def run():
        state = new_game(content, 11)
        return to_json(play(state, content, 30))

    assert run() == run()
