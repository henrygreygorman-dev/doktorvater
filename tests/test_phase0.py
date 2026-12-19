"""Phase 0 (docs/10): appointment prompts that matter, lazy views, career_arc, the squeeze, grouped omissions,
epigraphs."""

import json

import pytest

from doktorvater.engine import load_content, new_game
from doktorvater.engine.characters import generate_character
from doktorvater.engine.model import ActionType, GameOver, Position
from doktorvater.engine.save import to_json
from doktorvater.engine.session import Session
from doktorvater.engine.systems import appointments as AP
from doktorvater.engine.systems import lifecycle, relationships, succession, testing
from doktorvater.engine.systems.events import add_ledger
from doktorvater.engine.view import player_view
from doktorvater.sim.policies import POLICIES, CareerArc, _with_floor
from doktorvater.sim.runner import Trace, play_game, summarize
from doktorvater.web.bridge import WebGame

A = ActionType


@pytest.fixture(scope="module")
def quiet():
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
    c.registered_religion, c.origin = "protestant", "german"  # no formal bar or prejudice: these tests are about stakes
    state.characters[c.id] = c
    return c


def _vacate(state, content, uni_id, discipline):
    chairs = state.universities[uni_id].chairs
    idx = next(i for i, ch in enumerate(chairs) if ch.discipline_id == discipline and ch.holder_id is not None)
    lifecycle.die(state, content, state.characters[chairs[idx].holder_id])
    return idx


def _lobbying_prompts(state):
    return [d for d in state.pending_decisions if d.kind == AP.APPOINTMENT]


def _open(state, content):
    state.pending_decisions.clear()
    AP.open_vacancies(state, content)
    return _lobbying_prompts(state)


# --- 0.1 appointment prompts -------------------------------------------------------------------------


def _no_offices(state):
    for a in state.academies.values():
        if state.player.id in a.member_ids:
            a.member_ids.remove(state.player.id)


def test_a_far_field_at_your_own_university_does_not_ask_you(quiet):
    state = new_game(quiet, 1)  # the founder: ordinarius of mathematics at Göttingen
    _no_offices(state)  # an academician would be expected to have a view
    _vacate(state, quiet, "goettingen", "chemistry")
    assert _open(state, quiet) == []


def test_your_own_field_at_your_own_university_asks_you(quiet):
    state = new_game(quiet, 1)
    _vacate(state, quiet, "goettingen", "physics")  # adjacency to mathematics 0.8 in 1810
    assert len(_open(state, quiet)) == 1


def test_a_distant_member_of_the_lineage_elsewhere_does_not_ask_you(quiet):
    state = new_game(quiet, 1)
    p = state.player
    student = _person(state, quiet, "berlin", "chemistry", Position.PRIVATDOZENT, prestige=30)
    student.advisor_ids = [p.id]
    grand = _person(state, quiet, "berlin", "chemistry", Position.PRIVATDOZENT, prestige=30)
    grand.advisor_ids = [student.id]  # in the lineage, but the player never advised them
    student.position = Position.NONE  # only the grand-student is a candidate
    student.doctorate_term = None
    _vacate(state, quiet, "heidelberg", "chemistry")
    prompts = _open(state, quiet)
    vac = next(v for v in state.vacancies if v.university_id == "heidelberg")
    assert grand.id in vac.candidate_ids
    assert prompts == [] and not vac.prompted


@pytest.mark.parametrize("how", ["own_student", "advised", "friend", "rival"])
def test_someone_close_elsewhere_asks_you(quiet, how):
    state = new_game(quiet, 1)
    p = state.player
    c = _person(state, quiet, "berlin", "mathematics", Position.PRIVATDOZENT, prestige=30)
    if how == "own_student":
        c.advisor_ids = [p.id]
    elif how == "advised":
        c.months_advised_by_player = 2.0
    else:
        relationships.change(state, p.id, c.id, 60.0 if how == "friend" else -60.0)
    _vacate(state, quiet, "heidelberg", "mathematics")
    prompts = _open(state, quiet)
    assert len(prompts) == 1
    assert any(o.id.endswith(c.id) for o in prompts[0].options)


def test_even_an_academician_is_not_asked_about_a_far_field_at_home(quiet):
    state = new_game(quiet, 1)
    state.academies["goettingen_society"].member_ids.append(state.player.id)
    _vacate(state, quiet, "goettingen", "chemistry")  # mathematics and chemistry: 0.1
    assert _open(state, quiet) == []


def _a_finding(state, content, author, discipline, importance):
    from doktorvater.engine.systems import research as R
    prob = next(x for x in state.problems.values() if x.discipline_id == discipline and not x.requires and not x.closed)
    prob.progress_true[author.id] = prob.difficulty
    f = R.create_finding(state, content, author, prob)
    R.publish(state, content, f)
    f.importance_estimate = importance
    return f


def test_another_university_asks_only_in_your_field_or_where_you_have_done_real_work(quiet):
    state = new_game(quiet, 1)
    p = state.player
    c = _person(state, quiet, "berlin", "chemistry", Position.PRIVATDOZENT, prestige=30)
    c.advisor_ids = [p.id]  # your own student, but in chemistry
    _vacate(state, quiet, "heidelberg", "chemistry")
    assert _open(state, quiet) == []
    vac = next(v for v in state.vacancies if v.university_id == "heidelberg")
    assert not AP.has_a_say(state, quiet, vac)
    _a_finding(state, quiet, p, "chemistry", quiet.balance.appointments.prompt_contribution + 1)
    assert AP.has_a_say(state, quiet, vac)  # real chemical work: now your view counts
    state.vacancies.clear()
    assert len(_open(state, quiet)) == 1


def test_appointments_nobody_asked_about_go_into_one_digest_line(quiet):
    state = new_game(quiet, 1)
    _vacate(state, quiet, "heidelberg", "chemistry")
    _vacate(state, quiet, "leipzig", "philology")
    assert _open(state, quiet) == []
    before = len(state.log)
    state.date = state.date.next()
    AP.log_digest(state, AP.resolve_vacancies(state, quiet))
    new = [e for e in state.log[before:] if e.kind == "appointment"]
    assert len(new) == 1 and new[0].text.startswith("Appointments: ")
    assert "Heidelberg" in new[0].text and "Leipzig" in new[0].text
    assert len(new[0].character_ids) == 2
    assert len(state.appointment_record) == 2  # the simulator counts these, not log lines


# --- 0.2 lazy views ----------------------------------------------------------------------------------


def test_a_lazy_view_serializes_exactly_like_an_eager_one(content):
    state = new_game(content, 3)
    Session(content, state).advance(6)
    lazy = player_view(state, content).model_dump(mode="json")
    eager = player_view(state, content, eager=True).model_dump(mode="json")
    assert json.dumps(lazy, sort_keys=True) == json.dumps(eager, sort_keys=True)


def test_held_findings_are_the_players_own_unpublished_work(content):
    state = new_game(content, 3)
    v = player_view(state, content)
    held = [f for f in v.findings.values() if f.held and v.player.id in f.authors]
    assert [f.id for f in v.held_findings] == [f.id for f in held]


def test_lazy_and_eager_views_make_the_same_decisions_over_fifty_years(content, monkeypatch):
    policy = POLICIES["career_arc"]()
    lazy = play_game(content, 11, policy, max_terms=150)
    original = Session.view

    def eager_view(self, log_tail=200, programs=True):
        return player_view(self._state, self._content, log_tail=log_tail, programs=programs, eager=True)

    monkeypatch.setattr(Session, "view", eager_view)
    eager = play_game(content, 11, policy, max_terms=150)
    monkeypatch.setattr(Session, "view", original)
    assert to_json(lazy) == to_json(eager)


# --- 0.3 career_arc ----------------------------------------------------------------------------------


class _P:
    def __init__(self, age):
        self.age = age


class _V:
    def __init__(self, age):
        self.player = _P(age)


def test_career_arc_shifts_from_bench_to_students():
    pol = CareerArc()
    young, mid, old = (pol.target_allocation(_V(a)) for a in (32, 47.5, 60))
    assert young[A.RESEARCH] == pytest.approx(0.55) and young[A.ADVISE] == pytest.approx(0.15)
    assert old[A.RESEARCH] == pytest.approx(0.25) and old[A.ADVISE] == pytest.approx(0.40)
    assert mid[A.RESEARCH] == pytest.approx(0.40)
    for alloc in (young, mid, old):
        assert sum(alloc.values()) == pytest.approx(1.0)
    assert pol.student_cap(_V(25)) == 0 and pol.student_cap(_V(35)) == 4


def test_the_research_floor_lifts_bench_work_and_keeps_the_total():
    alloc = {a: 0.0 for a in ActionType}
    alloc.update({A.RESEARCH: 0.1, A.READ: 0.05, A.ADVISE: 0.6, A.LECTURE: 0.25})
    out = _with_floor(alloc, 0.3)
    assert out[A.RESEARCH] + out[A.READ] == pytest.approx(0.3)
    assert out[A.RESEARCH] / out[A.READ] == pytest.approx(2.0)
    assert sum(out.values()) == pytest.approx(1.0)
    assert out[A.ADVISE] / out[A.LECTURE] == pytest.approx(0.6 / 0.25)


def test_career_arc_is_the_default_policy_for_reads():
    from doktorvater.sim.__main__ import main
    import inspect

    assert 'default="career_arc"' in inspect.getsource(main)


# --- 0.4 the squeeze -----------------------------------------------------------------------------------


def test_the_squeeze_is_traced_and_summarized(content):
    trace = Trace()
    policy = POLICIES["career_arc"]()
    state = play_game(content, 5, policy, max_terms=60, trace=trace)
    s = summarize(state, content, policy, trace)
    assert s.terms_played == trace.terms > 0
    assert 0 <= s.terms_in_debt <= s.terms_played and 0 <= s.terms_no_heir <= s.terms_played
    assert 0.0 <= s.squeeze_share <= 1.0
    assert s.terms_no_heir > 0  # the founder starts with no students
    assert s.played_published >= s.player_published


# --- 0.5 grouped omissions -----------------------------------------------------------------------------


def test_shared_omissions_are_grouped_and_acts_never_are(content):
    state = new_game(content, 1)
    p = state.player
    kids = []
    for _ in range(3):
        k = _person(state, content, "goettingen", "mathematics", Position.PRIVATDOZENT)
        k.advisor_ids = [p.id]
        kids.append(k)
    for k in kids:
        add_ledger(state, k, "omission", "Kept his head down during the Berlin antisemitism dispute, 1810.", [],
                   source="antisemitism_dispute_1880")
    add_ledger(state, p, "omission", "Did not sign, 1810.", [], source="goettingen_seven")  # alone: not grouped
    for k in kids[:2]:
        add_ledger(state, k, "act", "Lent his name, 1810.", [], source="antisemitism_dispute_1880")
    state.game_over = GameOver(reason="time", term_index=state.date.index)
    r = player_view(state, content).reckoning
    assert len(r.omission_groups) == 1
    g = r.omission_groups[0]
    assert g.year == 1810 and len(g.members) == 3
    assert g.text.startswith("3 members of your lineage kept their heads down")  # the event's own group_text
    entries = [e for n in r.lineage for e in n.ledger]
    assert sum(1 for e in entries if e.group == g.key) == 3
    assert all(e.group is None for e in entries if e.kind == "act" or e.text.startswith("Did not sign"))


# --- 0.6 epigraphs -----------------------------------------------------------------------------------


ENGINE_EPIGRAPHS = {"player_death", "refuted", "rival_attack", "student_leaves", "paradigm_falls",
                    "program_completed"}
PAGE_EPIGRAPHS = {"title", "reckoning"}


def test_every_epigraph_the_game_uses_is_in_content(content):
    assert ENGINE_EPIGRAPHS | PAGE_EPIGRAPHS | {"stress"} <= set(content.epigraphs)
    for e in content.epigraphs.values():
        assert e.german and e.gloss and e.speaker


def test_the_engine_names_only_known_epigraphs(content):
    import pathlib
    import re

    root = pathlib.Path(__file__).resolve().parent.parent / "doktorvater" / "engine"
    used = set()
    for f in root.rglob("*.py"):
        used |= set(re.findall(r'epigraph=\s*"([a-z_]+)"', f.read_text(encoding="utf-8")))
        used |= set(re.findall(r'epigraph = "([a-z_]+)"', f.read_text(encoding="utf-8")))
        used |= set(re.findall(r'"(rival_attack|refuted)" if', f.read_text(encoding="utf-8")))
    assert used and used <= set(content.epigraphs)


def test_a_death_brings_its_epigraph(content):
    state = new_game(content, 1)
    p = state.player
    heir = _person(state, content, "goettingen", "mathematics", Position.PRIVATDOZENT, age=35)
    heir.advisor_ids = [p.id]
    heir.affinity_to_advisor = 90.0
    lifecycle.die(state, content, p)
    state.pending_decisions.clear()
    assert succession.open_succession(state, content, retiring=False)
    d = next(d for d in state.pending_decisions if d.kind == succession.SUCCESSION)
    assert d.epigraph == "player_death"


def test_the_page_gets_the_epigraphs(content):
    meta = json.loads(WebGame(content).meta())
    assert meta["epigraphs"]["title"]["german"].startswith("Habe nun, ach! Philosophie")


# --- a letter in confidence: only with a real connection (after M11) ----------------------------------------------


def _letters(state):
    return [h for h in state.event_hooks if h.kind == "vacancy_candidate"]


def _candidate_elsewhere(state, content):
    c = _person(state, content, "berlin", "mathematics", Position.PRIVATDOZENT, prestige=30)
    c.origin = "german_jewish"
    return c


def test_no_letter_about_a_stranger(quiet):
    state = new_game(quiet, 1)
    c = _candidate_elsewhere(state, quiet)
    _vacate(state, quiet, "heidelberg", "mathematics")
    _open(state, quiet)
    vac = next(v for v in state.vacancies if v.university_id == "heidelberg")
    assert c.id in vac.candidate_ids
    assert AP.letter_connection(state, quiet, c, vac) is None
    assert _letters(state) == []


@pytest.mark.parametrize("how", ["teacher", "friend", "rival", "fellow_student", "department"])
def test_a_letter_comes_only_with_a_connection_and_once_per_candidate(quiet, how, monkeypatch):
    monkeypatch.setattr(AP, "_maybe_open_lobbying", lambda *a: None)  # (a lobbying prompt would replace the letter)
    state = new_game(quiet, 1)
    p = state.player
    d = p.discipline_id
    uni = p.university_id if how == "department" else "berlin"
    c = _person(state, quiet, uni, d, Position.PRIVATDOZENT, prestige=30)
    c.origin = "german_jewish"
    if how == "teacher":
        c.months_advised_by_player = 2.0
    elif how == "friend":
        relationships.change(state, p.id, c.id, 60.0)
    elif how == "rival":
        relationships.change(state, p.id, c.id, -60.0)
    elif how == "fellow_student":
        teacher = _person(state, quiet, "berlin", "physics", Position.EMERITUS, age=80)
        p.advisor_ids = [teacher.id]
        c.advisor_ids = [teacher.id]
    _vacate(state, quiet, "heidelberg", d)
    _vacate(state, quiet, "breslau", d)  # on two lists at once
    state.pending_decisions.clear()
    AP.open_vacancies(state, quiet)
    lists = [v for v in state.vacancies if c.id in v.candidate_ids and not v.prompted]
    assert lists
    assert all(AP.letter_connection(state, quiet, c, v) == how for v in lists)
    letters = [h for h in _letters(state) if h.roles["candidate"] == c.id]
    assert len(letters) == 1 and letters[0].data["connection"] == how  # one, however many lists they are on
    assert "in confidence" not in letters[0].data["asker"] and letters[0].data["asker"].startswith("The faculty at")


def test_the_hiring_department_is_asked_too(quiet):
    state = new_game(quiet, 1)
    p = state.player
    c = _person(state, quiet, "berlin", p.discipline_id, Position.PRIVATDOZENT, prestige=30)
    idx = next(i for i, ch in enumerate(state.universities[p.university_id].chairs)
               if ch.discipline_id != p.discipline_id or ch.holder_id != p.id)
    from doktorvater.engine.model import Vacancy
    vac = Vacancy(id="vx", university_id=p.university_id, chair_index=idx, discipline_id=p.discipline_id,
                  rank="ordinarius", opened_term=state.date.index, candidate_ids=[c.id])
    assert AP.letter_connection(state, quiet, c, vac) == "hiring"


def test_no_letter_when_already_asked_to_lobby(quiet):
    state = new_game(quiet, 1)
    c = _candidate_elsewhere(state, quiet)
    c.months_advised_by_player = 2.0
    c.prestige = 60.0  # well in the running
    _vacate(state, quiet, "heidelberg", "mathematics")
    prompts = _open(state, quiet)
    assert len(prompts) == 1  # asked to lobby for them...
    assert [h for h in _letters(state) if h.roles["candidate"] == c.id] == []  # ...so no letter as well


def test_one_letter_about_a_person_for_each_rank(quiet, monkeypatch):
    monkeypatch.setattr(AP, "_maybe_open_lobbying", lambda *a: None)
    state = new_game(quiet, 1)
    p = state.player
    c = _person(state, quiet, p.university_id, p.discipline_id, Position.PRIVATDOZENT, prestige=30)
    c.origin = "german_jewish"
    _vacate(state, quiet, "heidelberg", p.discipline_id)
    state.pending_decisions.clear()
    AP.open_vacancies(state, quiet)
    hook = next(h for h in _letters(state) if h.roles["candidate"] == c.id)
    ev = quiet.events["frank_opinion"]
    from doktorvater.engine.systems import events as EV
    sure = ev.model_copy(update={"trigger": ev.trigger.model_copy(update={"chance": 1.0})})
    assert EV.try_fire(state, quiet, sure, hook.roles, hook.data)
    vac = next(v for v in state.vacancies if v.id == hook.data["vacancy_id"])
    assert state.has_flag(AP.letter_flag(c.id, vac))  # written: not again for a post of this rank
    state.event_hooks.clear()
    state.vacancies.clear()
    _vacate(state, quiet, "breslau", p.discipline_id)
    AP.open_vacancies(state, quiet)
    assert not any(h.roles["candidate"] == c.id for h in _letters(state)
                   if next(v for v in state.vacancies if v.id == h.data["vacancy_id"]).rank == vac.rank)
