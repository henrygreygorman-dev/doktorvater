"""Playtest notes (December 2026): occupations and colleagues outside the universities, who is asked about which
vacancies, declined posts, the price of answering a call, stress on hover, what interactions brought, open-ended
fieldwork."""

import pytest

from doktorvater.engine import ComeHome, CommandError, StartFieldwork, apply_command, new_game
from doktorvater.engine.commands import QueueInteraction
from doktorvater.engine.characters import generate_character
from doktorvater.engine.model import Position, Vacancy
from doktorvater.engine.systems import appointments as AP
from doktorvater.engine.systems import awareness, fieldwork, interactions, problems, stress, students
from doktorvater.engine.systems.budget import compute_budget
from doktorvater.engine.view import player_view

from .helpers import resolve_all


def _game(content, seed=1):
    state = new_game(content, seed)
    resolve_all(state, content)
    return state


def _person(state, content, uni_id, discipline, position, *, prestige=10.0, age=40):
    c = generate_character(state, content, university=content.universities[uni_id], discipline_id=discipline,
                           position=position, birth_year=state.date.year - age)
    c.prestige = prestige
    state.characters[c.id] = c
    return c


# --- the lineage and colleagues outside the universities -----------------------------------------------------

def test_a_student_who_gives_up_has_an_occupation_on_the_lineage_screen(content):
    state = _game(content)
    p = state.player
    s = _person(state, content, p.university_id, p.discipline_id, Position.STUDENT, age=24)
    s.advisor_ids = [p.id]
    students.leave_academia(state, s, "gives up the doctorate and leaves the university", content=content)
    assert s.occupation is not None and s.position == Position.NONE
    node = next(n for n in player_view(state, content).lineage if n.id == s.id)
    assert node.occupation == s.occupation and node.career is None
    # the same person always gets the same occupation, and nothing else in the game moved
    again = __import__("doktorvater.engine.systems.careers", fromlist=["x"]).pick_occupation(state, content, s)
    assert again == s.occupation


def test_doctors_in_a_career_near_your_field_are_colleagues(content):
    state = _game(content)
    p = state.player  # a mathematician
    near = _person(state, content, "berlin", p.discipline_id, Position.NONE)
    near.doctorate_term, near.career_id, near.university_id = 0, "gymnasium_teacher", None
    far = _person(state, content, "berlin", "chemistry", Position.NONE)
    far.doctorate_term, far.career_id, far.university_id = 0, "gymnasium_teacher", None
    v = player_view(state, content)
    assert near.id in v.characters and v.characters[near.id].career
    assert far.id not in v.characters


# --- declined posts and the price of a call --------------------------------------------------------------------

def _vacancy(state, uni_id, discipline, rank="ordinarius", vid="vx"):
    idx = next(i for i, ch in enumerate(state.universities[uni_id].chairs) if ch.discipline_id == discipline)
    return Vacancy(id=vid, university_id=uni_id, chair_index=idx, discipline_id=discipline, rank=rank,
                   opened_term=state.date.index, candidate_ids=[])


def test_a_department_turned_down_does_not_call_again_for_the_same_post(content):
    state = _game(content)
    c = _person(state, content, "berlin", "mathematics", Position.PRIVATDOZENT, prestige=50)
    vac = _vacancy(state, "heidelberg", "mathematics")
    assert AP._eligible(state, content, c, vac, check_rules=False)
    AP.record_decline(state, c, vac)
    later = _vacancy(state, "heidelberg", "mathematics", vid="vy")  # the chair falls vacant again
    assert not AP._eligible(state, content, c, later, check_rules=False)
    elsewhere = _vacancy(state, "breslau", "mathematics", vid="vz")
    assert AP._eligible(state, content, c, elsewhere, check_rules=False)


@pytest.mark.parametrize("lesser", [True, False])
def test_the_ambitious_mind_refusing_only_a_better_department(content, lesser):
    state = _game(content)
    p = state.player
    p.traits = ["ambitious"]
    p.stress = 0.0
    unis = state.universities
    unis[p.university_id].prestige_by_discipline[p.discipline_id] = 50.0
    unis["heidelberg"].prestige_by_discipline[p.discipline_id] = 30.0 if lesser else 80.0
    vac = _vacancy(state, "heidelberg", p.discipline_id)
    state.vacancies.append(vac)
    state.pending_decisions.clear()
    AP._offer_call(state, content, vac)
    d = next(d for d in state.pending_decisions if d.kind == AP.CALL)
    decline = next(o for o in d.options if o.id == AP.DECLINE)
    assert "won't call you to this post again" in decline.tip
    assert ("stress" in decline.label) is not lesser
    from doktorvater.engine import ResolveDecision
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id=AP.DECLINE))
    assert p.stress == (0.0 if lesser else 10.0)
    assert AP.post_key(vac) in state.declined_posts[p.id]


def test_choices_say_their_stress_on_hover(content):
    state = _game(content)
    p = state.player
    p.traits = ["perfectionist"]
    assert stress.price_label(content, p, "rush") == " (+12 stress)"
    assert stress.price_tip(content, p, "rush") == "Stress +12: against your Perfectionist nature."
    assert stress.price_tip(content, p, "share_result") == "No effect on your stress."
    v = player_view(state, content)
    assert v.player.rush_stress == "Stress +12: against your Perfectionist nature."


# --- what came of an interaction ------------------------------------------------------------------------------

def test_the_next_term_says_what_an_interaction_brought(content):
    state = _game(content)
    p = state.player
    friend = next(c for c in state.living_characters()
                  if c.id != p.id and c.position == Position.ORDINARIUS and c.university_id != p.university_id)
    apply_command(state, content, QueueInteraction(interaction_id="write_to", target_id=friend.id, params={}))
    b = compute_budget(p, content, state.date, has_students=False, office_months=0.0)
    b.months["correspond"] = 5.0  # enough letter-writing this term to finish it
    state.pending_decisions.clear()
    interactions.resolve(state, content, b)
    note = next(d for d in state.pending_decisions if "What came of" in d.prompt)
    assert friend.name in note.prompt and "friendship +" in note.prompt


# --- open-ended fieldwork -------------------------------------------------------------------------------------

def _field(state, content, pid="hi_saxon_charters"):
    p = state.problems[pid]
    p.requires, p.earliest_year = [], None
    awareness.learn(state, state.player, p)
    assert problems.is_open(state, p)
    return p


def test_the_player_stays_in_the_field_while_the_money_lasts(content):
    state = _game(content)
    p = _field(state, content)
    p.difficulty = 1e6  # not done any time soon
    pl = state.player
    tc = fieldwork.term_cost(p)
    pl.money = tc * 2.5
    apply_command(state, content, StartFieldwork(problem_id=p.id))
    assert pl.money == pytest.approx(tc * 1.5)  # a term at a time
    terms = 0
    while fieldwork.in_field(pl, state.date.index) and terms < 10:
        state._work_begun = True  # (the research phase, as in a term)
        fieldwork.term_update(state, content)
        state._work_begun = False
        state.date = state.date.next()
        terms += 1
    assert terms == 2 and pl.money == pytest.approx(tc * 0.5)  # past the usual 1 term, until the money ran out
    assert any("the money has run out" in e.text for e in state.log)


def test_the_stay_ends_when_the_work_is_done_or_the_player_comes_home(content):
    state = _game(content)
    p = _field(state, content)
    pl = state.player
    pl.money = 1e5
    apply_command(state, content, StartFieldwork(problem_id=p.id))
    p.closed = True  # someone answered it
    fieldwork.term_update(state, content)
    assert not fieldwork.in_field(pl, state.date.index)
    assert any("someone else has answered the question" in e.text for e in state.log)
    p.closed = False
    with pytest.raises(CommandError):
        apply_command(state, content, ComeHome())  # not away
    apply_command(state, content, StartFieldwork(problem_id=p.id))
    assert "until the work is done or the money runs out" in player_view(state, content).player.away
    apply_command(state, content, ComeHome())
    assert not fieldwork.in_field(pl, state.date.index) and pl.fieldwork_until is None


# --- hover text for traits, backgrounds and choices; news of friends and rivals --------------------------------

def test_traits_and_backgrounds_say_which_way_they_push(content):
    from doktorvater.engine.glossary import glossary
    g = glossary(content)
    assert "Stress \u2191 when you rush a publication" in g["traits"]["perfectionist"]
    assert "Stress \u2193 when you keep your head down" in g["traits"]["cautious"]
    assert g["backgrounds"]["prodigy"].startswith("Gifts: Insight \u2191\u2191")
    assert "\u2193\u2193" in g["backgrounds"]["prodigy"]  # Forbearance -3
    assert set(g["traits"]) == set(content.traits) and set(g["backgrounds"]) == set(content.backgrounds)


def test_event_choices_show_which_way_they_move_stats_and_friendships(content):
    from doktorvater.engine.systems import events as E
    state = _game(content)
    pl = state.player
    pl.traits = ["cautious"]
    ev = content.events["revolution_1848"]
    ctx = E.Ctx(event=ev, roles={}, data={}, target_id=pl.id)
    tips = {o.id: E._stress_tip(state, content, o, pl, ctx) for o in ev.options}
    assert "Stress +" in tips["liberal"] and "friendship with liberal scholars \u2191" in tips["liberal"]
    assert "friendship with conservative scholars \u2193" in tips["liberal"]
    assert "Sitzfleisch \u2193" in tips["quiet"]


def test_new_friends_and_rivals_are_announced_once(content):
    from doktorvater.engine.systems import relationships as RL
    from doktorvater.engine.turn import prepare_next_term
    state = _game(content)
    p = state.player
    a, b = [c for c in state.living_characters() if c.id != p.id][:2]
    state.pending_decisions.clear()
    prepare_next_term(state, content)  # takes stock silently the first time
    assert not any("Friends and rivals" in d.prompt for d in state.pending_decisions)
    RL.change(state, p.id, a.id, 60.0)
    RL.change(state, p.id, b.id, -40.0)
    state.pending_decisions.clear()
    prepare_next_term(state, content)
    note = next(d for d in state.pending_decisions if "Friends and rivals" in d.prompt)
    assert f"You and {a.name}" in note.prompt and f"{b.name}" in note.prompt and "rival" in note.prompt
    state.pending_decisions.clear()
    RL.change(state, p.id, a.id, -25.0)  # still within the slack: no news
    prepare_next_term(state, content)
    assert not any("Friends and rivals" in d.prompt for d in state.pending_decisions)
    RL.change(state, p.id, a.id, -20.0)
    prepare_next_term(state, content)
    assert any("has cooled" in d.prompt for d in state.pending_decisions)
