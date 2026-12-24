"""Succession: when the player character dies or retires, the player continues as an heir."""

from __future__ import annotations

from ..content import Content
from ..decisions import open_decision, register_resolver
from ..model import Character, DecisionOption, GameOver, GameState, Position
from . import awareness, knowledge
from .lineage import HeirCandidate, heir_candidates
from .research import open_choose_problem, reading_flag

SUCCESSION = "succession"
NOT_YET = "__not_yet__"


def heir_label(state: GameState, content: Content, h: HeirCandidate) -> str:
    c = state.characters[h.character_id]
    uni = state.universities[c.university_id].name if c.university_id else "outside the universities"
    ins, rig = c.stats_estimate.get("insight"), c.stats_estimate.get("rigor")
    est = ""
    if ins and rig:
        est = f" · Insight ≈ {ins.mean:.0f}±{ins.sd:.0f}, Rigor ≈ {rig.mean:.0f}±{rig.sd:.0f}"
    return (
        f"{c.name}, {c.age(state.date.year)} · {c.position.value} of {content.disciplines[c.discipline_id].name}, "
        f"{uni} · prestige {c.prestige:.0f}{est} · {h.reason}"
    )


def open_succession(state: GameState, content: Content, *, retiring: bool) -> bool:
    """Open the heir choice. Returns False (and ends the game if not retiring) when nobody can carry on."""
    candidates = heir_candidates(state, content)
    eligible = [h for h in candidates if h.eligible]
    old = state.player
    if not eligible:
        if not retiring:
            state.game_over = GameOver(reason="extinction", term_index=state.date.index)
            state.add_log(
                f"No one who still counts {old.name} as their teacher can carry on. The lineage ends.",
                kind="milestone",
                character_ids=[old.id],
                epigraph="player_death",
            )
        return False
    options = [
        DecisionOption(
            id=h.character_id,
            label=heir_label(state, content, h),
            enabled=h.eligible,
            locked_reason=None if h.eligible else h.reason,
        )
        for h in candidates
    ]
    if retiring:
        options.append(DecisionOption(id=NOT_YET, label="Not yet: keep working"))
    why = "wishes to retire" if retiring else "has died"
    open_decision(
        state,
        SUCCESSION,
        f"{old.name} {why}. Who carries on the work? Only students who still consider themselves "
        f"part of the family can be chosen.",
        options,
        character_id=old.id,
        payload={"retiring": retiring},
        epigraph=None if retiring else "player_death",
    )
    return True


def hand_over(state: GameState, content: Content, heir: Character, *, retiring: bool) -> None:
    old = state.player
    if retiring and old.alive:
        old.position = Position.EMERITUS
        old.allocation = {}
        for uid in sorted(state.universities):
            for chair in state.universities[uid].chairs:
                if chair.holder_id == old.id:
                    chair.holder_id = None
        state.add_log(f"{old.name} retires and becomes emeritus.", kind="retirement", character_ids=[old.id])
    if reading_flag(old.id) in state.event_flags:
        state.event_flags.remove(reading_flag(old.id))
    state.player_character_id = heir.id
    state.player_history.append(heir.id)
    state.question_news, state.questions_heard = {}, {}  # the old player's
    awareness.inherit(state, heir, old)  # the heir takes over the working agenda
    knowledge.inherit(state, content, old, heir)  # ...and what the old player knew of people, at half reliability
    state.interaction_queue = []  # the old player's plans
    state.month_demands = []
    state.stress_notes = []
    if not heir.allocation:
        heir.allocation = dict(content.balance.default_allocation)
    state.add_log(f"{heir.name} carries on the work of {old.name}.", kind="milestone", character_ids=[heir.id, old.id])
    if heir.current_problem_id is None and heir.position != Position.NONE:
        open_choose_problem(state, content)


@register_resolver(SUCCESSION)
def _resolve_succession(state: GameState, content: Content, d, option_id: str) -> None:
    if option_id == NOT_YET:
        return
    hand_over(state, content, state.characters[option_id], retiring=bool(d.payload.get("retiring")))


def check_player_death(state: GameState, content: Content) -> None:
    if state.player.alive or state.game_over is not None:
        return
    if any(d.kind == SUCCESSION for d in state.pending_decisions):
        return
    # Decisions that belonged to the dead character are moot.
    state.pending_decisions = [d for d in state.pending_decisions if d.kind in ("notice",)]
    open_succession(state, content, retiring=False)
