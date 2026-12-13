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
    ib = content.balance.institutions
    discs = sorted(content.disciplines)
    rep = {d: state.discipline_reputation.get(d, 0.0) + ib.reputation_smoothing for d in discs}
    rep_factor = rep[discipline_id] / (sum(rep.values()) / len(discs))
    unis = sorted(state.universities)
    standing = [state.universities[u].prestige_by_discipline.get(discipline_id, 0.0) for u in unis]
    mean_standing = sum(standing) / len(standing) or 1.0
    uni = state.universities[uid]
    prestige_factor = max(0.0, uni.prestige_by_discipline.get(discipline_id, 0.0)) / mean_standing
    mean_funding = sum(state.universities[u].funding for u in unis) / len(unis) or 1.0
    funding_factor = uni.funding / mean_funding
    return min(
        1.0,
        ib.chair_growth_base
        * rep_factor ** ib.reputation_exponent
        * prestige_factor ** ib.prestige_exponent
        * funding_factor ** ib.funding_exponent,
    )


def year_end(state: GameState, content: Content) -> None:
    """New chairs, then the yearly decay of disciplines' public reputation."""
    ib = content.balance.institutions
    for uid in sorted(state.universities):
        uni = state.universities[uid]
        for d in sorted(content.disciplines):
            if sum(1 for ch in uni.chairs if ch.discipline_id == d) >= ib.max_chairs_per_discipline:
                continue
            if state.rng.bernoulli(chair_growth_chance(state, content, uid, d)):
                uni.chairs.append(Chair(discipline_id=d))
                n = sum(1 for ch in uni.chairs if ch.discipline_id == d)
                state.add_log(
                    f"{uni.name} founds a new chair of {content.disciplines[d].name} (now {n}).",
                    kind="institution",
                )
    for d in sorted(state.discipline_reputation):
        state.discipline_reputation[d] = round(state.discipline_reputation[d] * ib.reputation_decay, 4)