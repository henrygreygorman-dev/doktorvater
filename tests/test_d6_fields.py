"""D6 (12): the new disciplines and their mechanics."""

from doktorvater.engine import new_game
from doktorvater.engine.model import Finding, Authorship, Position
from doktorvater.engine.save import from_json, to_json
from doktorvater.engine.systems import collections, commissions, reception, students
from doktorvater.engine.systems.appointments import technical_call_factor

from .helpers import play, resolve_all

NEW = ("natural_history", "philosophy", "political_economy", "engineering")


def test_each_new_discipline_has_programs_problems_and_a_place(content):
    for d in NEW:
        assert d in content.disciplines
        progs = [p for p in content.programs.values() if d in p.discipline_ids]
        assert len(progs) >= 4, d
        assert any(pr.earliest_year for p in progs for pr in p.problems), d
        assert any(d in u.chairs for u in content.universities.values()), d
        assert content.doubt.verb(d).verb  # its own way of replicating
    challengers = {p.id for p in content.paradigms.values() if p.challenges}
    assert {"descent_with_modification", "uniformitarianism", "neo_kantianism", "marginalism"} <= challengers


def test_philosophy_has_systems(content):
    types = {pr.type for p in content.programs.values() if "philosophy" in p.discipline_ids for pr in p.problems}
    assert "system" in types


def _game(content, seed=4, terms=3):
    state = new_game(content, seed)
    resolve_all(state, content)
    play(state, content, terms)
    return state


def test_a_collection_grows_with_care_and_burns(content):
    state = _game(content)
    uid = next(u for u in sorted(state.universities)
               if any(c.discipline_id == "natural_history" and c.university_id == u for c in state.living_characters()))
    u = state.universities[uid]
    before = collections.level(state, content, uid)
    collections.add_care(state, content, uid, 2.0)
    collections.year_end(state, content)
    assert collections.level(state, content, uid) >= before + 1 or state.tier_counts.get("collection_fires")
    lead = next(c for c in state.living_characters() if c.university_id == uid and c.discipline_id == "natural_history")
    care = u.collection_care
    collections.on_trip_end(state, content, lead, finds=2, windfalls=1)
    assert u.collection_care > care
    u.equipment["collection"] = 6
    s = content.fields.collections
    object.__setattr__(s, "fire_chance", 1.0)
    try:
        collections.year_end(state, content)
    finally:
        object.__setattr__(s, "fire_chance", 0.004)
    assert u.equipment["collection"] == 3


def test_a_specimen_makes_a_reading_sharper(content):
    state = _game(content)
    c = next(c for c in state.living_characters() if c.discipline_id == "natural_history" and c.university_id)
    state.universities[c.university_id].equipment["collection"] = 0
    bare = collections.sigma_factor(state, content, c, "natural_history")
    state.universities[c.university_id].equipment["collection"] = 5
    assert collections.sigma_factor(state, content, c, "natural_history") < bare == 1.0
    assert collections.sigma_factor(state, content, c, "physics") == 1.0


def _system(state, author, sound=True):
    pid = next(p.id for p in state.problems.values() if p.type == "system")
    p = state.problems[pid]
    f = Finding(id="fx", problem_id=pid, program_id=p.program_id, type="system",
                authors=[Authorship(character_id=author.id, credit_share=1.0)], completed_term=state.date.index,
                published_term=state.date.index - 3 * 50, sound_true=sound, importance_true=8.0,
                confidence_logodds=0.0, importance_estimate=7.0)
    state.findings[f.id] = f
    return f


def test_coherence_wins_in_the_long_run(content):
    state = _game(content)
    a = next(c for c in state.living_characters() if c.discipline_id == "philosophy")
    good = _system(state, a, sound=True)
    total = 10
    t_good = reception.target(state, content, good, total)
    good.sound_true = False
    t_bad = reception.target(state, content, good, total)
    assert t_good > t_bad
    good.refuted = True
    assert reception.target(state, content, good, total) < t_bad


def test_reception_moves_and_fashion_is_news(content):
    state = _game(content)
    a = next(c for c in state.living_characters() if c.discipline_id == "philosophy")
    f = _system(state, a)
    f.reception = 0.69
    object.__setattr__(content.fields.reception, "noise", 0.0)
    try:
        for _ in range(10):
            reception.year_end(state, content)
    finally:
        object.__setattr__(content.fields.reception, "noise", 0.04)
    assert f.reception is not None and 0.0 <= f.reception <= 1.0
    assert reception.word(0.8) == "the fashion of the day" and reception.word(0.55, True) == "returning to favor"


def test_a_commission_seat_pays_and_takes_months(content):
    state = _game(content)
    c = next(c for c in state.living_characters() if c.position == Position.ORDINARIUS)
    k = content.fields.commissions.commissions[0]
    state.date = state.date.__class__(year=k.years[0], term=state.date.term)
    commissions.seat(state, content, c, k)
    assert commissions.research_factor(content, c) == 1.0 - content.fields.commissions.share
    money = c.money
    commissions.year_end(state, content)
    assert c.money == money + k.money
    c.commission_until = state.date.year - 1
    commissions.year_end(state, content)
    assert c.commission_id is None


def test_no_doctorates_at_a_technische_hochschule_before_1899(content):
    state = _game(content)
    prof = next(c for c in state.living_characters() if c.position == Position.ORDINARIUS)
    prof.university_id = "karlsruhe_th"
    assert not students.can_take_student(state, content, prof)
    state.date = state.date.__class__(year=1900, term=state.date.term)
    assert technical_call_factor(state, content, prof, "berlin") == 1.0
    state.date = state.date.__class__(year=1850, term=state.date.term)
    assert technical_call_factor(state, content, prof, "berlin") < 1.0


def test_d6_state_survives_a_save(content):
    state = _game(content)
    state.universities[sorted(state.universities)[0]].collection_care = 0.5
    again = from_json(to_json(state))
    assert again.universities == state.universities
