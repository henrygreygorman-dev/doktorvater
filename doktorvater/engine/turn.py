"""The term loop.

``advance_term`` always runs one whole term. Anything that needs a player
choice becomes a pending decision, and all pending decisions must be resolved
(``commands.apply_command``) before the next term can run. See
"Implementation note: decisions between terms" in docs/08_mvp_spec.md.

Phase order follows 08's turn loop, with two changes: slippage is part of the
allocation phase (it's one budget calculation), and events fire at the end of
the term (equivalent to the start of the next one), so their choices are made
before the next term's work is resolved.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from .content import Content
from .model import ActionType, GameOver, GameState, Position
from .calendar import GameDate, Term
from .systems import (
    advising,
    appointments,
    awareness,
    careers,
    collaboration,
    culture,
    currents,
    doubt,
    collections,
    campaigns,
    commissions,
    dyads,
    reception,
    schools,
    disciplines,
    fieldwork,
    paradigms,
    economy,
    salience,
    offices,
    equipment,
    events,
    institutions,
    interactions,
    knowledge,
    lifecycle,
    problems,
    relationships,
    research,
    stress,
    students,
    succession,
    testing,
)
from .systems.budget import TermBudget, compute_budget, npc_allocation, year_budget


class TurnError(RuntimeError):
    pass


@dataclass
class TermContext:
    state: GameState
    content: Content
    budgets: dict[str, TermBudget] = field(default_factory=dict)


Phase = Callable[[TermContext], None]


def _active(state: GameState) -> list:
    return [c for c in state.living_characters()
            if c.position != Position.NONE or c.career_id is not None or c.id == state.player_character_id
            or c.fieldwork_until is not None]  # a local scholar working with a visitor (M11.3)


BACKGROUND_TERM = Term.SUMMER  # when background characters do their year's work


def background_ids(state: GameState, content: Content) -> set[str]:
    """NPCs simulated once a year (10, M10 performance): people in careers outside the universities and everyone
    at the smaller half of the universities, except the player's university, lineage, friends and rivals, and anyone
    the player has plans with. Chosen once a year; promoted at once when the player turns to them."""
    if state.background_year != state.date.year:
        from .systems.appointments import _lineage_ids

        p = state.player
        unis = sorted(state.universities.values(), key=lambda u: (sum(u.prestige_by_discipline.values()), u.id))
        small = {u.id for u in unis[: len(unis) // 2]} - {p.university_id}
        keep = _lineage_ids(state) | {p.id}
        keep |= {o for o, rel in state.relations_of(p.id) if abs(rel.friendship) >= content.balance.relationships.friend_threshold}
        state.background = [c.id for c in state.living_characters()
                            if c.id not in keep and ((c.career_id is not None and c.position == Position.NONE)
                                                     or (c.university_id in small and c.position != Position.NONE))]
        state.background_year = state.date.year
    out = set(state.background)
    from .systems.appointments import _lineage_ids

    # Promoted at once: anyone the player has plans with, and anyone who has joined the lineage since.
    promoted = ({q.target_id for q in state.interaction_queue} | _lineage_ids(state)
                | {x for x in out if (c := state.characters.get(x)) is not None and c.fieldwork_until is not None}) & out
    if promoted:
        state.background = [x for x in state.background if x not in promoted]
        out -= promoted
    return out


def phase_allocation(ctx: TermContext) -> None:
    """Standing allocation (player) or trait-driven allocation (NPCs), obligations and slippage."""
    with equipment.frozen(ctx.state):
        _allocation(ctx)


def _allocation(ctx: TermContext) -> None:
    state, content = ctx.state, ctx.content
    dyads.term_start(state)  # D5.2: a new term, fresh returns from interactions
    index = state.students_index()
    open_now = problems.open_problems(state)
    held = problems.held_problems_by_character(state)
    student_alloc = students.npc_student_allocation(content)
    background = background_ids(state, content)
    year_dates = [GameDate(year=state.date.year, term=t) for t in Term]
    for c in _active(state):
        if c.id != state.player_character_id:
            c.allocation = student_alloc if c.position == Position.STUDENT else npc_allocation(c, content)
        if c.id in background:
            if state.date.term != BACKGROUND_TERM:
                continue
            b = year_budget([compute_budget(c, content, d, has_students=bool(index.get(c.id)),
                                            office_months=offices.office_months(state, content, c)) for d in year_dates])
        else:
            b = compute_budget(c, content, state.date, has_students=bool(index.get(c.id)),
                               office_months=offices.office_months(state, content, c))
        ctx.budgets[c.id] = b
        if c.id == state.player_character_id:
            interactions.resolve(state, content, b)  # queued interactions are paid from the pools first (10, M9.2)
        c.correspond_months = round(b.months.get(ActionType.CORRESPOND, 0.0), 3)
        if c.id != state.player_character_id and c.position != Position.STUDENT:
            fieldwork.npc_term_start(state, content, c)
        if c.id != state.player_character_id and c.current_problem_id is None:
            candidates = [p for p in open_now
                          if p.id not in held.get(c.id, ()) and awareness.knows(c, p) and not equipment.lacking(state, c, p)]
            research.choose_problem_for_npc(state, content, c, b.months[ActionType.RESEARCH], candidates)


def phase_research(ctx: TermContext) -> None:
    """Held findings mature or are released; progress on problems; new findings."""
    offices.tick_press(ctx.state, ctx.content)  # papers in press appear
    research.tick_held_findings(ctx.state, ctx.content)
    months = {cid: b.months[ActionType.RESEARCH] for cid, b in ctx.budgets.items()}
    months = testing.consume_replication_months(ctx.state, months)  # replications in progress come first
    months = dyads.labor(ctx.state, ctx.content, months)  # D5.1: students as labor
    with equipment.frozen(ctx.state):
        research.run_research(ctx.state, ctx.content, months)
    awareness.term_update(ctx.state, ctx.content, ctx.budgets)  # reading; seminars and friends at year end
    fieldwork.term_update(ctx.state, ctx.content)  # the term in the field (10, M11.3)


def phase_advising(ctx: TermContext) -> None:
    """Estimates, trainable stats, affinity. (Ideology and Romantic drift arrive in M5.)"""
    advising.run_advising(ctx.state, ctx.content, ctx.budgets)
    dyads.style_term(ctx.state, ctx.content)  # D5.1: what the player's style does to their students


def phase_testing(ctx: TermContext) -> None:
    """Finished replications (and the refutations they cause), new NPC replications, posterity.

    Building-on checks happen in the research phase, at the moment work that rests on a finding completes.
    """
    state, content = ctx.state, ctx.content
    testing.resolve_replications(state, content)
    testing.npc_start_replications(state, content)
    doubt.streits_term(state, content)  # D3
    if state.date.is_year_end and state.date.year % 10 == 0:
        testing.posterity_drift(state, content)


def phase_prestige_and_money(ctx: TermContext) -> None:
    economy.apply_actions_and_money(ctx.state, ctx.content, ctx.budgets)
    students.pay_stipends(ctx.state, ctx.content)
    relationships.term_update(ctx.state, ctx.content, ctx.budgets)
    culture.term_update(ctx.state, ctx.content, ctx.budgets)  # D2: the player's circle
    culture.patron_term(ctx.state, ctx.content)
    stress.term_update(ctx.state, ctx.content, ctx.budgets)
    economy.decay_prestige(ctx.state, ctx.content)


def phase_institutions(ctx: TermContext) -> None:
    """Graduation; NPCs recruit from last vacation's pools; new pools each vacation."""
    state, content = ctx.state, ctx.content
    students.graduation(state, content)
    digest = appointments.resolve_vacancies(state, content)
    if state.recruitment_pools:
        students.npc_recruitment(state, content)
        students.dispose_pools(state)
    if state.date.term == Term.VACATION:
        students.generate_pools(state, content)
        students.open_recruitment(state, content)
    appointments.log_digest(state, digest)


def phase_aging_and_mortality(ctx: TermContext) -> None:
    lifecycle.mortality(ctx.state, ctx.content)
    lifecycle.year_end(ctx.state, ctx.content)
    if ctx.state.date.is_year_end:
        students.privatdozent_attrition(ctx.state, ctx.content)
        institutions.year_end(ctx.state, ctx.content)
        disciplines.year_end(ctx.state, ctx.content)
        equipment.year_end(ctx.state, ctx.content)
        collaboration.year_end(ctx.state, ctx.content)
        paradigms.year_end(ctx.state, ctx.content)
        offices.year_end(ctx.state, ctx.content)
        relationships.year_end(ctx.state, ctx.content)
        currents.year_end(ctx.state, ctx.content)
        culture.year_end(ctx.state, ctx.content)
        doubt.year_end(ctx.state, ctx.content)
        schools.year_end(ctx.state, ctx.content)  # D4
        dyads.style_year_end(ctx.state, ctx.content)  # D5.1: the patron pays
        fieldwork.year_end(ctx.state, ctx.content)  # D5.4: what the trips brought
        collections.year_end(ctx.state, ctx.content)  # D6.2: natural history collections grow and burn
        reception.year_end(ctx.state, ctx.content)  # D6.3: philosophical systems rise and fall
        commissions.year_end(ctx.state, ctx.content)  # D6.4: seats on ministerial commissions
        campaigns.year_end(ctx.state, ctx.content)  # D7.1: campaigns press on their targets
        knowledge.year_end(ctx.state, ctx.content)
        stress.year_end(ctx.state, ctx.content)
        careers.year_end(ctx.state, ctx.content)
        interactions.npc_year_end(ctx.state, ctx.content)
    appointments.open_vacancies(ctx.state, ctx.content)  # the faculty decides next term


def phase_succession(ctx: TermContext) -> None:
    """If the player character died: heir selection, or game over if nobody can carry on."""
    succession.check_player_death(ctx.state, ctx.content)


def phase_events(ctx: TermContext) -> None:
    """Scheduled, random and hooked events, which may open decisions; temporary stat changes wear off."""
    dyads.dyad_term(ctx.state, ctx.content)  # D5.1: the advising pair
    dyads.bond_term(ctx.state, ctx.content)  # D5.3: friends and rivals
    events.run_events(ctx.state, ctx.content)
    lifecycle.expire_modifiers(ctx.state, ctx.content)


PHASES: tuple[Phase, ...] = (
    phase_allocation,
    phase_research,
    phase_advising,
    phase_testing,
    phase_prestige_and_money,
    phase_institutions,
    phase_aging_and_mortality,
    phase_succession,
    phase_events,
)


def prepare_next_term(state: GameState, content: Content) -> None:
    """Top up the problem pool and prompt the player if they have nothing to work on."""
    from .decisions import prune_dead

    prune_dead(state)  # choices opened earlier in the term about someone who has died since
    salience.gate(state, content)  # D1.5: the most salient choices reach the player; the rest wait or are settled
    problems.ensure_minimum_problems(state, content)
    awareness.flush_notice(state, content)
    relationships.bond_news(state, content)  # friendships and rivalries made or ended this term
    fieldwork.go_home_if_over(state, content, state.player)  # someone else's answer appeared late in the term
    research.set_aside_closed_problem(state, content)  # e.g. what it rested on was refuted this term
    p = state.player
    if p.alive and p.current_problem_id is None and not state.has_flag(research.reading_flag(p.id)):
        research.open_choose_problem(state, content)


def advance_term(state: GameState, content: Content) -> None:
    """Run one term in place. Raises ``TurnError`` if the game can't advance."""
    if state.content_fingerprint != content.fingerprint:
        raise TurnError("content does not match the content this game was started with")
    if state.game_over is not None:
        raise TurnError("the game is over")
    if state.pending_decisions:
        raise TurnError(f"{len(state.pending_decisions)} decision(s) must be resolved first")

    ctx = TermContext(state=state, content=content)
    try:
        for phase in PHASES:
            phase(ctx)
            if phase is phase_allocation:
                state._work_begun = True  # durations begun from here on count from the next term (model.work_index)
            if state.game_over is not None:
                state.pending_decisions.clear()  # nothing is left to decide: the game can no longer take an answer
                return
    finally:
        state._work_begun = False

    state.date = state.date.next()
    if state.date.year > content.scenario.end_year:
        state.game_over = GameOver(reason="time", term_index=state.date.index)
        state.pending_decisions.clear()
        state.add_log(f"The century closes in {content.scenario.end_year}.", kind="milestone")
        return
    prepare_next_term(state, content)
