"""M11 (docs/10): breadth. Emerging disciplines, more programs, fieldwork and archives, bookmark starts,
and the content validator."""

import json

import pytest

from doktorvater import bookmarks
from doktorvater.engine import ChooseProblem, CommandError, StartFieldwork, apply_command, new_game
from doktorvater.engine.content import Bookmark
from doktorvater.engine.model import EventHook, Position
from doktorvater.engine.save import to_json
from doktorvater.engine.systems import awareness, disciplines, events, fieldwork, problems, relationships, research
from doktorvater.engine.systems.budget import compute_budget
from doktorvater.engine.turn import advance_term
from doktorvater.engine.view import player_view
from doktorvater.tools import content as content_tool

from .helpers import resolve_all


def _game(content, seed=1):
    state = new_game(content, seed)
    resolve_all(state, content)
    return state


def _open_field_problem(state, content, pid="hi_saxon_charters"):
    """A fieldwork problem made open now and known to the player."""
    p = state.problems[pid]
    p.requires = []
    p.earliest_year = None
    awareness.learn(state, state.player, p)
    assert problems.is_open(state, p)
    return p


# --- content ---------------------------------------------------------------------------------------------------

def test_content_validator_finds_nothing_wrong(content):
    rep = content_tool.check(content)
    assert rep.errors == []
    assert rep.warnings == []


def test_every_discipline_has_four_programs_and_the_new_fields_exist(content):
    for d in ("history", "physiology", "physical_chemistry", "psychology"):
        assert d in content.disciplines
    for d in content.disciplines:
        assert sum(1 for p in content.programs.values() if d in p.discipline_ids) >= 4, d


def test_tree_printer_prints_a_program(content):
    text = "\n".join(content_tool.tree(content, content.programs["egyptology"]))
    assert "The decipherment of the hieroglyphs" in text
    assert "expedition in egypt, 9 terms" in text


# --- emerging disciplines ---------------------------------------------------------------------------------------

def test_emerging_disciplines_wait_and_their_problems_are_closed(content):
    state = _game(content)
    assert set(state.pending_disciplines) == {"physiology", "physical_chemistry", "psychology"}
    psych = [p for p in state.problems.values() if p.discipline_id == "psychology"]
    assert psych and not any(problems.is_open(state, p) for p in psych)
    # early problems of their programs are tagged with a parent, and can be worked on before the field exists
    assert state.problems["pp_weber_law"].discipline_id == "physiology"
    assert "physiology" not in disciplines.active(state, content)


def test_emergence_funds_a_first_chair_and_moves_people(content):
    state = _game(content)
    physicist = next(c for c in state.living_in(Position.PRIVATDOZENT, Position.EXTRAORDINARIUS, Position.ORDINARIUS)
                     if c.discipline_id == "physics" and c.id != state.player_character_id)
    physicist.position = Position.PRIVATDOZENT  # chair holders keep their chairs; the young move
    p = state.problems["nm_animal_electricity"]
    p.closed = True
    from doktorvater.engine.model import Authorship, Finding
    f = Finding(id="f_test", problem_id=p.id, program_id=p.program_id, type="result",
                authors=[Authorship(character_id=physicist.id, credit_share=1.0)], completed_term=0, published_term=0,
                sound_true=True, importance_true=5.0, confidence_logodds=0.0, importance_estimate=5.0)
    state.findings[f.id] = f
    chairs_before = sum(1 for ch in state.universities["berlin"].chairs if ch.discipline_id == "physiology")
    disciplines.emerge(state, content, "physiology")
    assert "physiology" not in state.pending_disciplines and state.emerged["physiology"] == state.date.year
    assert sum(1 for ch in state.universities["berlin"].chairs if ch.discipline_id == "physiology") == chairs_before + 1
    assert physicist.discipline_id == "physiology"  # all their published work lies in the new field
    assert "physiology" in disciplines.active(state, content)


def test_emergence_happens_at_the_end_of_the_window_without_the_trigger(content):
    state = _game(content)
    em = content.disciplines["psychology"].emerges
    state.date = state.date.model_copy(update={"year": em.window[0]})
    disciplines.year_end(state, content)
    assert "psychology" in state.pending_disciplines  # (no findings yet: the trigger isn't met)
    state.date = state.date.model_copy(update={"year": em.window[1]})
    disciplines.year_end(state, content)
    assert "psychology" in state.emerged


# --- fieldwork --------------------------------------------------------------------------------------------------

def test_fieldwork_problems_make_no_progress_at_home(content):
    state = _game(content)
    p = _open_field_problem(state, content)
    pl = state.player
    assert research.expected_progress_per_month(state, content, pl, p) == 0.0
    assert research.expected_progress_per_month(state, content, pl, p, planning=True) > 0.0
    v = player_view(state, content)
    assert v.problems[p.id].fieldwork.startswith("an archive trip")
    assert v.problems[p.id].fieldwork_blocked is None


def test_setting_out_costs_money_and_leave_and_takes_the_player_away(content):
    state = _game(content)
    p = _open_field_problem(state, content)
    pl = state.player
    pl.money = 1000.0
    pl.favor = 0.0
    resp = pl.stats_true.respectability
    apply_command(state, content, StartFieldwork(problem_id=p.id))
    assert pl.money == pytest.approx(1000.0 - fieldwork.term_cost(p))  # the first term
    assert pl.stats_true.respectability < resp  # no favor for leave: the faculty grumbles
    assert fieldwork.in_field(pl, state.date.index) and pl.current_problem_id == p.id
    assert research.expected_progress_per_month(state, content, pl, p) > 0.0
    b = compute_budget(pl, content, state.date, has_students=False, office_months=0.0)
    assert b.months.get("teaching", 0.0) == 0.0
    v = player_view(state, content)
    assert v.player.away and v.player.away_problem_id == p.id
    with pytest.raises(CommandError):
        apply_command(state, content, ChooseProblem(problem_id=None))
    with pytest.raises(CommandError):
        apply_command(state, content, StartFieldwork(problem_id=p.id))  # already away


def test_fieldwork_refuses_without_money_and_npcs_stay_while_theirs_lasts(content):
    state = _game(content)
    p = _open_field_problem(state, content)
    pl = state.player
    pl.money = 0.0
    with pytest.raises(CommandError):
        apply_command(state, content, StartFieldwork(problem_id=p.id))
    npc = next(c for c in state.living_characters() if c.position == Position.ORDINARIUS and c.id != pl.id)
    npc.money = 3.5 * fieldwork.term_cost(p)
    awareness.learn(state, npc, p)
    erudition = npc.stats_true.erudition
    fieldwork.start(state, content, npc, p)
    p.difficulty = 1e6
    for k in range(3):
        assert fieldwork.in_field(npc, state.date.index) or not npc.alive, k
        state._work_begun = True
        fieldwork.term_update(state, content)
        state._work_begun = False
        state.date = state.date.next()
    if not npc.alive:
        pytest.skip("the archive trip killed them (rare)")
    assert not fieldwork.in_field(npc, state.date.index) and npc.fieldwork_until is None
    assert npc.stats_true.erudition > erudition
    assert any(e.kind == "fieldwork" and "comes home" in e.text for e in state.log)


def test_fieldwork_events_are_filtered_by_kind_and_place(content):
    state = _game(content)
    pl = state.player
    fever = content.events["field_fever"]
    sure = fever.model_copy(update={"trigger": fever.trigger.model_copy(update={"chance": 1.0})})
    data = {"kind": "archive", "place": "paris", "place_name": "Paris", "problem": "X"}
    c2 = content.model_copy(update={"events": {**content.events, "field_fever": sure}})
    pl.fieldwork_until = state.date.index  # (nothing happens on the way to someone at home)
    state.event_hooks.append(EventHook(kind="fieldwork", roles={"traveller": pl.id}, data=data))
    events.run_events(state, c2)
    assert "field_fever" not in state.event_history  # a fever is for digs and expeditions
    state.event_hooks.append(EventHook(kind="fieldwork", roles={"traveller": pl.id}, data={**data, "kind": "dig"}))
    events.run_events(state, c2)
    assert "field_fever" in state.event_history


# --- bookmarks --------------------------------------------------------------------------------------------------

def test_bookmarks_and_first_year_starts_swap_the_founder(content):
    years = [b.year for b in content.scenario.bookmarks]
    assert len(years) == 9 and years == sorted(years)  # the start screen lists them in order
    state = new_game(content, 3, "berlin_1810")
    p = state.player
    assert (p.university_id, p.discipline_id, p.position) == ("berlin", "philology", Position.ORDINARIUS)
    assert any(ch.holder_id == p.id for ch in state.universities["berlin"].chairs)
    assert state.bookmark_id == "berlin_1810"
    with pytest.raises(ValueError):
        new_game(content, 3, "leipzig_1879")
    # no bookmark: the classic start
    assert new_game(content, 3).player.name == content.scenario.founder.name


def test_a_later_start_seats_the_founder_with_a_backstory_and_is_deterministic(content, tmp_path):
    bm = content.scenario.bookmark("giessen_1824").model_copy(update={"id": "giessen_test", "year": 1813})
    world = bookmarks.prerun(content, bm)
    assert world.date.year == 1813 and world.game_over is None
    from doktorvater.engine.save import from_json
    from doktorvater.engine.setup import seat_founder
    text = to_json(world)
    a = seat_founder(from_json(text), content, bm, 7)
    b = seat_founder(from_json(text), content, bm, 7)
    assert to_json(a) == to_json(b)
    p = a.player
    assert p.name == bm.founder.name and a.lineage_root_id == p.id and a.player_history == [p.id]
    assert a.bookmark_id == "giessen_test" and a.seed == 7
    adv = a.characters[p.advisor_ids[0]]
    assert adv.position == Position.EMERITUS and adv.name == bm.advisor_name
    fs = [relationships.friendship(a, p.id, cid) for cid in a.characters if cid not in (p.id, adv.id)]
    assert max(fs) >= 40 and min(fs) <= -40  # a friend and a rival
    assert [d.kind for d in a.pending_decisions] == ["choose_problem"]
    assert a.ledger == [] and a.knowledge  # nothing of the pre-run's player, and the founder knows colleagues
    resolve_all(a, content)
    advance_term(a, content)  # and the game goes on


def test_start_caches_the_world_and_the_founder_can_start_a_field(content, tmp_path, monkeypatch):
    calls = []
    real = bookmarks.prerun

    def counting(c, bm):
        calls.append(bm.id)
        return real(c, bm.model_copy(update={"year": 1812}))

    monkeypatch.setattr(bookmarks, "prerun", counting)
    monkeypatch.setattr(bookmarks, "_memory", {})
    s1 = bookmarks.start(content, 1, "berlin_1834", cache_dir=tmp_path)
    monkeypatch.setattr(bookmarks, "_memory", {})
    s2 = bookmarks.start(content, 1, "berlin_1834", cache_dir=tmp_path)
    assert calls == ["berlin_1834"]  # the second came from the disk cache
    assert to_json(s1) == to_json(s2)
    assert s1.player.discipline_id == "history"


def test_web_bridge_lists_bookmarks(content):
    from doktorvater.web.bridge import WebGame

    g = WebGame(content)
    marks = json.loads(g.bookmarks())
    assert [m["id"] for m in marks][0] == "goettingen_1810"
    assert [m["prerun"] for m in marks] == [m["year"] > 1810 for m in marks]
    v = json.loads(g.new(5, "berlin_1810"))
    assert v["player"]["discipline_id"] == "philology"


def test_leipzig_1879_starts_a_psychologist_in_a_field_that_exists(content, monkeypatch):
    """The founder starts the field if it hasn't emerged yet (a short pre-run keeps the test quick)."""
    real = bookmarks.prerun
    monkeypatch.setattr(bookmarks, "prerun", lambda c, bm: real(c, bm.model_copy(update={"year": 1812})))
    monkeypatch.setattr(bookmarks, "_memory", {})
    s = bookmarks.start(content, 2, "leipzig_1879")
    assert s.player.discipline_id == "psychology" and "psychology" in s.emerged
    assert any(ch.holder_id == s.player_character_id and ch.discipline_id == "psychology"
               for ch in s.universities["leipzig"].chairs)


@pytest.mark.parametrize("bookmark_id, discipline", [
    ("berlin_1818", "philosophy"), ("jena_1865", "natural_history"), ("strasbourg_1872", "political_economy")])
def test_the_newer_fields_have_a_start(content, bookmark_id, discipline):
    """The founder holds a chair in the field, knows problems to work on, and the game goes on (a short pre-run,
    with the bookmark's university opened if it is founded later)."""
    from doktorvater.engine.setup import build_university, seat_founder

    bm = content.scenario.bookmark(bookmark_id)
    world = bookmarks.prerun(content, bm.model_copy(update={"year": 1812}))
    uid = bm.founder.university_id
    if uid not in world.universities:
        world.universities[uid] = build_university(content, content.universities[uid], bm.year)
    s = seat_founder(world, content, bm, 5)
    p = s.player
    assert (p.name, p.discipline_id, p.university_id) == (bm.founder.name, discipline, uid)
    assert sum(ch.holder_id == p.id and ch.discipline_id == discipline for ch in s.universities[uid].chairs) == 1
    assert any(s.problems[x].discipline_id == discipline for x in p.known_problem_ids)
    for _ in range(3):
        resolve_all(s, content)
        advance_term(s, content)
    assert s.game_over is None


def test_natural_history_can_start_in_the_first_year(content):
    """No pre-run: the founder holds Heidelberg's own chair and has named problems of the field to work on."""
    s = bookmarks.start(content, 4, "heidelberg_1810")
    p = s.player
    assert s.date.year == 1810 and (p.university_id, p.discipline_id) == ("heidelberg", "natural_history")
    assert sum(ch.discipline_id == "natural_history" for ch in s.universities["heidelberg"].chairs) == 1
    assert any(ch.holder_id == p.id and ch.discipline_id == "natural_history" for ch in s.universities["heidelberg"].chairs)
    assert any(s.problems[x].discipline_id == "natural_history" and not s.problems[x].minor for x in p.known_problem_ids)
    for _ in range(3):
        resolve_all(s, content)
        advance_term(s, content)
    assert s.game_over is None


def test_every_start_is_at_a_university_open_by_then(content):
    for b in content.scenario.bookmarks:
        u = content.universities[(b.founder or content.scenario.founder).university_id]
        assert u.founded is None or u.founded <= b.year, b.id
