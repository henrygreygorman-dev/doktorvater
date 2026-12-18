"""Equipment and institutes (04 "Equipment and institutes").

Apparatus belongs to a university, not a person: it speeds research on the
programs it serves, some problems cannot be attempted without it, it costs
upkeep every year, and it stays behind when a professor moves. A university
puts a share of its funding into an apparatus fund each year; upkeep comes out
first, then purchases. A professor may buy apparatus from their own pocket.
An institute, won from the ministry, brings apparatus, a yearly budget and
assistant posts for doctors waiting for a chair.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from contextlib import contextmanager

from ..content import Content, EquipmentKind
from ..model import Character, GameState, Position, Problem, University

PETITION_COOLDOWN_YEARS = 3


def level_cost(kind: EquipmentKind, level: int) -> float:
    """Marks for the next level when the university already has ``level``."""
    return round(kind.cost * kind.cost_growth ** level, 2)


def available(content: Content, kind: EquipmentKind, year: int) -> bool:
    return kind.earliest_year is None or year >= kind.earliest_year


def norm(state: GameState, kind_id: str) -> float:
    """The period norm for a kind: its mean level across the universities."""
    unis = state.universities.values()
    return sum(u.equipment.get(kind_id, 0) for u in unis) / max(1, len(unis))


@contextmanager
def frozen(state: GameState) -> Iterator[None]:
    """Within a phase where no apparatus is bought or lost: remember multipliers instead of recomputing them."""
    state._term_cache["equipment_memo"] = {}
    try:
        yield
    finally:
        state._term_cache.pop("equipment_memo", None)


def multiplier(state: GameState, content: Content, university_id: str | None, program_id: str) -> float:
    memo = state.__pydantic_private__["_term_cache"].get("equipment_memo")  # type: ignore[index]
    if memo is None:
        return _multiplier(state, content, university_id, program_id)
    key = (university_id, program_id)
    if key not in memo:
        memo[key] = _multiplier(state, content, university_id, program_id)
    return memo[key]  # type: ignore[no-any-return]


def _multiplier(state: GameState, content: Content, university_id: str | None, program_id: str) -> float:
    """Research speed on a program's problems at a university, against the period norm.

    1 + sum of per_level x (level - the mean level across universities), floored. Apparatus separates
    universities rather than speeding everyone up: an average-equipped university works at 1.0, and the
    norm rises as everyone buys, so falling behind costs speed.
    """
    if university_id is None:
        return content.balance.equipment.min_multiplier
    uni = state.universities[university_id]
    m = 1.0 + sum(
        k.per_level * (uni.equipment.get(k.id, 0) - norm(state, k.id))
        for k in content.equipment.values()
        if program_id in k.programs
    )
    return max(content.balance.equipment.min_multiplier, m)


def lacking(state: GameState, c: Character, p: Problem) -> dict[str, int]:
    """Apparatus a problem needs that the character's university doesn't have: kind -> level needed."""
    if not p.min_equipment:
        return {}
    have = state.universities[c.university_id].equipment if c.university_id else {}
    return {k: lvl for k, lvl in sorted(p.min_equipment.items()) if have.get(k, 0) < lvl}


def institute_budget(content: Content, uni: University) -> float:
    return sum(content.institutes[d].budget for d in uni.institutes if d in content.institutes)


def _chairs_in(uni: University, disciplines: list[str]) -> int:
    return sum(1 for ch in uni.chairs if ch.discipline_id in disciplines)


def buy(state: GameState, content: Content, uni: University, kind: EquipmentKind) -> None:
    uni.equipment[kind.id] = uni.equipment.get(kind.id, 0) + 1


def year_end(state: GameState, content: Content) -> None:
    """Fund, upkeep, decay of unpaid apparatus, purchases, and new institutes."""
    eb = content.balance.equipment
    year = state.date.year
    needed = _needed(state)
    for uid in sorted(state.universities):
        uni = state.universities[uid]
        uni.equipment_fund += uni.funding * eb.university_share + institute_budget(content, uni)
        upkeep = sum(content.equipment[k].upkeep * lvl for k, lvl in sorted(uni.equipment.items()) if k in content.equipment)
        if upkeep <= uni.equipment_fund:
            uni.equipment_fund -= upkeep
        else:
            uni.equipment_fund = 0.0
            owned = [k for k, lvl in sorted(uni.equipment.items()) if lvl > 0]
            if owned and state.rng.bernoulli(eb.unpaid_decay_chance):
                k = state.rng.choice(owned)
                uni.equipment[k] -= 1
                state.add_log(f"Unpaid for, the {content.equipment[k].name.lower()} at {uni.name} fall into disrepair.",
                              kind="institution")
        _purchases(state, content, uni, year, needed)
        uni.equipment_fund = min(uni.equipment_fund, uni.funding * eb.fund_cap_years * eb.university_share)
    _found_institutes(state, content, year)


def _needed(state: GameState) -> dict[str, int]:
    """The highest level of each kind that some open, conceivable problem needs."""
    out: dict[str, int] = {}
    for p in state.problems.values():
        if p.min_equipment and not p.closed and (p.earliest_year is None or p.earliest_year <= state.date.year):
            for k, lvl in p.min_equipment.items():
                out[k] = max(out.get(k, 0), lvl)
    return out


def _purchases(state: GameState, content: Content, uni: University, year: int, needed: dict[str, int]) -> None:
    eb = content.balance.equipment
    for _ in range(eb.max_purchases_per_year):
        best: tuple[float, str] | None = None
        for k in content.equipment.values():
            level = uni.equipment.get(k.id, 0)
            chairs = _chairs_in(uni, k.disciplines)
            if chairs == 0 or level >= k.max_level or not available(content, k, year):
                continue
            cost = level_cost(k, level)
            if cost > uni.equipment_fund:
                continue
            score = k.per_level * chairs / cost * (eb.wanted_bonus if needed.get(k.id, 0) > level else 1.0)
            if best is None or (score, k.id) > best:
                best = (score, k.id)
        if best is None:
            return
        k = content.equipment[best[1]]
        uni.equipment_fund -= level_cost(k, uni.equipment.get(k.id, 0))
        buy(state, content, uni, k)


# --- institutes ------------------------------------------------------------------


def can_found(state: GameState, content: Content, uni: University, discipline_id: str) -> bool:
    inst = content.institutes.get(discipline_id)
    return inst is not None and discipline_id not in uni.institutes and state.date.year >= inst.earliest_year


def found_institute(state: GameState, content: Content, uni: University, discipline_id: str, by: Character | None) -> None:
    inst = content.institutes[discipline_id]
    uni.institutes.append(discipline_id)
    uni.institutes.sort()
    for k, n in sorted(inst.grants.items()):
        kind = content.equipment[k]
        if available(content, kind, state.date.year):
            uni.equipment[k] = min(kind.max_level, uni.equipment.get(k, 0) + n)
    who = f" at the petition of {by.name}" if by is not None else ""
    state.add_log(f"The ministry founds a {inst.name} at {uni.name}{who}: apparatus, a yearly budget of "
                  f"{inst.budget:,.0f} marks and {inst.assistants} assistant post{'s' if inst.assistants != 1 else ''}.",
                  kind="institution", character_ids=[by.id] if by else [])


def _found_institutes(state: GameState, content: Content, year: int) -> None:
    eb = content.balance.equipment
    for d in sorted(content.institutes):
        unis = [state.universities[u] for u in sorted(state.universities)]
        mean = sum(u.prestige_by_discipline.get(d, 0.0) for u in unis) / len(unis) or 1.0
        for uni in unis:
            if not can_found(state, content, uni, d) or not any(
                ch.discipline_id == d and ch.rank == "ordinarius" and ch.holder_id for ch in uni.chairs
            ):
                continue
            gen = content.polities[uni.state].generosity if uni.state in content.polities else 1.0
            chance = eb.institute_base_chance * gen * max(0.0, uni.prestige_by_discipline.get(d, 0.0)) / mean
            if state.rng.bernoulli(min(0.5, chance)):
                found_institute(state, content, uni, d, None)


def petition_flag(uni_id: str, discipline_id: str) -> str:
    return f"institute_petition:{uni_id}:{discipline_id}"


def petition_status(state: GameState, content: Content, c: Character) -> tuple[str | None, float]:
    """(why the character can't petition for an institute now, or None; their chance if they do)."""
    eb = content.balance.equipment
    if c.position != Position.ORDINARIUS or c.university_id is None:
        return "only an Ordinarius can petition for an institute", 0.0
    uni = state.universities[c.university_id]
    inst = content.institutes.get(c.discipline_id)
    if inst is None:
        return "no institute is known for your field", 0.0
    if c.discipline_id in uni.institutes:
        return f"{uni.name} already has a {inst.name}", 0.0
    if state.date.year < inst.earliest_year:
        return f"no ministry will fund a {inst.name} before {inst.earliest_year}", 0.0
    last = next((int(f.rsplit("@", 1)[1]) for f in state.event_flags
                 if f.startswith(petition_flag(uni.id, c.discipline_id) + "@")), None)
    if last is not None and state.date.year < last + PETITION_COOLDOWN_YEARS:
        return f"the ministry refused you in {last}; try again from {last + PETITION_COOLDOWN_YEARS}", 0.0
    if c.prestige < eb.petition_prestige:
        return f"a petition costs {eb.petition_prestige:.0f} prestige", 0.0
    return None, petition_chance(state, content, c)


def petition_chance(state: GameState, content: Content, c: Character) -> float:
    eb = content.balance.equipment
    uni = state.universities[c.university_id]  # type: ignore[index]
    gen = content.polities[uni.state].generosity if uni.state in content.polities else 1.0
    value = c.stats_true.respectability + eb.petition_favor_weight * c.favor + eb.petition_influence_weight * c.influence
    return round(min(0.95, gen / (1.0 + math.exp(-(value - eb.petition_difficulty) / 2.0))), 3)


def petition(state: GameState, content: Content, c: Character) -> bool:
    why, chance = petition_status(state, content, c)
    if why is not None:
        raise ValueError(why)
    eb = content.balance.equipment
    uni = state.universities[c.university_id]  # type: ignore[index]
    c.prestige -= eb.petition_prestige
    for f in [f for f in state.event_flags if f.startswith(petition_flag(uni.id, c.discipline_id) + "@")]:
        state.event_flags.remove(f)
    if state.rng.bernoulli(chance):
        found_institute(state, content, uni, c.discipline_id, c)
        return True
    state.add_flag(f"{petition_flag(uni.id, c.discipline_id)}@{state.date.year}")
    state.add_log(f"The ministry declines {c.name}'s petition for a {content.institutes[c.discipline_id].name} at "
                  f"{uni.name}.", kind="petition", character_ids=[c.id])
    return False


def assistant_ids(state: GameState, content: Content, uni: University, discipline_id: str) -> set[str]:
    """The Privatdozenten holding the institute's assistant posts: the longest-waiting first."""
    if discipline_id not in uni.institutes or discipline_id not in content.institutes:
        return set()
    n = content.institutes[discipline_id].assistants
    pds = sorted(
        (c for c in state.living_characters()
         if c.position == Position.PRIVATDOZENT and c.university_id == uni.id and c.discipline_id == discipline_id),
        key=lambda c: (c.doctorate_term or 0, c.id),
    )
    return {c.id for c in pds[:n]}


# --- the player's purchases ---------------------------------------------------------


def purchase_status(state: GameState, content: Content, c: Character, kind: EquipmentKind) -> str | None:
    """Why the character can't buy the next level of this kind now, or None."""
    if c.university_id is None or c.position in (Position.NONE, Position.STUDENT):
        return "you need a post at a university"
    if c.discipline_id not in kind.disciplines:
        return "not apparatus for your field"
    if not available(content, kind, state.date.year):
        return f"not to be had before {kind.earliest_year}"
    level = state.universities[c.university_id].equipment.get(kind.id, 0)
    if level >= kind.max_level:
        return "the best to be had"
    cost = level_cost(kind, level)
    if c.money < cost:
        return f"costs {cost:,.0f} marks; you have {c.money:,.0f}"
    return None


def player_buy(state: GameState, content: Content, c: Character, kind_id: str) -> None:
    kind = content.equipment.get(kind_id)
    if kind is None:
        raise ValueError(f"no equipment {kind_id}")
    why = purchase_status(state, content, c, kind)
    if why is not None:
        raise ValueError(why)
    uni = state.universities[c.university_id]  # type: ignore[index]
    cost = level_cost(kind, uni.equipment.get(kind.id, 0))
    c.money = round(c.money - cost, 2)
    buy(state, content, uni, kind)
    state.add_log(f"{c.name} buys {kind.name.lower()} for {uni.name} out of their own pocket "
                  f"({cost:,.0f} marks; now level {uni.equipment[kind.id]}).", kind="institution", character_ids=[c.id])
