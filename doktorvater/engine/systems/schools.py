"""Schools: genealogy, cadets and extinction (12, D4).

**Genealogy** is the permanent tree of who advised whom (``advisor_ids``); it never changes and feeds the Reckoning,
the ledger and the tallies. A **school** is a live political unit: a founder, a head, members, its programs and a
cohesion. A doctoral student joins their advisor's school (an advisor without one founds it). A member who has
drifted from it (a cold relationship with their teacher, another program, another politics, the other side of a
paradigm) and who has students of their own or a chair may found a **cadet school**: cordial, hostile, or, with a
public renunciation, apostate. A hostile cadet doubts the parent's core results (D3), which is where the Oedipal
attacks come from. Cohesion falls with size and with generational distance from the head, so big schools branch;
paradigm shifts split them by who converts. A school with no member in a post and no students is **dormant**, and
**extinct** after fifteen years without a new doctoral member; rarely, a later scholar rediscovers an extinct
founder's work and **revives** it.

**Interest** replaces "same lineage" for what the player is asked about: the player's school (a set lookup), plus
their direct students and teacher, decaying with generational distance, plus friends and rivals.
"""

from __future__ import annotations

from ..content import Content
from ..decisions import register_resolver
from ..model import Character, GameState, Position, School
from .lineage import students_of_any
from .relationships import change as change_friendship
from .relationships import friendship

WORKING = (Position.PRIVATDOZENT, Position.EXTRAORDINARIUS, Position.ORDINARIUS)
POSTED = (Position.PRIVATDOZENT, Position.EXTRAORDINARIUS, Position.ORDINARIUS, Position.EMERITUS)


def school_of(state: GameState, c: Character | None) -> School | None:
    return state.school_units.get(c.school_id or "") if c is not None else None


def found(state: GameState, content: Content, founder: Character, parent: School | None = None,
          relation: str = "main") -> School:
    sid = state.new_id("s")
    sc = School(id=sid, founder_id=founder.id, head_id=founder.id, parent_id=parent.id if parent else None,
                relation=relation, discipline_id=founder.discipline_id, member_ids=[founder.id],  # type: ignore[arg-type]
                founded_term=state.date.index, last_member_term=state.date.index)
    state.school_units[sid] = sc
    founder.school_id = sid
    return sc


def join(state: GameState, content: Content, c: Character, sc: School) -> None:
    old = school_of(state, c)
    if old is not None and old.id != sc.id and c.id in old.member_ids:
        old.member_ids.remove(c.id)
    c.school_id = sc.id
    if c.id not in sc.member_ids:
        sc.member_ids.append(c.id)
    sc.last_member_term = state.date.index
    if sc.status != "active":
        sc.status = "active"
        sc.dormant_since = None


def living_members(state: GameState, sc: School) -> list[Character]:
    return [state.characters[m] for m in sc.member_ids if m in state.characters and state.characters[m].alive]


def name(state: GameState, content: Content, sc: School) -> str:
    if sc.name:
        return sc.name
    f = state.characters.get(sc.founder_id)
    return f"the school of {f.name}" if f else "a school"


# --- membership ---------------------------------------------------------------------------------------------------


def assign(state: GameState, content: Content) -> None:
    """New doctoral students join their advisor's school; an advisor without one founds it. Incremental: only those
    without a school (and not drifted) are looked at."""
    for c in state.living_characters():
        if c.school_id is not None or c.school_drifted or not c.advisor_ids:
            continue
        adv = state.characters.get(c.advisor_ids[0])
        if adv is None:
            continue
        sc = school_of(state, adv)
        if sc is None or sc.status == "extinct":
            sc = found(state, content, adv)
        join(state, content, c, sc)


def ensure_player_school(state: GameState, content: Content) -> None:
    """The founder of the player's lineage heads a school of their own (the player's heirs belong to it)."""
    root = state.characters.get(state.lineage_root_id)
    if root is not None and root.school_id is None:
        found(state, content, root)


def stake_ids(state: GameState) -> set[str]:
    """The stake test (D4.5), a set lookup: the player's direct students and teacher, wherever they went, and the
    members of the player's school within two steps (grand-students, fellow students). Interest decays with
    distance; beyond that only friends and rivals count, and those are tested separately."""
    p = state.player
    out = {p.id}
    out.update(s.id for s in students_of_any(state, p.id))
    out.update(p.advisor_ids)
    near: set[str] = set()
    for s in students_of_any(state, p.id):
        near.update(g.id for g in students_of_any(state, s.id))
    for a in p.advisor_ids:
        near.update(s.id for s in students_of_any(state, a))
    sc = school_of(state, p)
    if sc is not None:
        members = set(sc.member_ids)
        out.update(near & members)
    return out


def interest(state: GameState, content: Content, cid: str) -> float:
    """How much someone matters to the player, 0..1: teacher and students most, grand-students less, school members
    a little, decaying with generational distance; friends and rivals by the strength of the feeling."""
    p = state.player
    if cid == p.id:
        return 1.0
    c = state.characters.get(cid)
    if c is None:
        return 0.0
    out = 0.0
    if cid in p.advisor_ids or p.id in c.advisor_ids:
        out = 1.0
    elif any(p.id in (state.characters[a].advisor_ids if a in state.characters else []) for a in c.advisor_ids):
        out = 0.5
    elif c.school_id is not None and c.school_id == p.school_id:
        out = 0.3
    fr = abs(friendship(state, p.id, cid))
    return min(1.0, out + 0.5 * fr / 100.0)


# --- the year -------------------------------------------------------------------------------------------------------


def _generation(state: GameState, c: Character, head_id: str, limit: int = 6) -> int:
    """Generations from the head down to ``c`` along advisors (limit if not found)."""
    frontier, seen = [c.id], set()
    for g in range(limit):
        if head_id in frontier:
            return g
        nxt = []
        for x in frontier:
            if x in seen or x not in state.characters:
                continue
            seen.add(x)
            nxt.extend(state.characters[x].advisor_ids)
        frontier = nxt
        if not frontier:
            break
    return limit


def _programs(state: GameState, sc: School) -> set[str]:
    out = set()
    for m in living_members(state, sc):
        p = state.problems.get(m.current_problem_id or "")
        if p is not None:
            out.add(p.program_id)
    return out


def _head(state: GameState, sc: School) -> str | None:
    f = state.characters.get(sc.founder_id)
    if f is not None and f.alive and f.position in WORKING:
        return f.id
    living = [m for m in living_members(state, sc) if m.position in WORKING]
    if state.player.alive and state.player.id in {m.id for m in living}:
        return state.player.id
    return max(living, key=lambda m: (m.prestige, m.id)).id if living else None


def _cohesion(state: GameState, content: Content, sc: School) -> float:
    b = content.balance.schools
    living = living_members(state, sc)
    if not living or sc.head_id is None:
        return 0.0
    gens = [_generation(state, m, sc.founder_id) for m in living if m.id != sc.founder_id]
    mean_gen = sum(gens) / len(gens) if gens else 0.0
    x = 1.0 - b.cohesion_per_member * max(0, len(living) - b.cohesion_free_members)
    x -= b.cohesion_per_generation * max(0.0, mean_gen - 1.0)
    return round(max(0.05, min(1.0, x)), 3)


def split_pressure(state: GameState, content: Content, c: Character, sc: School) -> float:
    """How far a member has drifted from their school (D4.2)."""
    b = content.balance.schools
    teacher = state.characters.get(c.advisor_ids[0]) if c.advisor_ids else None
    head = state.characters.get(sc.head_id or "")
    ref = teacher if teacher is not None and teacher.alive else head
    x = 0.0
    if ref is not None and ref.id != c.id:
        x += max(0.0, -friendship(state, c.id, ref.id)) / b.pressure_per_coldness
        if ref.ideology != c.ideology:
            x += b.pressure_ideology
        if _opposed(state, content, c, ref):
            x += b.pressure_paradigm
    p = state.problems.get(c.current_problem_id or "")
    hp = state.problems.get(head.current_problem_id or "") if head is not None else None
    if p is not None and hp is not None and p.program_id != hp.program_id:
        x += b.pressure_program
    x += b.pressure_cohesion * (1.0 - sc.cohesion)
    traits = set(c.traits) | set(c.hidden_traits)
    if c.stats_true.inspiration >= 15 and not ({"deferential", "loyal"} & traits):
        x += b.pressure_inspiration
    return x


def _opposed(state: GameState, content: Content, a: Character, b: Character) -> bool:
    for ps in state.paradigms.values():
        sa, sb = ps.stances.get(a.id), ps.stances.get(b.id)
        if sa and sb and {sa, sb} == {"converts", "resists"}:
            return True
    return False


def _subtree(state: GameState, root: Character, sc: School) -> list[Character]:
    """The members of ``sc`` descended from ``root`` (they follow their teacher)."""
    members = {m.id: m for m in living_members(state, sc)}
    out, frontier = [], [root.id]
    while frontier:
        nxt = []
        for x in frontier:
            for s in students_of_any(state, x):
                if s.id in members and s not in out:
                    out.append(s)
                    nxt.append(s.id)
        frontier = nxt
    return out


def found_cadet(state: GameState, content: Content, c: Character, parent: School, why: str = "") -> School:
    from . import doubt

    b = content.balance.schools
    teacher = state.characters.get(c.advisor_ids[0]) if c.advisor_ids else None
    head = state.characters.get(parent.head_id or "")
    ref = teacher if teacher is not None and teacher.alive else head
    fr = friendship(state, c.id, ref.id) if ref is not None else 0.0
    rb = content.balance.relationships
    relation = "cordial" if fr > rb.rival_threshold / 2 else "hostile"
    traits = set(c.traits) | set(c.hidden_traits)
    if relation == "hostile" and ("combative" in traits or c.stats_true.inspiration >= 15) \
            and state.rng.bernoulli(b.apostate_chance):
        relation = "apostate"
    followers = _subtree(state, c, parent)
    sc = found(state, content, c, parent=parent, relation=relation)
    if c.id in parent.member_ids:
        parent.member_ids.remove(c.id)
    for f in followers:
        join(state, content, f, sc)
    pname = name(state, content, parent)
    if relation == "apostate":
        state.add_log(f"{c.name} publicly renounces {pname} and its teaching{why}.", kind="school",
                      character_ids=[c.id] + ([ref.id] if ref else []))
        if ref is not None:
            change_friendship(state, c.id, ref.id, b.apostate_friendship)
    else:
        state.add_log(f"{c.name} goes their own way, founding a school apart from {pname}{why}"
                      f"{'' if relation == 'cordial' else ', on bad terms'}.", kind="school",
                      character_ids=[c.id] + ([ref.id] if ref else []))
    if relation in ("hostile", "apostate") and ref is not None:
        # the Oedipal motive (D4.3): the parent's core results look weaker from outside
        core = sorted((f for f in state.findings.values() if f.core and f.published and not f.refuted
                       and any(a.character_id == ref.id for a in f.authors)),
                      key=lambda f: (-f.importance_estimate, f.id))
        for f in core[:2]:
            doubt.add_doubt(state, content, c, f, b.oedipal_doubt, "cadet")
    if state.player.alive and (ref is not None and ref.id == state.player_character_id or parent.id == state.player.school_id):
        word = {"cordial": "on friendly terms", "hostile": "on bad terms", "apostate": "renouncing your teaching in public"}
        text = (f"{c.name} has left your school to found one of their own, {word[relation]}. "
                f"{len(followers)} of their students go with them. They are still your descendants; they are "
                f"no longer your school.")
        if relation == "cordial":
            from .research import _notice

            _notice(state, text)
        else:
            _open_split(state, content, c, sc, text)
    return sc


CADET_SPLIT = "cadet_split"


def _open_split(state: GameState, content: Content, c: Character, sc: School, text: str) -> None:
    from ..decisions import open_decision
    from ..model import DecisionOption

    opts = [
        DecisionOption(id="reconcile", label=f"Write to {c.name} and try to make peace",
                       tip="A quarter month of letters. It may soften things, depending on both your temperaments."),
        DecisionOption(id="withhold", label="Withhold your recommendations",
                       tip=f"Faculties hear that you no longer vouch for {c.name}: harder for them to get a chair. "
                           f"The breach deepens."),
        DecisionOption(id="fight", label="Fight for the students who went with them",
                       tip="Some may come back to your school. The breach deepens."),
        DecisionOption(id="let_be", label="Let it be"),
    ]
    open_decision(state, CADET_SPLIT, text, opts, character_id=state.player_character_id,
                  payload={"cadet_id": c.id, "school_id": sc.id})


def _resolve_split(state: GameState, content: Content, d, option_id: str) -> None:  # type: ignore[no-untyped-def]
    from ..model import MonthDemand
    from .research import _notice

    c = state.characters.get(d.payload["cadet_id"])
    sc = state.school_units.get(d.payload["school_id"])
    p = state.player
    if c is None or sc is None:
        return
    if option_id == "reconcile":
        state.month_demands.append(MonthDemand(pool="correspond", months=0.25, until_term=state.date.index + 1,
                                               reason=f"letters to {c.name}"))
        chance = 0.3 + 0.03 * (p.stats_true.charm - 10) + 0.03 * (c.stats_true.forbearance - 10)
        if state.rng.bernoulli(max(0.05, min(0.9, chance))):
            change_friendship(state, p.id, c.id, 25)
            sc.relation = "cordial"
            _notice(state, f"{c.name} answers warmly. Their school stays their own, but you are on good terms again.")
        else:
            change_friendship(state, p.id, c.id, 5)
            _notice(state, f"{c.name} answers civilly, and no more.")
    elif option_id == "withhold":
        state.add_flag(f"withheld:{c.id}")
        change_friendship(state, p.id, c.id, -15)
    elif option_id == "fight":
        mine = school_of(state, p)
        back = 0
        for m in living_members(state, sc):
            if m.id != c.id and mine is not None and state.rng.bernoulli(0.35):
                join(state, content, m, mine)
                back += 1
        change_friendship(state, p.id, c.id, -20)
        _notice(state, f"{back} of {c.name}'s followers come back to your school." if back
                       else f"None of {c.name}'s followers come back.")


def deathbed(state: GameState, content: Content, dead: Character) -> None:
    """A late reconciliation (D4.3): when a hostile cadet's founder or their old teacher dies."""
    for sc in state.school_units.values():
        if sc.relation not in ("hostile", "apostate") or sc.parent_id is None:
            continue
        founder = state.characters.get(sc.founder_id)
        if founder is None or not founder.advisor_ids:
            continue
        teacher = state.characters.get(founder.advisor_ids[0])
        if teacher is None or dead.id not in (founder.id, teacher.id):
            continue
        if state.rng.bernoulli(0.3):
            other = teacher if dead.id == founder.id else founder
            sc.relation = "cordial"
            state.add_log(f"Before {dead.name}'s death, {dead.name} and {other.name} are reconciled; the obituary "
                          f"{other.name} writes is generous.", kind="school", character_ids=[dead.id, other.id])


def year_end(state: GameState, content: Content) -> None:
    b = content.balance.schools
    for cid in sorted(state.school_deaths):
        c = state.characters.get(cid)
        if c is not None:
            deathbed(state, content, c)
    state.school_deaths = []
    ensure_player_school(state, content)
    assign(state, content)
    now = state.date.index
    rng = state.rng
    for sid in sorted(state.school_units):
        sc = state.school_units[sid]
        if sc.status == "extinct":
            continue
        sc.head_id = _head(state, sc)
        living = living_members(state, sc)
        active = any(m.position in POSTED for m in living) or any(
            state.students_index().get(m.id) for m in living)
        if not active:
            if sc.status == "active":
                sc.status = "dormant"
                sc.dormant_since = now
            if now - sc.last_member_term >= b.extinct_years * 3:
                sc.status = "extinct"
                sc.extinct_term = now
                if sc.name or len(sc.member_ids) >= b.notable_members:
                    state.add_log(f"With no one left to carry it on, {name(state, content, sc)} dies out.",
                                  kind="school", character_ids=[sc.founder_id])
            continue
        if sc.status == "dormant":
            sc.status = "active"
            sc.dormant_since = None
        sc.cohesion = _cohesion(state, content, sc)
        if sc.name is None and sc.founder_id in state.schools:
            sc.name = state.schools[sc.founder_id]
        # cadets: members with students of their own or a chair, drifted far enough
        for m in sorted(living, key=lambda m: m.id):
            if m.id in (sc.head_id, sc.founder_id, state.player_character_id) or m.school_id != sc.id:
                continue
            if not (state.students_index().get(m.id) or m.position == Position.ORDINARIUS):
                continue
            if split_pressure(state, content, m, sc) >= b.split_threshold and rng.bernoulli(b.split_chance):
                found_cadet(state, content, m, sc)
        # members low in affinity without students or a chair drift away from the school (not from the tree)
        for m in living:
            if (m.school_id == sc.id and m.id not in (sc.head_id, sc.founder_id, state.player_character_id)
                    and m.left_academia_term is not None and not state.students_index().get(m.id)
                    and split_pressure(state, content, m, sc) >= b.split_threshold and rng.bernoulli(b.drift_chance)):
                sc.member_ids.remove(m.id)
                m.school_id = None
                m.school_drifted = True
    _revive(state, content)


def paradigm_split(state: GameState, content: Content, paradigm_id: str) -> None:
    """A paradigm adopted: schools whose head resisted lose their converted members to a cadet school."""
    ps = state.paradigms.get(paradigm_id)
    if ps is None:
        return
    for sid in sorted(state.school_units):
        sc = state.school_units[sid]
        if sc.status != "active" or sc.head_id is None or ps.stances.get(sc.head_id) != "resists":
            continue
        converts = [m for m in living_members(state, sc) if ps.stances.get(m.id) == "converts"
                    and m.id != state.player_character_id and m.position in WORKING]
        if converts:
            leader = max(converts, key=lambda m: (m.prestige, m.id))
            found_cadet(state, content, leader, sc, why=", taking the new doctrine with them")


def _revive(state: GameState, content: Content) -> None:
    """The Mendel pattern: an extinct founder's important work is rediscovered by a young scholar."""
    b = content.balance.schools
    rng = state.rng
    for sid in sorted(state.school_units):
        sc = state.school_units[sid]
        if sc.status != "extinct" or sc.revived_term is not None or not rng.bernoulli(b.revival_chance):
            continue
        best = max((f for f in state.findings.values() if f.published and not f.refuted and f.sound_true
                    and any(a.character_id == sc.founder_id for a in f.authors)),
                   key=lambda f: f.importance_true, default=None)
        if best is None or best.importance_true < b.revival_importance:
            continue
        young = [c for c in state.living_in(Position.PRIVATDOZENT) if c.discipline_id == sc.discipline_id
                 and c.id != state.player_character_id and c.school_id is None]
        if not young:
            continue
        c = rng.choice(young)
        sc.status = "active"
        sc.revived_term = state.date.index
        sc.dormant_since = None
        join(state, content, c, sc)
        sc.head_id = c.id
        founder = state.characters.get(sc.founder_id)
        state.add_log(f"{c.name} rediscovers the forgotten work of {founder.name if founder else 'a dead scholar'} "
                      f"(“{state.problems[best.problem_id].name}”) and takes up their program.", kind="school",
                      character_ids=[c.id, sc.founder_id])


register_resolver(CADET_SPLIT)(_resolve_split)
