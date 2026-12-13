"""Saves are plain JSON: the full GameState, including the RNG position."""

from __future__ import annotations

import json
from pathlib import Path

from .content import Content
from .model import SAVE_SCHEMA_VERSION, GameState


class SaveError(ValueError):
    pass


def to_json(state: GameState) -> str:
    """Canonical JSON for a state (sorted keys), suitable for saving and comparing."""
    return json.dumps(state.model_dump(mode="json"), sort_keys=True, ensure_ascii=False, indent=1)


def from_json(text: str) -> GameState:
    data = json.loads(text)
    version = data.get("schema_version")
    if version != SAVE_SCHEMA_VERSION:
        raise SaveError(f"save schema {version} is not supported (expected {SAVE_SCHEMA_VERSION})")
    return GameState.model_validate(data)


def save_game(state: GameState, path: str | Path) -> None:
    Path(path).write_text(to_json(state), encoding="utf-8")


def load_game(path: str | Path, content: Content, *, adopt_content: bool = False) -> GameState:
    """Load a save. If it was made with different content, refuse unless
    ``adopt_content`` is set, in which case the save switches to the current
    content (useful while tuning; it breaks exact reproducibility)."""
    state = from_json(Path(path).read_text(encoding="utf-8"))
    if state.content_fingerprint != content.fingerprint:
        if not adopt_content:
            raise SaveError(
                "this save was made with different content "
                f"({state.content_fingerprint} vs {content.fingerprint}); "
                "pass adopt_content=True to load it anyway"
            )
        state.content_fingerprint = content.fingerprint
    return state
