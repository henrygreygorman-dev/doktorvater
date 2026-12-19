"""Natural history collections (12, D6.2).

A collection is stored time: an equipment kind (``fields.yaml`` names it, usually ``collection``) whose levels grow
with care, with what expeditions ship home and with gifts, and are lost to fire and neglect. Its levels multiply
research on natural history programs like any apparatus, gate problems that need specimens (``min_equipment``),
and make re-examining a specimen sharper (doubt.reading_sigma).

Each university keeps a fractional ``collection_care``: at +1 a level is added, at -1 one is lost.
"""

from __future__ import annotations

from ..content import Content
from ..model import Character, GameState, Position

_POSTS = (Position.ORDINARIUS, Position.EXTRAORDINARIUS, Position.PRIVATDOZENT, Position.EMERITUS)


def settings(content: Content):  # type: ignore[no-untyped-def]
    return content.fields.collections


def kind(content: Content) -> str | None:
    k = settings(content).kind
    return k if k in content.equipment else None


def level(state: GameState, content: Content, university_id: str | None) -> int:
    k = kind(content)
    if k is None or university_id is None or university_id not in state.universities:
        return 0
    return int(state.universities[university_id].equipment.get(k, 0))


def _naturalists(state: GameState, content: Content) -> dict[str, list[Character]]:
    disc = set(settings(content).disciplines)
    out: dict[str, list[Character]] = {}
    for c in state.living_characters():
        if c.university_id and c.discipline_id in disc and c.position in _POSTS:
            out.setdefault(c.university_id, []).append(c)
    return out


def add_care(state: GameState, content: Content, university_id: str | None, amount: float) -> None:
    if kind(content) is None or university_id is None or university_id not in state.universities:
        return
    u = state.universities[university_id]
    u.collection_care += amount


def on_trip_end(state: GameState, content: Content, lead: Character, finds: int, windfalls: int) -> None:
    """What an expedition ships home goes into the leader's university's collection."""
    s = settings(content)
    if lead.discipline_id in s.disciplines and (finds or windfalls):
        add_care(state, content, lead.university_id, s.per_find * finds + s.per_windfall * windfalls)


def year_end(state: GameState, content: Content) -> None:
    k = kind(content)
    if k is None:
        return
    s = settings(content)
    rng = state.rng
    year = state.date.year
    eq = content.equipment[k]
    by_uni = _naturalists(state, content)
    player = state.player
    for uid in sorted(state.universities):
        u = state.universities[uid]
        lvl = int(u.equipment.get(k, 0))
        people = by_uni.get(uid, [])
        if people:
            u.collection_care += s.care_per_naturalist * len(people)
        elif lvl > 0:
            u.collection_care -= s.neglect
        name = content.universities[uid].name_in(year)
        if lvl > 0 and rng.bernoulli(s.fire_chance):
            lost = max(1, lvl // 2)
            state.tier_counts["collection_fires"] = state.tier_counts.get("collection_fires", 0) + 1
            u.equipment[k] = lvl - lost
            u.collection_care = min(u.collection_care, 0.0)
            mine = player is not None and player.university_id == uid
            state.add_log(f"Fire in the natural history cabinet at {name}: {lost} of its {lvl} rooms of specimens are lost.",
                          kind="notable" if not mine else "career", character_ids=[player.id] if mine else [])
            continue
        if people and lvl < eq.max_level and rng.bernoulli(s.gift_chance):
            u.collection_care += 1.0
            state.tier_counts["collection_gifts"] = state.tier_counts.get("collection_gifts", 0) + 1
            state.add_log(f"A collector's widow leaves the cabinet at {name} his herbarium and his cases of insects.",
                          kind="notable")
        while u.collection_care >= 1.0 and lvl < eq.max_level:
            u.collection_care -= 1.0
            lvl += 1
        while u.collection_care <= -1.0 and lvl > 0:
            u.collection_care += 1.0
            lvl -= 1
        u.collection_care = max(-1.0, min(1.0, u.collection_care))
        u.equipment[k] = lvl


def sigma_factor(state: GameState, content: Content, c: Character, discipline_id: str) -> float:
    """Re-examining the type specimen: a collection at hand makes a reading of natural history sharper."""
    s = settings(content)
    if discipline_id not in s.disciplines:
        return 1.0
    return 1.0 / (1.0 + s.sigma_per_level * level(state, content, c.university_id))
