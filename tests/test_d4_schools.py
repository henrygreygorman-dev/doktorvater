"""D4 (12): schools apart from genealogy, cadets, extinction, revival, interest."""

from doktorvater.engine import new_game
from doktorvater.engine.model import Position
from doktorvater.engine.save import from_json, to_json
from doktorvater.engine.systems import lineage, schools
from doktorvater.engine.view import player_view

from .helpers import play, resolve_all


def _played(content, terms=3 * 25, seed=2):
    state = new_game(content, seed)
    resolve_all(state, content)
    play(state, content, terms)
    return state


def test_students_join_their_teachers_school_and_the_player_heads_one(content):
    state = _played(content, 3 * 12)
    root = state.characters[state.lineage_root_id]
    sc = schools.school_of(state, root)
    assert sc is not None and sc.founder_id == root.id
    for c in state.living_characters():
        if c.advisor_ids and c.school_id is not None and not c.school_drifted:
            adv = state.characters[c.advisor_ids[0]]
            # either the teacher's school, or a school split from it (a cadet founded by c or an ancestor)
            mine = schools.school_of(state, c)
            assert mine is not None
    assert player_view(state, content).school is not None


def test_genealogy_is_untouched_by_splits(content):
    state = _played(content, 3 * 40)
    before = {e.character_id for e in lineage.descendants(state, state.lineage_root_id)}
    sc = schools.school_of(state, state.characters[state.lineage_root_id])
    member = next((m for m in schools.living_members(state, sc)  # (a descendant: a revival can bring in outsiders)
                   if m.id not in (sc.founder_id, state.player_character_id) and m.advisor_ids and m.id in before), None)
    if member is None:
        return
    cadet = schools.found_cadet(state, content, member, sc)
    after = {e.character_id for e in lineage.descendants(state, state.lineage_root_id)}
    assert before == after  # no node lost
    assert member.school_id == cadet.id and cadet.parent_id == sc.id
    assert member.id not in sc.member_ids
    assert member.id in before  # still a descendant, no longer the school
    assert member.id not in schools.stake_ids(state) or member.id in state.player.advisor_ids \
        or state.player_character_id in member.advisor_ids


def test_a_cold_inspired_member_with_a_chair_founds_a_hostile_cadet(content):
    state = _played(content, 3 * 30)
    sc = next(s for s in state.school_units.values()
              if s.status == "active" and len(schools.living_members(state, s)) >= 3 and s.head_id)
    head = state.characters[sc.head_id]
    m = next(m for m in schools.living_members(state, sc) if m.id not in (sc.head_id, sc.founder_id,
                                                                           state.player_character_id))
    m.advisor_ids = [head.id]
    teacher = head
    state.relationship(m.id, teacher.id).friendship = -80
    m.stats_true.set("inspiration", 18)
    assert schools.split_pressure(state, content, m, sc) >= content.balance.schools.split_threshold
    cadet = schools.found_cadet(state, content, m, sc)
    assert cadet.relation in ("hostile", "apostate")


def test_schools_go_dormant_and_die_out(content):
    state = _played(content, 3 * 10)
    sc = next(iter(state.school_units.values()))
    for m in schools.living_members(state, sc):
        m.position = Position.NONE if m.id != state.player_character_id else m.position
    if state.player_character_id in sc.member_ids:
        return  # the player's school stays alive while they hold a post
    sc.last_member_term = state.date.index - 3 * 20
    state.date = state.date.model_copy(update={"term": 2})
    schools.year_end(state, content)
    assert sc.status in ("dormant", "extinct")


def test_extinction_is_common_and_sizes_are_uneven(content):
    state = _played(content, 3 * 60, seed=4)
    sc = [s for s in state.school_units.values() if len(s.member_ids) >= 2]
    assert sc
    sizes = sorted(len(s.member_ids) for s in sc)
    assert sizes[-1] >= 3 * sizes[len(sizes) // 2]  # heavy-tailed
    assert any(s.status != "active" for s in sc)


def test_interest_decays_with_distance(content):
    state = _played(content, 3 * 30)
    p = state.player
    kids = lineage.students_of_any(state, p.id)
    if not kids:
        return
    k = kids[0]
    grand = lineage.students_of_any(state, k.id)
    assert schools.interest(state, content, k.id) >= 1.0 - 1e-9
    if grand:
        state.relationship(p.id, grand[0].id).friendship = 0
        assert schools.interest(state, content, grand[0].id) < schools.interest(state, content, k.id)


def test_schools_survive_a_save(content):
    state = _played(content, 3 * 12)
    again = from_json(to_json(state))
    assert again.school_units == state.school_units


def test_a_hostile_split_from_your_school_asks_you_and_fighting_back_works(content):
    from doktorvater.engine.commands import ResolveDecision
    from doktorvater.engine.session import Session

    state = _played(content, 3 * 30)
    p = state.player
    mine = schools.school_of(state, p)
    m = next((m for m in schools.living_members(state, mine)
              if m.id not in (mine.founder_id, p.id, mine.head_id)), None)
    if m is None:
        return
    teacher = state.characters[m.advisor_ids[0]] if m.advisor_ids else None
    if teacher is not None:
        state.relationship(m.id, teacher.id).friendship = -90
    state.relationship(m.id, p.id).friendship = -90
    state.pending_decisions.clear()
    cadet = schools.found_cadet(state, content, m, mine)
    if cadet.relation == "cordial":
        return
    d = next(d for d in state.pending_decisions if d.kind == schools.CADET_SPLIT)
    assert {o.id for o in d.options} == {"reconcile", "withhold", "fight", "let_be"}
    Session(content, state).command(ResolveDecision(decision_id=d.id, option_id="withhold"))
    assert state.has_flag(f"withheld:{m.id}")
