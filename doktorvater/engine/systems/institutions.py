"""Institutions: how the university system grows.

The MVP version is deliberately simple (see 08, "Chair growth"): each year a
university may found a new chair in a discipline. The chance rises with the
discipline's public reputation (recent published importance), the
university's standing in it, and its funding, so success compounds. Poaching
and state catch-up programmes come with M4.
"""

from __future__ import annotations

from ..content import Content
from ..model import Chair, GameState


def chair_growth_chance(state: GameState, content: Content, uid: str, discipline_id: str) -> float:
    from .disciplines import active

    ib = content.balance.institutions
    discs = active(state, content)
    rep = {d: state.discipline_reputation.get(d, 0.0) + ib.reputation_smoothing for d in discs}
    rep_factor = rep[discipline_id] / (sum(rep.values()) / len(discs))
    uni = state.universities[uid]
    pol = content.polities.get(uni.state)
    bloc = pol.bloc if pol is not None else None
    # D7.4: measured against the universities of its own bloc (the small ones abroad would flatter the German ones)
    unis = [u for u in sorted(state.universities)
            if (content.polities[state.universities[u].state].bloc if state.universities[u].state in content.polities
                else None) == bloc]
    standing = [state.universities[u].prestige_by_discipline.get(discipline_id, 0.0) for u in unis]
    mean_standing = sum(standing) / len(standing) or 1.0
    prestige_factor = max(0.0, uni.prestige_by_discipline.get(discipline_id, 0.0)) / mean_standing
    mean_funding = sum(state.universities[u].funding for u in unis) / len(unis) or 1.0
    funding_factor = uni.funding / mean_funding
    return min(
        1.0,
        ib.chair_growth_base
        * (pol.chair_growth if pol is not None else 1.0)  # D7.4: the small universities abroad grow slowly
        * min(1.0, ib.reference_disciplines / len(discs))  # D6: more fields share the same ministries' money
        * rep_factor ** ib.reputation_exponent
        * prestige_factor ** ib.prestige_exponent
        * funding_factor ** ib.funding_exponent,
    )


def found_and_rename(state: GameState, content: Content) -> None:
    """Universities founded during the game open their doors; some move or are renamed (10, M10.1)."""
    from ..setup import build_university

    year = state.date.year + 1  # at year end: what the coming year brings
    for uid in sorted(content.universities):
        u = content.universities[uid]
        if uid not in state.universities:
            if u.founded is not None and u.founded <= year:
                state.universities[uid] = build_university(content, u, year)
                state.add_log(f"The University of {u.name_in(year)} is founded, with {len(u.chairs)} chairs to fill.",
                              kind="institution")
                if u.split_from in state.universities and u.takes_origin:
                    _split(state, content, u.split_from, uid, u.takes_origin)
            continue
        name = u.name_in(year)
        if state.universities[uid].name != name:
            old = state.universities[uid].name
            state.universities[uid].name = name
            state.add_log(f"The University of {old} moves and becomes the University of {name}.", kind="institution")


def _split(state: GameState, content: Content, parent_id: str, new_id: str, origins: list[str]) -> None:
    """A university divides (Prague, 1882, 12 D7.4): its scholars of these origins go to the new one. The player
    chooses for themself, through an event."""
    from . import places

    parent = state.universities[parent_id]
    movers = sorted({ch.holder_id for ch in parent.chairs if ch.holder_id is not None})
    for cid in movers:
        c = state.characters[cid]
        if c.origin in origins and c.id != state.player_character_id:
            places.seat(state, content, c, new_id)
            state.add_log(f"{c.name} goes over to the new University of {state.universities[new_id].name}.",
                          kind="institution", character_ids=[c.id])


def year_end(state: GameState, content: Content) -> None:
    """New chairs, then the yearly decay of disciplines' public reputation."""
    from .disciplines import active

    found_and_rename(state, content)
    discs = active(state, content)
    ib = content.balance.institutions
    ab = content.balance.appointments
    for uid in sorted(state.universities):
        uni = state.universities[uid]
        for d in discs:
            if sum(1 for ch in uni.chairs if ch.discipline_id == d) >= ib.max_chairs_per_discipline:
                continue
            if state.rng.bernoulli(chair_growth_chance(state, content, uid, d)):
                junior = state.rng.bernoulli(ab.extraordinarius_share)
                uni.chairs.append(Chair(discipline_id=d, rank="extraordinarius" if junior else "ordinarius"))
                what = "an extraordinary professorship" if junior else "a new chair"
                state.add_log(f"{uni.name} founds {what} of {content.disciplines[d].name}.", kind="institution")
    catch_up(state, content)
    grow_funding(state, content)
    for d in sorted(state.discipline_reputation):
        state.discipline_reputation[d] = round(state.discipline_reputation[d] * ib.reputation_decay, 4)

def catch_up(state: GameState, content: Content) -> None:
    """A ministry whose universities fall behind in a field funds a full chair at its strongest one."""
    ab = content.balance.appointments
    ib = content.balance.institutions
    from .disciplines import active

    for d in active(state, content):
        leader = max(u.prestige_by_discipline.get(d, 0.0) for u in state.universities.values())
        if leader <= 0:
            continue
        for pid in sorted(content.polities):
            unis = [state.universities[u] for u in sorted(state.universities) if state.universities[u].state == pid]
            if not unis:
                continue
            best = max(unis, key=lambda u: (u.prestige_by_discipline.get(d, 0.0), u.id))
            standing = best.prestige_by_discipline.get(d, 0.0) / leader
            if standing >= ab.catchup_threshold:
                continue
            if sum(1 for ch in best.chairs if ch.discipline_id == d) >= ib.max_chairs_per_discipline:
                continue
            chance = (ab.catchup_base * content.polities[pid].generosity * content.polities[pid].chair_growth
                      * (1.0 - standing)
                      * min(1.0, ib.reference_disciplines / len(active(state, content))))  # D6
            if state.rng.bernoulli(chance):
                best.chairs.append(Chair(discipline_id=d, rank="ordinarius"))
                state.add_log(
                    f"Not to fall behind, the {content.polities[pid].name} funds a new chair of "
                    f"{content.disciplines[d].name} at {best.name}.",
                    kind="institution",
                )


def grow_funding(state: GameState, content: Content) -> None:
    """Funding grows a little every year, more at prestigious universities in generous states."""
    ab = content.balance.appointments
    for uid in sorted(state.universities):
        u = state.universities[uid]
        gen = content.polities[u.state].generosity if u.state in content.polities else 1.0
        avg = sum(u.prestige_by_discipline.values()) / max(1, len(u.prestige_by_discipline))
        u.funding = round(u.funding * (1 + gen * (ab.funding_growth + ab.funding_prestige_growth * avg / 100)), 2)
