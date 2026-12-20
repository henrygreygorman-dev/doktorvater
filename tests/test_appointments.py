"""M4: appointments, lobbying, calls, friendships, correspondence and the university system."""

import pytest

from doktorvater.engine import ResolveDecision, apply_command, load_content, new_game
from doktorvater.engine.characters import generate_character
from doktorvater.engine.model import ActionType, Position
from doktorvater.engine.systems import appointments as AP
from doktorvater.engine.systems import institutions, lifecycle, relationships, research, students
from doktorvater.engine.systems.budget import TermBudget

from .helpers import resolve_all


@pytest.fixture(scope="module")
def quiet():
    """No noise in faculty votes, and NPC professors always accept calls."""
    return load_content(overrides={
        "balance.appointments.score_noise": 0.0,
        "balance.appointments.npc_accept_call_chance": 1.0,
    })


def _person(state, content, uni_id, discipline, position, *, prestige=10.0, age=40):
    c = generate_character(
        state, content, university=content.universities[uni_id], discipline_id=discipline,
        position=position, birth_year=state.date.year - age,
    )
    c.prestige = prestige
    state.characters[c.id] = c
    return c


def _chair_of(state, character_id):
    for uid in sorted(state.universities):
        for i, ch in enumerate(state.universities[uid].chairs):
            if ch.holder_id == character_id:
                return uid, i
    return None


def _vacate_npc_chair(state, content, uni_id, discipline):
    chairs = state.universities[uni_id].chairs
    idx = next(i for i, ch in enumerate(chairs) if ch.discipline_id == discipline and ch.holder_id is not None)
    lifecycle.die(state, content, state.characters[chairs[idx].holder_id])
    return idx


def _resolve_next_term(state, content):
    state.date = state.date.next()
    AP.log_digest(state, AP.resolve_vacancies(state, content))


# --- appointments -----------------------------------------------------------------------------


def test_a_death_opens_a_vacancy_the_faculty_fills_next_term(quiet):
    state = new_game(quiet, 1)
    idx = _vacate_npc_chair(state, quiet, "heidelberg", "chemistry")
    AP.open_vacancies(state, quiet)
    (vac,) = state.vacancies
    assert (vac.university_id, vac.chair_index, vac.rank) == ("heidelberg", idx, "ordinarius")
    AP.resolve_vacancies(state, quiet)  # same term: not yet
    assert state.vacancies
    _resolve_next_term(state, quiet)
    holder = state.characters[state.universities["heidelberg"].chairs[idx].holder_id]
    assert holder.alive and holder.discipline_id == "chemistry" and holder.position == Position.ORDINARIUS
    assert not state.vacancies


def test_the_faculty_prefers_its_friends(quiet):
    state = new_game(quiet, 1)
    idx = _vacate_npc_chair(state, quiet, "heidelberg", "chemistry")
    a = _person(state, quiet, "leipzig", "chemistry", Position.PRIVATDOZENT, prestige=60)
    b = _person(state, quiet, "leipzig", "chemistry", Position.PRIVATDOZENT, prestige=50)
    for f in AP.faculty_of(state, "heidelberg"):
        relationships.change(state, f.id, b.id, 100)
    AP.open_vacancies(state, quiet)
    _resolve_next_term(state, quiet)
    assert state.universities["heidelberg"].chairs[idx].holder_id == b.id


def test_lobbying_for_your_student(quiet):
    state = new_game(quiet, 1)
    resolve_all(state, quiet)
    p = state.player
    pd = _person(state, quiet, "goettingen", "mathematics", Position.PRIVATDOZENT, prestige=200)  # a real chance (10, Phase 0.1)
    pd.advisor_ids = [p.id]
    pd.affinity_to_advisor = 60
    p.favor, p.influence = 10.0, 5.0
    _vacate_npc_chair(state, quiet, "heidelberg", "mathematics")
    AP.open_vacancies(state, quiet)
    d = next(d for d in state.pending_decisions if d.kind == AP.APPOINTMENT)
    assert any(o.id == f"name:{pd.id}" for o in d.options)  # lineage: you can lend your name
    apply_command(state, quiet, ResolveDecision(decision_id=d.id, option_id=f"favor:{pd.id}"))
    ab = quiet.balance.appointments
    assert state.vacancies[0].lobby[pd.id] == pytest.approx(10 * ab.lobby_favor_weight + 5 * ab.lobby_influence_weight)
    assert p.favor == 0 and p.influence == 0


def test_strong_universities_poach_from_weaker_ones(quiet):
    state = new_game(quiet, 1)
    uni = state.universities
    uni["heidelberg"].prestige_by_discipline["chemistry"] = 60
    uni["marburg"].prestige_by_discipline["chemistry"] = 10
    star = state.characters[next(ch.holder_id for ch in uni["marburg"].chairs if ch.discipline_id == "chemistry")]
    star.prestige = 400
    idx = _vacate_npc_chair(state, quiet, "heidelberg", "chemistry")
    AP.open_vacancies(state, quiet)
    assert star.id in state.vacancies[0].candidate_ids
    _resolve_next_term(state, quiet)
    assert uni["heidelberg"].chairs[idx].holder_id == star.id and star.university_id == "heidelberg"
    assert any(ch.discipline_id == "chemistry" and ch.holder_id is None for ch in uni["marburg"].chairs)
    AP.open_vacancies(state, quiet)  # the chain continues at Marburg
    assert any(v.university_id == "marburg" for v in state.vacancies)


def test_the_player_is_called_and_may_decline(quiet):
    state = new_game(quiet, 1)
    resolve_all(state, quiet)
    p = state.player  # ordinarius of mathematics at Göttingen
    p.prestige = 1000
    uni = state.universities
    uni["berlin"].prestige_by_discipline["mathematics"] = 100
    _vacate_npc_chair(state, quiet, "berlin", "mathematics")
    AP.open_vacancies(state, quiet)
    resolve_all(state, quiet)  # stay out of the lobbying
    _resolve_next_term(state, quiet)
    d = next(d for d in state.pending_decisions if d.kind == AP.CALL)
    before = p.prestige
    apply_command(state, quiet, ResolveDecision(decision_id=d.id, option_id=AP.DECLINE))
    assert p.university_id == "goettingen" and p.prestige == before + quiet.balance.appointments.decline_call_prestige
    assert p.id in state.vacancies[0].declined_ids


def test_accepting_a_call_moves_you_and_your_loyal_students(quiet):
    state = new_game(quiet, 1)
    resolve_all(state, quiet)
    p = state.player
    p.prestige = 1000
    loyal = _person(state, quiet, "goettingen", "mathematics", Position.NONE, age=22)
    students.enroll(state, quiet, loyal, p)
    loyal.affinity_to_advisor = 80
    cool = _person(state, quiet, "goettingen", "mathematics", Position.NONE, age=22)
    students.enroll(state, quiet, cool, p)
    cool.affinity_to_advisor = 10
    state.universities["berlin"].prestige_by_discipline["mathematics"] = 100
    _vacate_npc_chair(state, quiet, "berlin", "mathematics")
    AP.open_vacancies(state, quiet)
    resolve_all(state, quiet)
    _resolve_next_term(state, quiet)
    d = next(d for d in state.pending_decisions if d.kind == AP.CALL)
    apply_command(state, quiet, ResolveDecision(decision_id=d.id, option_id=AP.ACCEPT))
    assert p.university_id == "berlin" and _chair_of(state, p.id)[0] == "berlin"
    assert loyal.university_id == "berlin" and cool.university_id == "goettingen"
    assert any(ch.discipline_id == "mathematics" and ch.holder_id is None for ch in state.universities["goettingen"].chairs)


# --- institutions -------------------------------------------------------------------------------


def test_ministries_fund_catch_up_chairs():
    eager = load_content(overrides={
        "balance.appointments.catchup_base": 100.0,
        "balance.institutions.chair_growth_base": 0.0,
    })
    state = new_game(eager, 1)
    state.universities["marburg"].prestige_by_discipline["physics"] = 1  # Hesse far behind in physics
    before = sum(ch.discipline_id == "physics" for ch in state.universities["marburg"].chairs)
    institutions.catch_up(state, eager)
    after = sum(ch.discipline_id == "physics" for ch in state.universities["marburg"].chairs)
    assert after == before + 1


def test_funding_grows(content):
    state = new_game(content, 1)
    before = {u: x.funding for u, x in state.universities.items()}
    institutions.grow_funding(state, content)
    assert all(state.universities[u].funding > before[u] for u in before)


# --- friendships ---------------------------------------------------------------------------------


def test_colleagues_drift_by_ideology_and_distance_fades(content):
    state = new_game(content, 1)
    a = _person(state, content, "leipzig", "physics", Position.PRIVATDOZENT)
    b = _person(state, content, "leipzig", "chemistry", Position.PRIVATDOZENT)
    c = _person(state, content, "leipzig", "philology", Position.PRIVATDOZENT)
    far = _person(state, content, "marburg", "physics", Position.PRIVATDOZENT)
    a.ideology, b.ideology, c.ideology = "liberal", "liberal", "conservative"
    for x in (a, b, c):  # alike in everything but ideology
        x.romantic_axis, x.registered_religion, x.origin, x.current_drift = 0.0, "protestant", "german", {}
    relationships.change(state, a.id, far.id, 50)
    rb = content.balance.relationships
    fr = relationships._friction(state, content)  # D1.3: far apart on warm currents, a little further apart
    rub = (lambda x, y: fr(x, y)) if fr is not None else (lambda x, y: 0.0)
    ab, ac = rub(a, b), rub(a, c)
    relationships.year_end(state, content)
    assert relationships.friendship(state, a.id, b.id) == pytest.approx(rb.same_ideology_drift - ab, abs=1e-3)
    assert relationships.friendship(state, a.id, c.id) == pytest.approx(rb.opposed_ideology_drift - ac, abs=1e-3)
    assert ac > ab  # a liberal and a conservative are further apart than two liberals
    assert relationships.friendship(state, a.id, far.id) == pytest.approx(50 * (1 - rb.distance_decay))


def test_letters_keep_distant_friendships(content):
    state = new_game(content, 1)
    a = _person(state, content, "leipzig", "physics", Position.PRIVATDOZENT)
    far = _person(state, content, "marburg", "physics", Position.PRIVATDOZENT)
    relationships.change(state, a.id, far.id, 50)
    a.correspond_months = 1.0
    rb = content.balance.relationships
    relationships.year_end(state, content)
    assert relationships.friendship(state, a.id, far.id) == pytest.approx(50 * (1 - rb.distance_decay + rb.correspondence_retention))


def test_cultivation_and_correspondence_make_friends(content):
    state = new_game(content, 1)
    p = state.player
    months = {x: 0.0 for x in ActionType} | {ActionType.CULTIVATE: 1.0, ActionType.CORRESPOND: 1.0}
    b = TermBudget(total_months=4, teaching_months=0, scutwork_multiplier=1, slipped_months=0, months=months, in_debt=False)
    relationships.term_update(state, content, {p.id: b})
    friends = [k for k, r in state.relationships.items() if p.id in k.split("|") and r.friendship > 0]
    assert len(friends) >= 2


def test_rivals_keep_you_sharp(content):
    state = new_game(content, 1)
    resolve_all(state, content)
    p = state.player
    prob = state.problems[p.current_problem_id]
    rival = _person(state, content, "berlin", p.discipline_id, Position.PRIVATDOZENT)
    rival.current_problem_id = next(
        x.id for x in state.problems.values() if x.program_id == prob.program_id and not x.closed and x.id != prob.id
    )
    relationships.change(state, p.id, rival.id, -50)
    mult = relationships.program_multipliers(state, content, {p.id: 2.0, rival.id: 2.0})
    assert mult[p.id] == pytest.approx(1 + content.balance.relationships.rival_research_bonus)


# --- correspondence -------------------------------------------------------------------------------


def _rumor_setup(content, months):
    state = new_game(content, 1)
    resolve_all(state, content)
    p = state.player
    prob = state.problems[p.current_problem_id]
    far = _person(state, content, "berlin", p.discipline_id, Position.PRIVATDOZENT)
    near = _person(state, content, p.university_id, p.discipline_id, Position.PRIVATDOZENT)
    for c in (far, near):
        c.current_problem_id = prob.id
        prob.progress_true[c.id] = prob.difficulty * 0.4
    p.correspond_months = months
    return state, prob, far, near


def test_colleagues_are_always_known_and_letters_reveal_the_rest(content):
    state, prob, far, near = _rumor_setup(content, months=5.0)  # chance > 1: certain
    research.update_rumors(state, content)
    assert near.id in prob.progress_rumor and far.id in prob.progress_rumor


def test_without_letters_distant_rivals_may_go_unheard(content):
    deaf = load_content(overrides={"balance.correspondence.base_hear_chance": 0.0})
    state, prob, far, near = _rumor_setup(deaf, months=0.0)
    research.update_rumors(state, deaf)
    assert near.id in prob.progress_rumor and far.id not in prob.progress_rumor


# --- M6: disciplines are porous -------------------------------------------------------------


def _published(state, author, problem_id):
    from doktorvater.engine.model import Authorship, Finding

    pr = state.problems[problem_id]
    f = Finding(id=state.new_id("f"), problem_id=pr.id, program_id=pr.program_id, type=pr.type,
                authors=[Authorship(character_id=author.id, credit_share=1.0)], completed_term=0, published_term=0,
                sound_true=True, importance_true=1.0, confidence_logodds=0.0, importance_estimate=1.0)
    state.findings[f.id] = f
    return f


def test_fit_is_adjacency_or_the_share_of_your_work_in_the_field(quiet):
    state = new_game(quiet, 1)
    philologist = _person(state, quiet, "berlin", "philology", Position.PRIVATDOZENT)
    mathematician = _person(state, quiet, "berlin", "mathematics", Position.PRIVATDOZENT)
    assert AP.fit(state, quiet, mathematician, "mathematics") == 1.0
    assert AP.fit(state, quiet, mathematician, "physics") == pytest.approx(quiet.adjacency("mathematics", "physics", 1810))
    assert AP.fit(state, quiet, philologist, "physics") < quiet.balance.appointments.min_fit
    _published(state, philologist, "cm_stellar_parallax")  # a physics problem, improbably
    assert AP.fit(state, quiet, philologist, "physics") == 1.0


def test_a_mathematician_can_be_called_to_physics_and_changes_fields(quiet):
    state = new_game(quiet, 1)
    idx = _vacate_npc_chair(state, quiet, "marburg", "physics")
    for c in list(state.living_characters()):
        if c.discipline_id == "physics" and c.position != Position.ORDINARIUS:
            c.position = Position.NONE  # nobody in physics wants it
            c.doctorate_term = None
    star = _person(state, quiet, "marburg", "mathematics", Position.PRIVATDOZENT, prestige=200.0)
    AP.open_vacancies(state, quiet)
    vac = next(v for v in state.vacancies if v.university_id == "marburg" and v.chair_index == idx)
    assert star.id in vac.candidate_ids
    _resolve_next_term(state, quiet)
    assert state.universities["marburg"].chairs[idx].holder_id == star.id
    assert star.discipline_id == "physics" and star.position == Position.ORDINARIUS
    assert any("turning from Mathematics to Physics" in e.text for e in state.log)


# --- better posts, and one post a term ----------------------------------------------------------------


def _vacancy(state, uid, discipline, rank="ordinarius", vid="vx"):
    from doktorvater.engine.model import Chair, Vacancy

    chairs = state.universities[uid].chairs
    chairs.append(Chair(discipline_id=discipline, rank=rank))
    vac = Vacancy(id=vid, university_id=uid, chair_index=len(chairs) - 1, discipline_id=discipline, rank=rank,
                  opened_term=state.date.index - 1, candidate_ids=[])
    state.vacancies.append(vac)
    return vac


def test_a_chair_is_judged_against_the_one_held_in_ones_own_field(quiet):
    state = new_game(quiet, 1)
    unis = state.universities
    phys = _person(state, quiet, "berlin", "physics", Position.ORDINARIUS)
    unis["berlin"].prestige_by_discipline.update(physics=80.0, chemistry=10.0)
    unis["marburg"].prestige_by_discipline.update(chemistry=30.0)
    vac = _vacancy(state, "marburg", "chemistry")
    assert not AP.better_post(state, quiet, phys, vac)  # Marburg's chemistry is no step up from Berlin's physics
    unis["marburg"].prestige_by_discipline.update(chemistry=120.0)
    assert AP.better_post(state, quiet, phys, vac)
    eo = _person(state, quiet, "berlin", "physics", Position.EXTRAORDINARIUS)
    unis["marburg"].prestige_by_discipline.update(physics=5.0)
    assert AP.better_post(state, quiet, eo, _vacancy(state, "marburg", "physics", vid="vy"))  # a promotion


def test_a_full_professor_moves_sideways_only_for_a_reason(quiet):
    state = new_game(quiet, 1)
    unis = state.universities
    a = _person(state, quiet, "leipzig", "chemistry", Position.ORDINARIUS, prestige=80)
    unis["leipzig"].prestige_by_discipline["chemistry"] = 20.0
    unis["heidelberg"].prestige_by_discipline["chemistry"] = 20.0
    vac = _vacancy(state, "heidelberg", "chemistry")
    assert not AP._eligible(state, quiet, a, vac)
    rival = next(c for c in AP.faculty_of(state, "leipzig") if c.id != a.id)
    relationships.change(state, a.id, rival.id, -60.0)
    state._term_cache.clear()
    assert AP.reason_to_leave(state, quiet, a, vac) == "rival"
    assert AP._eligible(state, quiet, a, vac)


def test_two_offers_in_one_term_the_better_one_is_taken(quiet):
    state = new_game(quiet, 1)
    unis = state.universities
    star = _person(state, quiet, "giessen", "chemistry", Position.PRIVATDOZENT, prestige=500)
    unis["heidelberg"].prestige_by_discipline["chemistry"] = 40.0
    unis["marburg"].prestige_by_discipline["chemistry"] = 15.0
    weak = _vacancy(state, "marburg", "chemistry", vid="v_weak")
    strong = _vacancy(state, "heidelberg", "chemistry", vid="v_strong")
    for v in (weak, strong):
        v.candidate_ids = AP.candidates_for(state, quiet, v)
        assert star.id in v.candidate_ids
    AP.resolve_vacancies(state, quiet)
    assert star.university_id == "heidelberg" and _chair_of(state, star.id) == ("heidelberg", strong.chair_index)
    other = unis["marburg"].chairs[weak.chair_index].holder_id
    assert other is not None and other != star.id  # Marburg's post went to its next candidate
    held = [cid for u in unis.values() for ch in u.chairs for cid in [ch.holder_id] if cid == star.id]
    assert len(held) == 1


def test_the_players_calls_come_together(quiet):
    state = new_game(quiet, 1)
    resolve_all(state, quiet)
    p = state.player
    p.prestige = 2000
    unis = state.universities
    unis["berlin"].prestige_by_discipline["mathematics"] = 150.0
    unis["leipzig"].prestige_by_discipline["mathematics"] = 120.0
    a = _vacancy(state, "leipzig", "mathematics", vid="v_leipzig")
    b = _vacancy(state, "berlin", "mathematics", vid="v_berlin")
    for v in (a, b):
        v.candidate_ids = AP.candidates_for(state, quiet, v)
    state.pending_decisions.clear()
    AP.resolve_vacancies(state, quiet)
    calls = [d for d in state.pending_decisions if d.kind == AP.CALL]
    assert len(calls) == 1 and set(calls[0].payload["vacancy_ids"]) == {"v_leipzig", "v_berlin"}
    d = calls[0]
    assert d.options[0].id == AP.ACCEPT and "Berlin" in d.options[0].label  # the better post first
    apply_command(state, quiet, ResolveDecision(decision_id=d.id, option_id="accept:v_leipzig"))
    assert p.university_id == "leipzig"
    assert p.id in b.declined_ids  # one post a term: Berlin is turned down
