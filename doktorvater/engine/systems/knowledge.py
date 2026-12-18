"""What the player character knows about other people, and how they know it (10, M9.1).

Knowledge is kept for the player character only (NPCs don't need it). Each fact
records its source and how far to trust it. A trait becomes known only when it
visibly drives behaviour the player could see, and the fact keeps the evidence:
"Combative: refuted Weber's result, 1842." Without evidence, traits aren't shown.

Sources: advising and examination (your own students), collaboration,
colleagues at your university, letters and visits, the public record, rumor
(second-hand, through a named correspondent, sometimes wrong) and inheritance
(an heir takes over the old player character's knowledge at half reliability).
"""

from __future__ import annotations

from ..content import Content
from ..model import Character, Fact, GameState, Position
from .relationships import friendship

ACADEMIC = (Position.PRIVATDOZENT, Position.EXTRAORDINARIUS, Position.ORDINARIUS, Position.EMERITUS)

# How far each source is to be trusted, by default.
RELIABILITY = {
    "advised": 0.95, "examination": 0.6, "collaborated": 0.85, "colleague": 0.75, "letter": 0.8, "visit": 0.9,
    "public": 0.9, "rumor": 0.5, "inherited": 0.5,
}
COLLEAGUE_TRAIT_CHANCE = 0.3  # a year at the same university: chance to see one more trait of each colleague
ADVISING_TRAIT_CHANCE = 0.25  # a term advising a student: chance to see one more trait
RUMOR_CHANCE = 0.5  # per close correspondent per year: they pass something on
RUMOR_WRONG_CHANCE = 0.35  # a rival's account of a rival: the opposite trait
INHERIT_FACTOR = 0.5


def facts(state: GameState, subject_id: str) -> list[Fact]:
    return state.knowledge.get(subject_id, [])


def fact(state: GameState, subject_id: str, kind: str, key: str) -> Fact | None:
    return next((f for f in facts(state, subject_id) if f.kind == kind and f.key == key), None)


def learn(state: GameState, subject_id: str, kind: str, key: str, value, source: str, *,  # type: ignore[no-untyped-def]
          reliability: float | None = None, evidence: str | None = None, via_id: str | None = None) -> bool:
    """Record a fact unless a better one is known. Returns True if it is new or better."""
    if subject_id == state.player_character_id or subject_id not in state.characters:
        return False
    r = round(RELIABILITY[source] if reliability is None else reliability, 3)
    have = state.knowledge.setdefault(subject_id, [])
    old = next((f for f in have if f.kind == kind and f.key == key), None)
    if old is not None:
        if old.reliability > r and old.value == value:
            return False
        if old.reliability > r + 0.2:  # a much better account isn't displaced by a worse one
            return False
        have.remove(old)
    have.append(Fact(subject_id=subject_id, kind=kind, key=key, value=value, source=source,  # type: ignore[arg-type]
                     via_id=via_id, term=state.date.index, reliability=r, evidence=evidence))
    return True


# --- traits -----------------------------------------------------------------------------------


def known_traits(state: GameState, subject_id: str) -> list[Fact]:
    """Traits the player believes the subject has (true or not), most reliable first."""
    return sorted((f for f in facts(state, subject_id) if f.kind == "trait" and f.value is True),
                  key=lambda f: (-f.reliability, f.key))


def known_trait_ids(state: GameState, c: Character) -> list[str]:
    """What the player sees of someone's character. The player knows their own visible traits."""
    if c.id == state.player_character_id:
        return list(c.traits)
    return [f.key for f in known_traits(state, c.id)]


def has(c: Character, trait: str) -> bool:
    return trait in c.traits or trait in c.hidden_traits


def observe(state: GameState, c: Character, trait: str, source: str, evidence: str | None = None,
            reliability: float | None = None, via_id: str | None = None) -> bool:
    """The player sees ``trait`` at work in ``c`` (only if they have it, and the player is alive to see it)."""
    if not state.player.alive or not has(c, trait):
        return False
    return learn(state, c.id, "trait", trait, True, source, reliability=reliability, evidence=evidence, via_id=via_id)


def observe_some_trait(state: GameState, c: Character, source: str, evidence: str | None = None,
                       include_hidden: bool = False, reliability: float | None = None) -> str | None:
    """Learn one trait of ``c`` the player doesn't know yet (visible ones; hidden ones if ``include_hidden``)."""
    known = {f.key for f in known_traits(state, c.id)}
    pool = [t for t in c.traits if t not in known]
    if include_hidden:
        pool += [t for t in c.hidden_traits if t not in known]
    if not pool:
        return None
    t = state.rng.choice(sorted(pool))
    observe(state, c, t, source, evidence, reliability)
    return t


def public_act(state: GameState, c: Character, text: str, traits: list[str] | None = None) -> None:
    """Something done in public: on the record, and evidence for any of ``traits`` the character has."""
    if not state.player.alive or c.id == state.player_character_id:
        return
    learn(state, c.id, "act", f"{state.date.index}:{text[:40]}", text, "public")
    for t in traits or []:
        observe(state, c, t, "public", evidence=text)


# --- yearly ------------------------------------------------------------------------------------


def year_end(state: GameState, content: Content) -> None:
    """Colleagues at the player's university show more of themselves; correspondents pass on news."""
    p = state.player
    if not p.alive:
        return
    year = state.date.year
    rng = state.rng
    if p.university_id is not None:
        for c in sorted(state.living_characters(), key=lambda x: x.id):
            if c.id == p.id or c.university_id != p.university_id or c.position not in ACADEMIC:
                continue
            if rng.bernoulli(COLLEAGUE_TRAIT_CHANCE):
                observe_some_trait(state, c, "colleague", evidence=f"a colleague at {state.universities[p.university_id].name}, {year}")
    _rumors(state, content)


def _rumors(state: GameState, content: Content) -> None:
    """A friend who corresponds with you tells you about someone else in the field: a trait, or what they're on."""
    p = state.player
    if p.correspond_months <= 0:
        return
    rng = state.rng
    rb = content.balance.relationships
    friends = sorted(cid for cid in _friend_ids(state, p.id, rb.friend_threshold) if state.characters[cid].alive)
    for fid in friends:
        if not rng.bernoulli(RUMOR_CHANCE):
            continue
        friend = state.characters[fid]
        others = sorted(
            c.id for c in state.living_characters()
            if c.id not in (p.id, fid) and c.discipline_id == friend.discipline_id and c.position in ACADEMIC
            and (c.traits or c.hidden_traits)
        )
        if not others:
            continue
        subject = state.characters[rng.choice(others)]
        traits = sorted(subject.traits)
        if not traits:
            continue
        t = rng.choice(traits)
        rival = friendship(state, fid, subject.id) <= rb.rival_threshold
        opposite = content.traits[t].opposite if t in content.traits else None
        if rival and opposite and rng.bernoulli(RUMOR_WRONG_CHANCE):
            # A rival's account of a rival: wrong, and believed at rumor's reliability.
            learn(state, subject.id, "trait", opposite, True, "rumor", via_id=fid,
                  evidence=f"so {friend.name} writes, {state.date.year}")
        else:
            learn(state, subject.id, "trait", t, True, "rumor", via_id=fid,
                  evidence=f"so {friend.name} writes, {state.date.year}")


def _friend_ids(state: GameState, cid: str, threshold: float) -> list[str]:
    out = []
    for key, rel in state.relationships.items():
        a, b = key.split("|")
        if cid in (a, b) and rel.friendship >= threshold:
            out.append(b if a == cid else a)
    return out


# --- succession -------------------------------------------------------------------------------


def seed(state: GameState, content: Content, pc: Character) -> None:
    """What a character knows on becoming the player character, from their own history (not counting inheritance):
    their advisor and fellow students, their own students, their colleagues."""
    for aid in pc.advisor_ids:
        a = state.characters.get(aid)
        if a is not None:
            for t in a.traits:
                learn(state, a.id, "trait", t, True, "advised", evidence=f"{pc.name}'s own teacher")
    for c in state.living_characters():
        if c.id == pc.id:
            continue
        if pc.id in c.advisor_ids:
            for t in c.traits:
                learn(state, c.id, "trait", t, True, "advised", evidence=f"{pc.name}'s student")
        elif c.university_id is not None and c.university_id == pc.university_id and c.position in ACADEMIC:
            for t in c.traits:
                if state.rng.bernoulli(0.5):
                    learn(state, c.id, "trait", t, True, "colleague",
                          evidence=f"a colleague at {state.universities[c.university_id].name}")


def inherit(state: GameState, content: Content, old: Character, heir: Character) -> None:
    """The heir starts from their own history, then takes over the old player character's knowledge at half
    reliability, keeping whichever is better per fact."""
    old_facts = state.knowledge
    state.knowledge = {}
    seed(state, content, heir)
    # What the heir knows of their old teacher is first-hand.
    for t in old.traits:
        learn(state, old.id, "trait", t, True, "advised", evidence=f"{heir.name}'s own teacher")
    for sid in sorted(old_facts):
        if sid == heir.id:
            continue
        for f in old_facts[sid]:
            learn(state, sid, f.kind, f.key, f.value, "inherited", reliability=f.reliability * INHERIT_FACTOR,
                  evidence=f.evidence, via_id=old.id)
