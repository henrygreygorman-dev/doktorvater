"""Aging, mortality, retirement, and (until M4) placeholder appointments to empty chairs."""

from __future__ import annotations

from .. import formulas as F
from ..characters import generate_character
from ..content import Content
from ..model import Character, GameOver, GameState, Position


def vacate_positions(state: GameState, c: Character) -> list[tuple[str, int]]:
    """Free every chair this character holds. Returns (university id, chair index) pairs."""
    freed = []
    for uid in sorted(state.universities):
        for i, chair in enumerate(state.universities[uid].chairs):
            if chair.holder_id == c.id:
                chair.holder_id = None
                freed.append((uid, i))
    return freed


def fill_empty_chairs(state: GameState, content: Content) -> None:
    """Placeholder until M4 (faculty scoring and lobbying): appoint a generated NPC."""
    nb = content.balance.npc
    for uid in sorted(state.universities):
        uni = state.universities[uid]
        for chair in uni.chairs:
            if chair.holder_id is not None:
                continue
            age = state.rng.randint(nb.replacement_age_min, nb.replacement_age_max)
            npc = generate_character(
                state,
                content,
                university=content.universities[uid],
                discipline_id=chair.discipline_id,
                position=Position.ORDINARIUS,
                birth_year=state.date.year - age,
            )
            npc.prestige = round(state.rng.uniform(5.0, 20.0), 1)
            state.characters[npc.id] = npc
            chair.holder_id = npc.id
            state.add_log(
                f"{npc.name} is appointed to the chair of {content.disciplines[chair.discipline_id].name} at {uni.name}.",
                kind="appointment",
                character_ids=[npc.id],
            )


def die(state: GameState, content: Content, c: Character) -> None:
    c.death_year = state.date.year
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
    state.add_log(f"{c.name} has died, aged {c.age(state.date.year)}.", kind="death", character_ids=[c.id])


def mortality(state: GameState, content: Content) -> None:
    m = content.balance.mortality
    for c in state.living_characters():
        p = F.per_term_probability(F.yearly_death_probability(c.age(state.date.year), m))
        if state.rng.bernoulli(p):
            die(state, content, c)
            if c.id == state.player_character_id:
                # M2 adds succession; for now the lineage ends with its founder.
                state.game_over = GameOver(reason="extinction", term_index=state.date.index)
                state.add_log("With no heir, the lineage ends.", kind="milestone", character_ids=[c.id])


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
