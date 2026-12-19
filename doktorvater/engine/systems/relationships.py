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
    people = state.living_in(*ACADEMIC)
    p = state.player
    if p.alive and p.position not in ACADEMIC:
        people = sorted([*people, p], key=lambda c: c.id)
    for c in people:
        if True:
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
    bigots = {t for t, d in content.traits.items() if d.bigotry is not None}
    same, opposed, familiar = rb.same_ideology_drift, rb.opposed_ideology_drift, rb.familiarity_drift
    friction = _friction(state, content)
    for uid in sorted(by_uni):
        people = by_uni[uid]
        biased = {c.id for c in people if bigots.intersection(c.traits) or bigots.intersection(c.hidden_traits)}
        for a, b in itertools.combinations(people, 2):
            ia, ib = a.ideology, b.ideology
            if ia == ib:
                d = same
            elif ib in opposes.get(ia, ()) or ia in opposes.get(ib, ()):
                d = opposed
            else:
                d = familiar
            if a.id in biased or b.id in biased:
                d += sum(x.colleague_drift for x in rules.bigotry(content, a, b))
                d += sum(x.colleague_drift for x in rules.bigotry(content, b, a))
            if friction is not None:
                d -= friction(a, b)
            change(state, a.id, b.id, d)
    chars = state.characters
    rels = state.relationships
    recluse_decay = (rb.distance_decay * float(content.stress.coping["recluse_distance_decay"])
                     if content.stress is not None else rb.distance_decay)
    from . import dyads

    pid = state.player_character_id
    player_pair = bool(state.contact)
    for key, rel in list(rels.items()):  # (each pair on its own: the order does not matter)
        a_id, b_id = key.split("|")
        a, b = chars.get(a_id), chars.get(b_id)
        if a is None or b is None or a.death_year is not None or b.death_year is not None:
            del rels[key]
            continue
        if a.university_id != b.university_id:
            letters = min(1.0, max(a.correspond_months, b.correspond_months))
            decay = recluse_decay if ("recluse" in a.traits or "recluse" in b.traits) else rb.distance_decay
            if player_pair and (a_id == pid or b_id == pid) and dyads.holds(state, content, a_id, b_id):
                decay *= content.advising.contact.hold_decay  # D5.2: the player kept in touch
            rel.friendship = round(rel.friendship * (1.0 - decay + rb.correspondence_retention * letters), 3)
        if abs(rel.friendship) < rb.prune_below and not rel.history:
            del rels[key]


def _friction(state: GameState, content: Content):  # type: ignore[no-untyped-def]
    """D1.3: colleagues far apart on the currents running warm drift apart (friends feel it less). None if no
    current is warm enough this year."""
    from . import currents

    s = content.current_settings
    temps = currents.temperatures(state, content)
    warm = [(cid, (t / 100.0) ** 2) for cid, t in sorted(temps.items()) if t >= s.friction_min_temperature]
    if not warm or s.friction <= 0:
        return None
    cache: dict[str, tuple[float, ...]] = {}
    rels = state.relationships
    friend = content.balance.relationships.friend_threshold

    def pos(c: Character) -> tuple[float, ...]:
        v = cache.get(c.id)
        if v is None:
            v = cache[c.id] = tuple(currents.position(content, c, cid) for cid, _ in warm)
        return v

    def f(a: Character, b: Character) -> float:
        pa, pb = pos(a), pos(b)
        d = s.friction * sum(w * abs(x - y) for (_, w), x, y in zip(warm, pa, pb))
        rel = rels.get(relationship_key(a.id, b.id))
        if rel is not None and rel.friendship >= friend:
            d *= s.friend_shelter
        return d

    return f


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
            rels = state.relationships
            for other, k in state.relation_keys(cid).items():  # (same as testing every pair: absent pairs are 0)
                if other not in here or k not in rels:
                    continue
                f = rels[k].friendship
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


def bond_news(state: GameState, content: Content) -> None:
    """Once a term: tell the player of friendships and rivalries made or ended since the last time."""
    p = state.player
    rb = content.balance.relationships
    before = state.player_bonds
    held = before or {}
    slack = 10.0  # a bond already told of lasts until the friendship moves this far back (no flicker at the line)
    now: dict[str, str] = {}
    for oid, rel in state.relations_of(p.id):
        o = state.characters.get(oid)
        if o is None or not o.alive:
            continue
        f = rel.friendship
        if f >= rb.friend_threshold - (slack if held.get(oid) == "friend" else 0.0):
            now[oid] = "friend"
        elif f <= rb.rival_threshold + (slack if held.get(oid) == "rival" else 0.0):
            now[oid] = "rival"
    if before is None or state.player_bonds_of != p.id or not p.alive:
        state.player_bonds, state.player_bonds_of = now, p.id  # a new start, or a new player: nothing to tell
        return
    lines: list[str] = []
    for oid in sorted(set(now) | set(before)):
        o = state.characters.get(oid)
        if o is None or not o.alive:
            continue
        was, is_ = before.get(oid), now.get(oid)
        if was == is_:
            continue
        rel = state.relationship(p.id, oid)
        why = f" ({rel.history[-1]})" if rel.history else ""
        who = f"{o.name}, {_where(state, o)}"
        if is_ == "friend":
            lines.append(f"You and {who}, have become friends{why}.")
        elif is_ == "rival":
            lines.append(f"{who}, is now your rival{why}.")
        elif was == "friend":
            lines.append(f"Your friendship with {o.name} has cooled.")
        else:
            lines.append(f"{o.name} is no longer your rival.")
    state.player_bonds, state.player_bonds_of = now, p.id
    if lines:
        from .research import _notice

        _notice(state, "Friends and rivals:\n" + "\n".join(f"\u2022 {x}" for x in lines))
        state.add_log(" ".join(lines), kind="relationship", character_ids=[p.id] + sorted(set(now) ^ set(before)))


def _where(state: GameState, c: Character) -> str:
    uni = state.universities.get(c.university_id or "")
    return f"{c.position.value} at {uni.name}" if uni is not None else "outside the universities"
