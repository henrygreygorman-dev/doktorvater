"""Play whole games headlessly and summarize them."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from doktorvater.engine import (
    Content,
    ResolveDecision,
    SetAllocation,
    advance_term,
    apply_command,
    new_game,
    player_view,
)
from doktorvater.engine.model import GameState

from .policies import Policy

# A safety valve: a policy that keeps failing to clear decisions is a bug.
MAX_DECISIONS_PER_TERM = 50


@dataclass
class GameSummary:
    seed: int
    policy: str
    end_reason: str
    end_year: int
    terms_played: int
    lineage_size: int
    player_prestige: float
    findings: int
    log_entries: int


def play_game(content: Content, seed: int, policy: Policy, max_terms: int | None = None) -> GameState:
    state = new_game(content, seed)
    terms = 0
    while state.game_over is None and (max_terms is None or terms < max_terms):
        for _ in range(MAX_DECISIONS_PER_TERM):
            if not state.pending_decisions:
                break
            view = player_view(state, content, log_tail=20)
            decision = view.pending_decisions[0]
            apply_command(
                state, content, ResolveDecision(decision_id=decision.id, option_id=policy.decide(view, decision))
            )
        else:
            raise RuntimeError(f"policy {policy.name} could not clear decisions at {state.date}")
        if state.game_over is not None:
            break
        alloc = policy.choose_allocation(player_view(state, content, log_tail=0))
        if alloc is not None:
            apply_command(state, content, SetAllocation(allocation=alloc))
        advance_term(state, content)
        terms += 1
    return state


def summarize(state: GameState, policy: Policy, start_index: int) -> GameSummary:
    lineage = [c for c in state.characters.values() if c.id == state.lineage_root_id or c.advisor_ids]
    return GameSummary(
        seed=state.seed,
        policy=policy.name,
        end_reason=state.game_over.reason if state.game_over else "unfinished",
        end_year=state.date.year,
        terms_played=state.date.index - start_index,
        lineage_size=len(lineage),
        player_prestige=round(state.player.prestige, 2),
        findings=len(state.findings),
        log_entries=len(state.log),
    )


def summary_row(s: GameSummary) -> dict[str, object]:
    return asdict(s)
