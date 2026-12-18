"""Character generation."""

from __future__ import annotations

from .content import Content, UniversityDef
from .model import HIDDEN_STATS, STAT_NAMES, Character, Estimate, GameState, Position, Stats


def _clip(x: float, lo: float, hi: float) -> float:
    return min(hi, max(lo, x))


def roll_stats(state: GameState, content: Content, background_id: str) -> Stats:
    s = content.balance.stats
    bg = content.backgrounds[background_id]
    values = {}
    for name in STAT_NAMES:
        base = state.rng.normal(s.mean, s.sd) + bg.stat_mods.get(name, 0.0)
        values[name] = round(_clip(base, s.min, s.max), 2)
    return Stats(**values)


def pick_traits(state: GameState, content: Content, origin: str | None = None) -> tuple[list[str], list[str]]:
    """Two or three traits, never both halves of an opposed pair, occasionally one rare trait.

    Traits with an ``independent_chance`` (prejudices) are rolled on their own.
    """
    rng = state.rng
    common = sorted(t.id for t in content.traits.values() if not t.rare)
    rare = sorted(t.id for t in content.traits.values() if t.rare and not t.independent_chance and not t.acquired)
    n = 2 if rng.random() < 0.6 else 3
    chosen: list[str] = []
    while len(chosen) < n:
        t = rng.choice(common)
        opp = content.traits[t].opposite
        if t not in chosen and opp not in chosen:
            chosen.append(t)
    if rare and rng.random() < 0.12:
        chosen.append(rng.choice(rare))
    for t in sorted(content.traits.values(), key=lambda t: t.id):
        if t.independent_chance and origin not in t.excluded_origins and rng.random() < t.independent_chance:
            chosen.append(t.id)
    visible, hidden = [], []
    for t in chosen:
        (hidden if rng.random() < content.traits[t].hidden_chance else visible).append(t)
    return visible, hidden


def generate_character(
    state: GameState,
    content: Content,
    *,
    university: UniversityDef,
    discipline_id: str,
    position: Position,
    birth_year: int,
    sex: str = "male",
) -> Character:
    """Generate an NPC drawn from a university's catchment."""
    rng = state.rng

    origins = sorted(university.catchment_origin)
    origin = rng.weighted_choice(origins, [university.catchment_origin[o] for o in origins])
    group = content.name_groups[origin]

    religions = sorted(group.religions)
    religion = rng.weighted_choice(religions, [university.catchment_religion.get(r, 0.5) for r in religions])

    bgs = sorted(
        b.id
        for b in content.backgrounds.values()
        if (b.religions is None or religion in b.religions) and (b.sexes is None or sex in b.sexes)
    )
    background = rng.weighted_choice(
        bgs, [content.backgrounds[b].weight * university.catchment_background.get(b, 1.0) for b in bgs]
    )
    bg = content.backgrounds[background]

    given = rng.choice(group.male if sex == "male" else group.female)
    name = f"{given} {rng.choice(group.surnames)}"

    ideologies = sorted(
        i.id for i in content.ideologies.values() if i.religions is None or religion in i.religions
    )
    ideology = rng.weighted_choice(ideologies, [content.ideologies[i].weight for i in ideologies])

    stats = roll_stats(state, content, background)
    visible, hidden = pick_traits(state, content, origin)
    sig = content.balance.estimates.signal_sd
    estimate = {
        s: Estimate(mean=round(stats.get(s) + rng.normal(0.0, sig), 2), sd=sig) for s in HIDDEN_STATS
    }

    vulnerability = 0.35
    if content.stress is not None:  # hidden; higher for the Melancholic (10, M9.3)
        vb = content.stress.vulnerability
        vulnerability = rng.normal(vb["mean"], vb["sd"])
        if "melancholic" in visible or "melancholic" in hidden:
            vulnerability += vb["melancholic_bonus"]
        vulnerability = round(_clip(vulnerability, 0.0, 1.0), 3)

    return Character(
        id=state.new_id("c"),
        name=name,
        birth_year=birth_year,
        vulnerability=vulnerability,
        sex=sex,  # type: ignore[arg-type]
        registered_religion=religion,
        background=background,
        origin=origin,
        university_id=university.id,
        position=position,
        discipline_id=discipline_id,
        stats_true=stats,
        stats_estimate=estimate,
        traits=visible,
        hidden_traits=hidden,
        ideology=ideology,
        conviction=round(rng.uniform(0.0, 1.0), 2),
        romantic_axis=round(_clip(rng.normal(bg.romantic_drift, 0.35), -1.0, 1.0), 2),
        money=bg.capital,
        private_income=bg.private_income,
    )
