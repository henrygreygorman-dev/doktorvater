"""Creating a new game from content and a seed."""

from __future__ import annotations

from .calendar import GameDate, Term
from .characters import generate_character
from .content import Bookmark, Content, FounderDef
from .model import Chair, Character, Estimate, GameState, Position, Stats, University
from .rng import GameRng
from .systems import awareness, disciplines, knowledge, offices, problems, relationships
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


def _make_founder(state: GameState, content: Content, f: FounderDef | None = None) -> Character:
    f = f or content.scenario.founder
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


def new_game(content: Content, seed: int, bookmark_id: str | None = None) -> GameState:
    """A new game at the scenario's start. A bookmark in start_year swaps in its founder; later bookmarks need a
    world played up to their year first (``doktorvater.bookmarks.start``, which ends in ``seat_founder``)."""
    sc = content.scenario
    bm = sc.bookmark(bookmark_id)
    if bm is not None and bm.year > sc.start_year:
        raise ValueError(f"bookmark {bm.id} starts in {bm.year}: use doktorvater.bookmarks.start")
    state = GameState(
        content_fingerprint=content.fingerprint,
        seed=seed,
        date=GameDate(year=sc.start_year, term=Term.WINTER),
        player_character_id="",
        lineage_root_id="",
    )
    state.universities = _build_universities(content, sc.start_year)

    founder = _make_founder(state, content, bm.founder if bm is not None else None)
    state.characters[founder.id] = founder
    state.bookmark_id = bm.id if bm is not None else None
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
    disciplines.setup(state, content)
    problems.instantiate_programs(state, content)
    offices.setup(state, content)  # editors for the journals that exist; academies half full
    for cid in sorted(state.characters):  # established scholars know much of their field (04 "Finding problems")
        awareness.seed(state, content, state.characters[cid])
    knowledge.seed(state, content, founder)  # the founder knows their colleagues (10, M9.1)
    prepare_next_term(state, content)
    return state


def _seat(state: GameState, c: Character) -> None:
    """Give an ordinarius founder a chair at their university: an empty one, else one founded for them."""
    if c.position != Position.ORDINARIUS or c.university_id is None:
        return
    uni = state.universities[c.university_id]
    idx = next((i for i, ch in enumerate(uni.chairs)
                if ch.discipline_id == c.discipline_id and ch.holder_id is None and ch.rank == "ordinarius"), None)
    if idx is None:
        uni.chairs.append(Chair(discipline_id=c.discipline_id, rank="ordinarius"))
        idx = len(uni.chairs) - 1
    uni.chairs[idx].holder_id = c.id
    state.vacancies = [v for v in state.vacancies if not (v.university_id == uni.id and v.chair_index == idx)]


def seat_founder(state: GameState, content: Content, bookmark: Bookmark, seed: int) -> GameState:
    """A later start (10, M11.4): put the bookmark's founder into a world played up to its year.

    Whoever the pre-run's player was becomes one more scholar of the world. What belonged to the player (pending
    decisions, what they knew, their ledger) goes; the founder arrives with an old teacher, now emeritus, a friend
    and a rival among the colleagues. From here the game runs on its own seed.
    """
    f = bookmark.founder or content.scenario.founder
    if f.discipline_id in state.pending_disciplines:  # the founder starts the field: it exists from today
        disciplines.emerge(state, content, f.discipline_id)
    state.seed = seed
    state.__pydantic_private__["_rng"] = GameRng(seed=seed)  # type: ignore[index]
    rng = state.rng
    for attr in ("pending_decisions", "interaction_queue", "month_demands", "stress_notes", "favors", "ledger",
                 "new_discoveries", "event_hooks"):
        setattr(state, attr, [])
    state.knowledge = {}
    state.nobel_nominations = {}
    state.question_news, state.questions_heard = {}, {}

    founder = _make_founder(state, content, f)
    state.characters[founder.id] = founder
    _seat(state, founder)
    state.player_character_id = founder.id
    state.player_history = [founder.id]
    state.lineage_root_id = founder.id
    state.bookmark_id = bookmark.id

    uni = content.universities[f.university_id]
    advisor = generate_character(state, content, university=uni, discipline_id=f.discipline_id,
                                 position=Position.EMERITUS, birth_year=f.birth_year - rng.randint(26, 34))
    if bookmark.advisor_name:
        advisor.name = bookmark.advisor_name
    advisor.prestige = round(rng.uniform(25.0, 45.0), 1)
    advisor.allocation = dict(content.balance.default_allocation)
    state.characters[advisor.id] = advisor
    founder.advisor_ids = [advisor.id]
    relationships.change(state, founder.id, advisor.id, 35.0)

    home = state.universities[f.university_id]
    what = f"the chair of {content.disciplines[f.discipline_id].name}" if founder.position == Position.ORDINARIUS \
        else f"an extraordinary professorship of {content.disciplines[f.discipline_id].name}"
    state.add_log(f"{state.date.year}: {founder.name} takes up {what} at {home.name}, a student of {advisor.name}.",
                  kind="milestone", character_ids=[founder.id, advisor.id])
    if bookmark.friend_and_rival:
        year = state.date.year
        near = {d for d in content.disciplines if content.adjacency(f.discipline_id, d, year) >= 0.5}
        pool = sorted((c for c in state.living_in(Position.ORDINARIUS, Position.EXTRAORDINARIUS)
                       if c.discipline_id in near and c.id not in (founder.id, advisor.id)), key=lambda c: c.id)
        if len(pool) >= 2:
            friend, rival = rng.sample(pool, 2)
            relationships.change(state, founder.id, friend.id, 45.0)
            relationships.change(state, founder.id, rival.id, -45.0)
    awareness.seed(state, content, founder)
    knowledge.seed(state, content, founder)
    prepare_next_term(state, content)
    return state
