"""Disciplines that emerge during the game (10, M11.1).

A discipline with ``emerges`` in disciplines.yaml doesn't exist at the start: its problems are closed, nobody
recruits in it and no university has a chair. Its programs hold problems tagged with its parent disciplines,
which can be worked on from the start; enough published work there (or a program milestone) makes it emerge
inside its window, and it emerges at the window's end regardless. Then:

- a first chair is funded (at ``first_chair``, or the strongest university in the parents);
- people in the parents whose published work lies enough in its programs move into it, except chair holders,
  who keep their chairs; the player is asked;
- ministries fund more chairs over the following decades, at the strongest universities without one, until
  ``max_universities`` have one; after that it grows like any discipline.
"""

from __future__ import annotations

from ..content import Content
from ..decisions import open_decision, register_resolver
from ..model import Chair, Character, DecisionOption, GameState, Position

MOVE = "discipline_move"
STAY = "stay"
GO = "move"

_STAYS = (Position.ORDINARIUS, Position.EXTRAORDINARIUS, Position.EMERITUS)


def setup(state: GameState, content: Content) -> None:
    state.pending_disciplines = sorted(d for d, x in content.disciplines.items() if x.emerges is not None)


def active(state: GameState, content: Content) -> list[str]:
    """The disciplines that exist now, sorted."""
    pending = state.pending_disciplines
    return sorted(d for d in content.disciplines if d not in pending)


def programs_of(content: Content, discipline_id: str) -> list[str]:
    return sorted(k for k, p in content.programs.items() if discipline_id in p.discipline_ids)


def findings_toward(state: GameState, content: Content, discipline_id: str) -> int:
    """Published findings in the discipline's programs (before it exists, all of them are in its parents)."""
    progs = set(programs_of(content, discipline_id))
    return sum(1 for f in state.findings.values()
               if f.published and not f.refuted and state.problems[f.problem_id].program_id in progs)


def trigger_met(state: GameState, content: Content, discipline_id: str) -> bool:
    tr = content.disciplines[discipline_id].emerges.trigger  # type: ignore[union-attr]
    if tr.program is not None:
        ps = state.programs.get(tr.program)
        if ps is None or ps.milestones_reached < tr.milestones:
            return False
    return not tr.findings or findings_toward(state, content, discipline_id) >= tr.findings


def year_end(state: GameState, content: Content) -> None:
    year = state.date.year
    for d in list(state.pending_disciplines):
        em = content.disciplines[d].emerges
        if em is None:  # (content changed under a save)
            state.pending_disciplines.remove(d)
            continue
        if year >= em.window[0] and (year >= em.window[1] or trigger_met(state, content, d)):
            emerge(state, content, d)
    for d in sorted(state.emerged):
        _fund_chairs(state, content, d)


def _strength(state: GameState, content: Content, uid: str, discipline_id: str) -> float:
    uni = state.universities[uid]
    em = content.disciplines[discipline_id].emerges
    parents = em.parents if em is not None else []
    return uni.prestige_by_discipline.get(discipline_id, 0.0) + sum(uni.prestige_by_discipline.get(p, 0.0)
                                                                     for p in parents)


def _found_chair(state: GameState, content: Content, uid: str, discipline_id: str, first: bool) -> None:
    uni = state.universities[uid]
    uni.chairs.append(Chair(discipline_id=discipline_id, rank="ordinarius"))
    uni.prestige_by_discipline.setdefault(discipline_id, 0.0)
    polity = content.polities[uni.state].name if uni.state in content.polities else "the ministry"
    name = content.disciplines[discipline_id].name
    what = "the first chair" if first else "a chair"
    state.add_log(f"The {polity} funds {what} of {name} at {uni.name}.", kind="institution")


def emerge(state: GameState, content: Content, discipline_id: str) -> None:
    disc = content.disciplines[discipline_id]
    em = disc.emerges
    assert em is not None
    state.pending_disciplines.remove(discipline_id)
    state.emerged[discipline_id] = state.date.year
    state.add_log(em.chronicle or f"{disc.name} becomes a discipline of its own.", kind="milestone")
    unis = sorted(state.universities)
    first = em.first_chair if em.first_chair in state.universities else max(
        unis, key=lambda u: (_strength(state, content, u, discipline_id), u))
    _found_chair(state, content, first, discipline_id, first=True)
    _migrate(state, content, discipline_id)


def work_shares(state: GameState, content: Content, discipline_id: str) -> dict[str, float]:
    """Character -> share of their published credit that lies in the discipline's programs."""
    progs = set(programs_of(content, discipline_id))
    total: dict[str, float] = {}
    inside: dict[str, float] = {}
    for f in state.findings.values():
        if not f.published:
            continue
        here = state.problems[f.problem_id].program_id in progs
        for a in f.authors:
            total[a.character_id] = total.get(a.character_id, 0.0) + a.credit_share
            if here:
                inside[a.character_id] = inside.get(a.character_id, 0.0) + a.credit_share
    return {cid: inside.get(cid, 0.0) / t for cid, t in total.items() if t > 0}


def _migrate(state: GameState, content: Content, discipline_id: str) -> None:
    em = content.disciplines[discipline_id].emerges
    assert em is not None
    shares = work_shares(state, content, discipline_id)
    name = content.disciplines[discipline_id].name
    for c in state.living_characters():
        if c.discipline_id not in em.parents or shares.get(c.id, 0.0) < em.migrate_share:
            continue
        if c.id == state.player_character_id:
            _ask_player(state, content, c, discipline_id, shares[c.id])
        elif c.position not in _STAYS:
            c.discipline_id = discipline_id
            state.add_log(f"{c.name} now counts as a scholar of {name}.", kind="career", character_ids=[c.id])


def _ask_player(state: GameState, content: Content, c: Character, discipline_id: str, share: float) -> None:
    name = content.disciplines[discipline_id].name
    old = content.disciplines[c.discipline_id].name
    keep = " You would keep your chair." if c.position in _STAYS else ""
    open_decision(
        state, MOVE,
        f"{name} is now a discipline of its own, and {share:.0%} of your published work lies in it. Do you count "
        f"yourself a scholar of {name} from now on, or stay in {old}?{keep} Chairs of {name} will be founded over the "
        f"coming decades, and its problems become yours; your old field's become a neighbour's.",
        [DecisionOption(id=GO, label=f"Become a scholar of {name}"), DecisionOption(id=STAY, label=f"Stay in {old}")],
        character_id=c.id, payload={"discipline": discipline_id},
    )


@register_resolver(MOVE)
def _resolve_move(state: GameState, content: Content, d, option_id: str) -> None:  # type: ignore[no-untyped-def]
    c = state.characters.get(d.character_id or "")
    disc = d.payload.get("discipline")
    if option_id != GO or c is None or not c.alive or disc not in content.disciplines:
        return
    c.discipline_id = disc
    state.add_log(f"{c.name} counts as a scholar of {content.disciplines[disc].name} from now on.", kind="career",
                  character_ids=[c.id])


def _fund_chairs(state: GameState, content: Content, discipline_id: str) -> None:
    em = content.disciplines[discipline_id].emerges
    if em is None:
        return
    unis = sorted(state.universities)
    having = [u for u in unis if any(ch.discipline_id == discipline_id for ch in state.universities[u].chairs)]
    if len(having) >= em.max_universities or len(having) == len(unis):
        return
    if not state.rng.bernoulli(em.chairs_per_decade / 10.0):
        return
    without = [u for u in unis if u not in having]
    best = max(without, key=lambda u: (_strength(state, content, u, discipline_id), u))
    _found_chair(state, content, best, discipline_id, first=False)
