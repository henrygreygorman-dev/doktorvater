"""A game session: the facade a UI talks to.

The session owns the ``GameState`` privately. Callers read the game only
through ``view()`` (a ``PlayerView``) and change it only through
``command()`` and ``advance()``, so a UI cannot accidentally read hidden values.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .commands import Command, apply_command
from .content import Content, load_content
from .model import GameState, LogEntry
from .save import load_game, save_game, to_json
from .setup import new_game
from .turn import advance_term
from .view import PersonView, PlayerView, person_view, player_view


@dataclass
class AdvanceResult:
    terms: int
    stopped_because: str  # "decision" | "game_over" | "limit"


class Session:
    def __init__(self, content: Content, state: GameState) -> None:
        self._content = content
        self._state = state

    @classmethod
    def new(cls, seed: int, content: Content | None = None) -> Session:
        content = content or load_content()
        return cls(content, new_game(content, seed))

    @classmethod
    def load(cls, path: str | Path, content: Content | None = None) -> Session:
        content = content or load_content()
        return cls(content, load_game(path, content))

    def save(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        save_game(self._state, path)

    def save_json(self) -> str:
        return to_json(self._state)

    @property
    def content(self) -> Content:
        return self._content

    def view(self, log_tail: int | None = 200, programs: bool = True) -> PlayerView:
        return player_view(self._state, self._content, log_tail=log_tail, programs=programs)

    def person(self, character_id: str) -> PersonView:
        """What the player knows about one person, and what they can do with them (10, M9.1)."""
        return person_view(self._state, self._content, character_id)

    def command(self, cmd: Command) -> None:  # type: ignore[valid-type]
        apply_command(self._state, self._content, cmd)

    def log_since(self, n: int) -> list[LogEntry]:
        """Log entries from index ``n`` on (the log is player-visible; cheaper than a full view)."""
        return [e.model_copy() for e in self._state.log[n:]]

    @property
    def date_label(self) -> str:
        return str(self._state.date)

    @property
    def game_over(self) -> str | None:
        return self._state.game_over.reason if self._state.game_over else None

    @property
    def can_advance(self) -> bool:
        return self._state.game_over is None and not self._state.pending_decisions

    def advance(self, max_terms: int = 1) -> AdvanceResult:
        """Advance until a decision is needed, the game ends, or ``max_terms`` have passed."""
        n = 0
        while n < max_terms:
            if self._state.game_over is not None:
                return AdvanceResult(n, "game_over")
            if self._state.pending_decisions:
                return AdvanceResult(n, "decision")
            advance_term(self._state, self._content)
            n += 1
        if self._state.game_over is not None:
            return AdvanceResult(n, "game_over")
        if self._state.pending_decisions:
            return AdvanceResult(n, "decision")
        return AdvanceResult(n, "limit")
