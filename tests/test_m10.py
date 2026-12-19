"""M10 (docs/10): a wider world. Universities with dates, careers outside the chair, contracts, NPC schools,
and the background tier and caches that keep a bigger world fast."""

import pytest

from doktorvater.engine import new_game
from doktorvater.engine.calendar import GameDate, Term
from doktorvater.engine.characters import generate_character
from doktorvater.engine.commands import ResolveDecision, apply_command
from doktorvater.engine.model import ActionType, Position, Vacancy
from doktorvater.engine.save import from_json, to_json
from doktorvater.engine.systems import appointments, careers, economy, institutions, relationships, research
from doktorvater.engine.systems.budget import compute_budget
from doktorvater.engine.systems.lineage import students_of_any
from doktorvater.engine.turn import advance_term, background_ids
from doktorvater.engine.view import person_view, player_view

from .helpers import play, resolve_all


def _game(content, seed=1):
    state = new_game(content, seed)
    resolve_all(state, content)
    return state


def _person(state, content, uni="berlin", discipline="physics", position=Position.ORDINARIUS, age=45, sex=None):
    kw = {"sex": sex} if sex else {}
    c = generate_character(state, content, university=content.universities[uni], discipline_id=discipline,
                           position=position, birth_year=state.date.year - age, **kw)
    state.characters[c.id] = c
    return c


# --- universities -------------------------------------------------------------------------------


def test_about_fifteen_universities_some_founded_or_renamed_later(content):
    assert len([u for u in content.universities.values() if u.kind == "university"]) >= 15
    state = _game(content)
    assert "bonn" not in state.universities and "strasbourg" not in state.universities
    assert state.universities["munich"].name == "Landshut"
    state.date = GameDate(year=1817, term=Term.VACATION)
    institutions.found_and_rename(state, content)
    assert "bonn" in state.universities
    assert all(ch.holder_id is None for ch in state.universities["bonn"].chairs)
    state.date = GameDate(year=1825, term=Term.VACATION)
    institutions.found_and_rename(state, content)
    assert state.universities["munich"].name == "Munich"
    assert any("becomes the University of Munich" in e.text for e in state.log)


# --- careers ------------------------------------------------------------------------------------


def test_career_options_respect_years_fields_means_and_sex(content):
    state = _game(content)
    man = _person(state, content, discipline="chemistry", position=Position.NONE, age=28, sex="male")
    man.private_income = 0
    ids = {cd.id for cd in careers.options(state, content, man)}
    assert "gymnasium_teacher" in ids
    assert "industrial_chemist" not in ids  # not until 1860
    assert "private_scholar" not in ids  # needs means
    assert "girls_school_teacher" not in ids and "abroad" not in ids  # for women
    state.date = GameDate(year=1870, term=Term.WINTER)
    man.private_income = 2000
    ids = {cd.id for cd in careers.options(state, content, man)}
    assert {"industrial_chemist", "private_scholar"} <= ids


def test_a_career_replaces_teaching_salary_and_scales_research_and_prestige(content):
    state = _game(content)
    c = _person(state, content, uni="goettingen", discipline="mathematics", position=Position.PRIVATDOZENT, age=30)
    cd = content.careers.careers["gymnasium_teacher"]
    careers.take(state, content, c, cd, "leaves the universities")
    assert c.position == Position.NONE and c.career_id == cd.id and c.left_academia_term is not None
    assert c in [x for x in state.living_characters() if x.career_id]
    b = compute_budget(c, content, GameDate(year=1811, term=Term.VACATION), has_students=False)
    assert b.teaching_months == pytest.approx(cd.obligation)  # the obligation, even out of term
    import dataclasses

    income, _ = economy.term_income_and_need(state, content, c, dataclasses.replace(b, months={}))
    assert income == pytest.approx((cd.income + c.private_income) / 3.0)
    assert careers.research_factor(content, c, "mathematics") == pytest.approx(cd.research_factor("mathematics"))
    assert careers.prestige_factor(content, c) == pytest.approx(cd.prestige)


def test_barred_doctors_always_leave_and_women_take_careers_open_to_them(content):
    state = _game(content)
    s = _person(state, content, discipline="astronomy", position=Position.STUDENT, age=26, sex="female")
    assert careers.leave_chance(state, content, s) == pytest.approx(content.careers.leaving["max"])
    opts = careers.options(state, content, s)
    assert opts and all(cd.women or cd.women_only for cd in opts)


def test_a_strong_record_brings_a_call_back(content):
    state = _game(content)
    c = _person(state, content, uni="halle", discipline="physics", position=Position.PRIVATDOZENT, age=40)
    careers.take(state, content, c, content.careers.careers["gymnasium_teacher"], "leaves")
    c.doctorate_term = state.date.index - 30
    vac = Vacancy(id="v_test", university_id="berlin", discipline_id="physics", chair_index=0, rank="ordinarius",
                  opened_term=state.date.index, candidate_ids=[])
    c.prestige = content.careers.call_back_prestige - 1
    assert not appointments._eligible(state, content, c, vac)
    c.prestige = content.careers.call_back_prestige + 1
    assert appointments._eligible(state, content, c, vac)
    appointments.appoint(state, content, c, vac)
    assert c.career_id is None and c.position == Position.ORDINARIUS


def test_most_new_doctors_leave_the_universities(content):
    state = _game(content)
    for _ in range(60):
        s = _person(state, content, position=Position.STUDENT, age=26, sex="male")
        s.private_income = 0
        careers.after_doctorate(state, content, s)
    left = sum(1 for c in state.characters.values() if c.career_id and c.position == Position.NONE)
    assert 20 <= left <= 50


# --- contracts ----------------------------------------------------------------------------------


def test_a_chemistry_contract_pays_takes_months_and_delays_publication(content):
    state = _game(content)
    state.date = GameDate(year=1870, term=Term.WINTER)
    p = state.player
    p.discipline_id, p.position, p.prestige = "chemistry", Position.ORDINARIUS, 100.0
    careers._offer_player(state, content, p, "BASF")
    d = next(d for d in state.pending_decisions if d.kind == careers.CONTRACT_OFFER)
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id="sign"))
    assert p.contract_firm == "BASF" and p.contract_until == 1870 + content.careers.contracts["years"]
    share = content.careers.contracts["share"]
    assert careers.research_factor(content, p, "chemistry") == pytest.approx(1 - share)
    assert careers.contract_income(content, p) == content.careers.contracts["money"]


# --- schools ------------------------------------------------------------------------------------


def test_a_big_npc_school_gets_a_name(content):
    state = _game(content)
    root = _person(state, content, uni="leipzig", discipline="chemistry")
    for i in range(6):
        s = _person(state, content, uni="leipzig", discipline="chemistry", position=Position.PRIVATDOZENT, age=35)
        s.advisor_ids = [root.id]
        s.doctorate_term = state.date.index
        for _ in range(2):
            g = _person(state, content, uni="jena", discipline="chemistry", position=Position.PRIVATDOZENT, age=30)
            g.advisor_ids = [s.id]
            g.doctorate_term = state.date.index
    careers.name_schools(state, content)
    assert state.schools.get(root.id) == "the Leipzig school"


# --- the background tier and caches ------------------------------------------------------------


def test_background_characters_work_once_a_year_and_are_paid_for_the_year(content):
    state = _game(content)
    bg = background_ids(state, content)
    assert state.player_character_id not in bg
    assert not any(state.characters[c].university_id == state.player.university_id for c in bg)
    cid = sorted(bg)[0]
    c = state.characters[cid]
    seen = []
    for _ in range(3):
        from doktorvater.engine import turn

        ctx = turn.TermContext(state=state, content=content)
        turn.phase_allocation(ctx)
        seen.append(cid in ctx.budgets)
        if cid in ctx.budgets:
            assert ctx.budgets[cid].terms == 3
        play(state, content, 1)
    assert seen.count(True) == 1


def test_background_choice_survives_a_save(content):
    state = _game(content)
    play(state, content, 4)
    before = sorted(background_ids(state, content))
    again = from_json(to_json(state))
    assert sorted(background_ids(again, content)) == before


def test_relationship_index_matches_a_full_scan(content):
    state = _game(content)
    play(state, content, 6)
    ids = sorted(state.characters)[:40]
    for i, a in enumerate(ids):
        relationships.change(state, a, ids[(i * 7) % len(ids)], 5.0)
    for key in list(state.relationships)[::5]:
        del state.relationships[key]
    for cid in ids:
        brute = sorted((b if a == cid else a, rel.friendship) for k, rel in state.relationships.items()
                       for a, b in [k.split("|")] if cid in (a, b))
        assert [(o, r.friendship) for o, r in state.relations_of(cid)] == brute


def test_children_index_follows_advisor_changes(content):
    state = _game(content)
    p = state.player
    s = _person(state, content, position=Position.STUDENT, age=24)
    assert s not in students_of_any(state, p.id)
    s.advisor_ids = [p.id]
    assert s in students_of_any(state, p.id)
    s.advisor_ids = []
    assert s not in students_of_any(state, p.id)


def test_caches_do_not_change_the_game(content):
    """The same game twice, one with every cache thrown away each term: identical."""
    a, b = _game(content, 3), _game(content, 3)
    for _ in range(24):
        for st in (a, b):
            resolve_all(st, content)
        b._term_cache.clear()
        b._children = None
        b._rel_index.clear()
        b._rel_known.clear()
        b._world = None
        advance_term(a, content)
        advance_term(b, content)
    assert to_json(a) == to_json(b)


def test_views_show_careers(content):
    state = _game(content)
    c = _person(state, content, position=Position.PRIVATDOZENT, age=30)
    careers.take(state, content, c, content.careers.careers["librarian"], "leaves")
    assert person_view(state, content, c.id).career == "Librarian"
    assert player_view(state, content, eager=True).player.career is None


def test_the_player_chooses_a_career_at_the_doctorate(content):
    state = _game(content)
    p = state.player
    careers.after_doctorate(state, content, p)
    d = next(d for d in state.pending_decisions if d.kind == careers.CAREER_CHOICE)
    assert d.options[0].id == "habilitate"
    p.position = Position.PRIVATDOZENT
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id="gymnasium_teacher"))
    assert p.career_id == "gymnasium_teacher" and p.position == Position.NONE
    assert player_view(state, content, eager=True).player.career == "Gymnasium teacher"
