"""Friendships and rivalries that move on their own (08 "Relationships", 05 "Friends and collaborators").

- Colleagues at the same university drift together if they share an
  ideology, apart if their ideologies are opposed, and slowly warm otherwise.
- Friendships at a distance fade unless kept up by letters.
- Cultivating builds friendships with colleagues at your university;
  correspondence builds them with people in your field elsewhere.
- In research, an active rival in your program keeps you sharp, and a friend
  in it shares ideas.
"""

from __future__ import annotations

import itertools

from ..content import Content
from ..model import ActionType, Character, GameState, Position, relationship_key
from . import rules
from .budget import TermBudget

IRASCIBLE_LOSS = 1.5  # stress.yaml coping.irascible_friendship_loss (kept here: change() has no content)
ACADEMIC = (Position.PRIVATDOZENT, Position.EXTRAORDINARIUS, Position.ORDINARIUS, Position.EMERITUS)


def friendship(state: GameState, a: str, b: str) -> float:
    if a == b:
        return 0.0
    rel = state.relationships.get(relationship_key(a, b))
    return rel.friendship if rel is not None else 0.0


def close_to_player(state: GameState, c: Character) -> bool:
    """Someone the player is close to by work: their own student, a student they advised, or a character they played."""
    return (state.player_character_id in c.advisor_ids or c.months_advised_by_player > 0
            or c.id in state.player_history)


def matters_to_player(state: GameState, content: Content, c: Character) -> bool:
    """The player themself, someone close to them, or a friend or rival (10, Phase 0.1)."""
    if c.id == state.player_character_id or close_to_player(state, c):
        return True
    ab = content.balance.appointments
    f = friendship(state, state.player_character_id, c.id)
    return f >= ab.prompt_friendship or f <= ab.prompt_rivalry


def change(state: GameState, a: str, b: str, delta: float) -> None:
    if a == b or delta == 0:
        return
    if delta < 0:  # the Irascible fall out more easily (10, M9.3)
        ca, cb = state.characters.get(a), state.characters.get(b)
        if any(x is not None and "irascible" in x.traits for x in (ca, cb)):
            delta *= IRASCIBLE_LOSS
    rel = state.relationship(a, b)
    rel.friendship = round(max(-100.0, min(100.0, rel.friendship + delta)), 3)


def academics_by(state: GameState) -> tuple[dict[str, list[Character]], dict[str, list[Character]]]:
    """Living academics (Privatdozent and up) by university and by discipline, in id order."""
    by_uni: dict[str, list[Character]] = {}
    by_disc: dict[str, list[Character]] = {}
    for c in state.living_characters():
        if c.position in ACADEMIC or c.id == state.player_character_id:
            if c.university_id is not None:
                by_uni.setdefault(c.university_id, []).append(c)
            by_disc.setdefault(c.discipline_id, []).append(c)
    return by_uni, by_disc


def term_update(state: GameState, content: Content, budgets: dict[str, TermBudget]) -> None:
    """Cultivation and correspondence make friends."""
    rb = content.balance.relationships
    by_uni, by_disc = academics_by(state)
    rng = state.rng
    for cid in sorted(budgets):
        c = state.characters[cid]
        if not c.alive:
            continue
        charm = c.stats_true.charm / 10.0
        cult = budgets[cid].months.get(ActionType.CULTIVATE, 0.0)
        if cult > 0 and c.university_id is not None:
            pool = [x for x in by_uni.get(c.university_id, []) if x.id != c.id]
            for other in rng.sample(pool, min(rb.cultivate_contacts, len(pool))):
                change(state, c.id, other.id, rb.cultivate_friendship_per_month * cult * charm)
        corr = budgets[cid].months.get(ActionType.CORRESPOND, 0.0)
        if corr > 0:
            pool = [x for x in by_disc.get(c.discipline_id, []) if x.id != c.id and x.university_id != c.university_id]
            for other in rng.sample(pool, min(rb.correspond_contacts, len(pool))):
                change(state, c.id, other.id, rb.correspond_friendship_per_month * corr * charm)


def year_end(state: GameState, content: Content) -> None:
    """Drift among colleagues, fading at a distance, and pruning of the irrelevant."""
    rb = content.balance.relationships
    by_uni, _ = academics_by(state)
    opposes = {i.id: set(i.opposes) for i in content.ideologies.values()}
    for uid in sorted(by_uni):
        for a, b in itertools.combinations(by_uni[uid], 2):
            if a.ideology == b.ideology:
                d = rb.same_ideology_drift
            elif b.ideology in opposes.get(a.ideology, ()) or a.ideology in opposes.get(b.ideology, ()):
                d = rb.opposed_ideology_drift
            else:
                d = rb.familiarity_drift
            d += sum(x.colleague_drift for x in rules.bigotry(content, a, b))
            d += sum(x.colleague_drift for x in rules.bigotry(content, b, a))
            change(state, a.id, b.id, d)
    for key in sorted(state.relationships):
        a_id, b_id = key.split("|")
        a, b = state.characters.get(a_id), state.characters.get(b_id)
        rel = state.relationships[key]
        if a is None or b is None or not a.alive or not b.alive:
            del state.relationships[key]
            continue
        if a.university_id != b.university_id:
            letters = min(1.0, max(a.correspond_months, b.correspond_months))
            decay = rb.distance_decay
            if content.stress is not None and ("recluse" in a.traits or "recluse" in b.traits):
                decay *= float(content.stress.coping["recluse_distance_decay"])
            rel.friendship = round(rel.friendship * (1.0 - decay + rb.correspondence_retention * letters), 3)
        if abs(rel.friendship) < rb.prune_below and not rel.history:
            del state.relationships[key]


def program_multipliers(state: GameState, content: Content, research_months: dict[str, float]) -> dict[str, float]:
    """Research speed from friends and rivals active in the same program this term."""
    rb = content.balance.relationships
    workers: dict[str, list[str]] = {}
    for cid in sorted(research_months):
        c = state.characters[cid]
        p = state.problems.get(c.current_problem_id or "")
        if p is not None and research_months[cid] > 0:
            workers.setdefault(p.program_id, []).append(cid)
    out: dict[str, float] = {}
    for prog in sorted(workers):
        ids = workers[prog]
        here = set(ids)
        for cid in ids:
            rivals = friends = 0
            for other, rel in state.relations_of(cid):  # (same as testing every pair: absent pairs are 0)
                if other == cid or other not in here:
                    continue
                f = rel.friendship
                if f <= rb.rival_threshold:
                    rivals += 1
                elif f >= rb.friend_threshold:
                    friends += 1
            out[cid] = (
                1.0
                + min(rb.rival_research_cap, rivals * rb.rival_research_bonus)
                + min(rb.friend_research_cap, friends * rb.friend_research_bonus)
            )
    return out
