"""Player commands: the only way a UI or policy changes the game between terms."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .content import Content
from .decisions import resolver_for
from .model import ActionType, GameState


class CommandError(ValueError):
    """A command was invalid in the current state. The state is unchanged."""


class _Cmd(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SetAllocation(_Cmd):
    type: Literal["set_allocation"] = "set_allocation"
    allocation: dict[ActionType, float]


class ResolveDecision(_Cmd):
    type: Literal["resolve_decision"] = "resolve_decision"
    decision_id: str
    option_id: str


Command = Annotated[SetAllocation | ResolveDecision, Field(discriminator="type")]


def normalize_allocation(allocation: dict[ActionType, float]) -> dict[ActionType, float]:
    if any(v < 0 for v in allocation.values()):
        raise CommandError("allocation fractions must be non-negative")
    total = sum(allocation.values())
    if total <= 0:
        raise CommandError("allocation must put time somewhere")
    return {a: allocation.get(a, 0.0) / total for a in ActionType}


def apply_command(state: GameState, content: Content, cmd: SetAllocation | ResolveDecision) -> None:
    if state.game_over is not None:
        raise CommandError("the game is over")

    if isinstance(cmd, SetAllocation):
        state.player.allocation = normalize_allocation(cmd.allocation)
        return

    if isinstance(cmd, ResolveDecision):
        decision = next((d for d in state.pending_decisions if d.id == cmd.decision_id), None)
        if decision is None:
            raise CommandError(f"no pending decision {cmd.decision_id}")
        option = next((o for o in decision.options if o.id == cmd.option_id), None)
        if option is None:
            raise CommandError(f"decision {decision.id} has no option {cmd.option_id}")
        if not option.enabled:
            raise CommandError(f"option {option.id} is locked: {option.locked_reason}")
        state.pending_decisions.remove(decision)
        resolver_for(decision.kind)(state, content, decision, option.id)
        return

    raise CommandError(f"unknown command {cmd!r}")
