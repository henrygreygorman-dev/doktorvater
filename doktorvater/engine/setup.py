"""Creating a new game from content and a seed."""

from __future__ import annotations

from .calendar import GameDate, Term
from .characters import generate_character
from .content import Content
from .model import Chair, Character, Estimate, GameState, Position, Stats, University
from .systems import awareness, knowledge, offices, problems
from .turn import prepare_next_term


def build_university(content: Content, u, year: int) -> University:  # type: ignore[no-untyped-def]
    return University(
        id=u.id,
        name=u.name_in(year),
        state=u.state,
        prestige_by_discipline={d: u.prestige_by_discipline.get(d, 0.0) for d in sorted(content.disciplines)},
        funding=u.funding,
        chairs=[Chair(discipline_id=d) for d in u.chairs],
        equipment=dict(sorted(u.equipment.items())),
    )


def _build_universities(content: Content, year: int) -> dict[str, University]:
    out: dict[str, University] = {}
    for u in content.universities.values():
        if u.founded is not None and u.founded > year:
            continue  # founded later (institutions.found_and_rename)
        out[u.id] = University(
            id=u.id,
            name=u.name_in(year),
            state=u.state,
            prestige_by_discipline={d: u.prestige_by_discipline.get(d, 0.0) for d in sorted(content.disciplines)},
            funding=u.funding,
            chairs=[Chair(discipline_id=d) for d in u.chairs],
            equipment=dict(sorted(u.equipment.items())),
        )
    return out


def _make_founder(state: GameState, content: Content) -> Character:
    f = content.scenario.founder
    stats = Stats(**f.stats)
    bg = content.backgrounds[f.background]
    return Character(
        id=state.new_id("c"),
        name=f.name,
        birth_year=f.birth_year,
        sex=f.sex,  # type: ignore[arg-type]
        registered_religion=f.registered_religion,
        background=f.background,
        origin=f.origin,
        university_id=f.university_id,
        position=f.position,
        discipline_id=f.discipline_id,
        stats_true=stats,
        # The world's view of the founder: an established scholar, fairly well known.
        stats_estimate={"insight": Estimate(mean=stats.insight, sd=2.0), "rigor": Estimate(mean=stats.rigor, sd=2.0)},
        traits=list(f.traits),
        ideology=f.ideology,
        conviction=f.conviction,
        romantic_axis=f.romantic_axis,
        prestige=f.prestige,
        money=f.money,
        private_income=bg.private_income,
        allocation=dict(content.balance.default_allocation),
    )


def new_game(content: Content, seed: int) -> GameState:
    sc = content.scenario
    state = GameState(
        content_fingerprint=content.fingerprint,
        seed=seed,
        date=GameDate(year=sc.start_year, term=Term.WINTER),
        player_character_id="",
        lineage_root_id="",
    )
    state.universities = _build_universities(content, sc.start_year)

    founder = _make_founder(state, content)
    state.characters[founder.id] = founder
    state.player_character_id = founder.id
    state.player_history = [founder.id]
    state.lineage_root_id = founder.id

    # Seat the founder, then fill every other chair with an NPC ordinarius.
    home = state.universities[founder.university_id]
    for chair in home.chairs:
        if chair.discipline_id == founder.discipline_id and chair.holder_id is None:
            chair.holder_id = founder.id
            break

    lo, hi = sc.npc_ordinarius_age
    for uid in sorted(state.universities):
        uni = state.universities[uid]
        for chair in uni.chairs:
            if chair.holder_id is not None:
                continue
            age = state.rng.randint(lo, hi)
            npc = generate_character(
                state,
                content,
                university=content.universities[uid],
                discipline_id=chair.discipline_id,
                position=Position.ORDINARIUS,
                birth_year=sc.start_year - age,
            )
            npc.prestige = round(state.rng.uniform(5.0, 30.0), 1)
            npc.allocation = dict(content.balance.default_allocation)
            state.characters[npc.id] = npc
            chair.holder_id = npc.id

    state.add_log(
        f"{founder.name} holds the chair of {content.disciplines[founder.discipline_id].name} at {home.name}.",
        kind="milestone",
        character_ids=[founder.id],
    )
    problems.instantiate_programs(state, content)
    offices.setup(state, content)  # editors for the journals that exist; academies half full
    for cid in sorted(state.characters):  # established scholars know much of their field (04 "Finding problems")
        awareness.seed(state, content, state.characters[cid])
    knowledge.seed(state, content, founder)  # the founder knows their colleagues (10, M9.1)
    prepare_next_term(state, content)
    return state
