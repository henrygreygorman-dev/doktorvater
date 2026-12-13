"""The term loop.

``advance_term`` always runs one whole term. Anything that needs a player
choice becomes a pending decision, and all pending decisions must be resolved
(``commands.apply_command``) before the next term can run. See
"Implementation note: decisions between terms" in docs/08_mvp_spec.md.

Phase order follows 08's turn loop, except that events fire at the end of the
term (equivalent to the start of the next one), so their choices are made
before the next term's work is resolved.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from .content import Content
from .model import GameOver, GameState


class TurnError(RuntimeError):
    pass


@dataclass
class TermContext:
    state: GameState
    content: Content
    # Work-months per character per action, filled by the allocation phase.
    months: dict[str, dict[str, float]] = field(default_factory=dict)


Phase = Callable[[TermContext], None]


def phase_allocation(ctx: TermContext) -> None:
    """Player allocation for the player character; computed allocations for NPCs. (M1)"""


def phase_slippage(ctx: TermContext) -> None:
    """Low-Forbearance characters drift scutwork months into research. (M1)"""


def phase_research(ctx: TermContext) -> None:
    """Progress on problems; findings; publish/hold decisions. (M1)"""


def phase_advising(ctx: TermContext) -> None:
    """Estimates, trainable stats, affinity, drift. (M2)"""


def phase_testing(ctx: TermContext) -> None:
    """Building-on updates, replications, refutations. (M3)"""


def phase_prestige_and_money(ctx: TermContext) -> None:
    """Prestige gain and decay; salaries, household need, university resources. (M1)"""


def phase_institutions(ctx: TermContext) -> None:
    """Graduation, recruitment pools (vacation term), appointments to open chairs. (M2/M4)"""


def phase_aging_and_mortality(ctx: TermContext) -> None:
    """Aging at year end, mortality, retirements. (M1)"""


def phase_succession(ctx: TermContext) -> None:
    """If the player character died or retired: heir selection or game over. (M2)"""


def phase_events(ctx: TermContext) -> None:
    """Scheduled and conditional events, which may open decisions. (M5)"""


PHASES: tuple[Phase, ...] = (
    phase_allocation,
    phase_slippage,
    phase_research,
    phase_advising,
    phase_testing,
    phase_prestige_and_money,
    phase_institutions,
    phase_aging_and_mortality,
    phase_succession,
    phase_events,
)


def advance_term(state: GameState, content: Content) -> None:
    """Run one term in place. Raises ``TurnError`` if the game can't advance."""
    if state.game_over is not None:
        raise TurnError("the game is over")
    if state.pending_decisions:
        raise TurnError(f"{len(state.pending_decisions)} decision(s) must be resolved first")
    if state.content_fingerprint != content.fingerprint:
        raise TurnError("content does not match the content this game was started with")

    ctx = TermContext(state=state, content=content)
    for phase in PHASES:
        phase(ctx)
        if state.game_over is not None:
            return

    state.date = state.date.next()
    if state.date.year > content.scenario.end_year:
        state.game_over = GameOver(reason="time", term_index=state.date.index)
        state.add_log(f"The century closes in {content.scenario.end_year}.", kind="milestone")
