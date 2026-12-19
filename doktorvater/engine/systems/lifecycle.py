"""Aging, mortality and retirement. (Appointments to empty chairs live in ``students``.)"""

from __future__ import annotations

from .. import formulas as F
from ..content import Content
from ..model import Character, EventHook, GameState, Position


def vacate_positions(state: GameState, c: Character) -> list[tuple[str, int]]:
    """Free every chair this character holds. Returns (university id, chair index) pairs."""
    freed = []
    for uid in sorted(state.universities):
        for i, chair in enumerate(state.universities[uid].chairs):
            if chair.holder_id == c.id:
                chair.holder_id = None
                freed.append((uid, i))
    return freed


def die(state: GameState, content: Content, c: Character, cause: str | None = None) -> None:
    c.death_year = state.date.year
    if c.school_id is not None:
        state.school_deaths.append(c.id)  # D4.3: a deathbed reconciliation, at year end
    state.note_death()
    c.current_problem_id = None
    vacate_positions(state, c)
    for p in state.problems.values():
        p.progress_true.pop(c.id, None)
        p.progress_rumor.pop(c.id, None)
    # Unpublished work dies with its author (an executor might find it: a later event).
    for f in state.findings.values():
        if f.held and any(a.character_id == c.id for a in f.authors):
            f.held = False
            f.hold_until_term = None
    how = cause or "has died"
    state.add_log(f"{c.name} {how}, aged {c.age(state.date.year)}.", kind="death", character_ids=[c.id])
    state.event_hooks.append(EventHook(kind="death", roles={"deceased": c.id}))
    # Grief (10, M9.3): their teachers, and their friends.
    from . import stress
    from .relationships import friendship

    th = content.balance.relationships.friend_threshold
    for aid in c.advisor_ids:
        a = state.characters.get(aid)
        if a is not None and a.alive:
            stress.circumstance(state, content, a, "death_of_student", f"the death of {c.name}")
    for oid, rel in state.relations_of(c.id):
        if rel.friendship >= th:
            other = state.characters.get(oid)
            if other is not None and other.alive and other.id not in c.advisor_ids:
                stress.circumstance(state, content, other, "death_of_friend", f"the death of {c.name}")


def expire_modifiers(state: GameState, content: Content) -> None:
    """Temporary stat changes (grief, a scandal) wear off."""
    now = state.date.index
    lo, hi = content.balance.stats.min, content.balance.stats.max
    for c in state.living_characters():
        if not c.modifiers:
            continue
        keep = []
        for m in c.modifiers:
            if m.until_term <= now:
                c.stats_true.set(m.stat, min(hi, max(lo, c.stats_true.get(m.stat) - m.delta)))
            else:
                keep.append(m)
        c.modifiers = keep


def mortality(state: GameState, content: Content) -> None:
    m = content.balance.mortality
    for c in state.living_characters():
        p = F.per_term_probability(F.yearly_death_probability(c.age(state.date.year), m))
        if state.rng.bernoulli(p):
            die(state, content, c)  # the player's death is handled by the succession phase


def year_end(state: GameState, content: Content) -> None:
    if not state.date.is_year_end:
        return
    a = content.balance.aging
    nb = content.balance.npc
    for c in state.living_characters():
        for stat, delta in sorted(F.yearly_aging_deltas(c.age(state.date.year), a).items()):
            c.stats_true.set(stat, c.stats_true.get(stat) + delta)
    for c in state.living_characters():
        if c.id == state.player_character_id or c.position != Position.ORDINARIUS:
            continue
        if c.age(state.date.year) >= nb.retirement_age and state.rng.bernoulli(nb.retirement_chance):
            vacate_positions(state, c)
            c.position = Position.EMERITUS
            state.add_log(f"{c.name} retires and becomes emeritus.", kind="retirement", character_ids=[c.id])
