"""Bookmark starts (10, M11.4).

A bookmark in the scenario's first year is an ordinary new game with another founder. A later one needs a
populated world: the simulation plays headless from the start year, the scenario's founder run by the cautious
policy, with the bookmark's fixed seed, up to the bookmark's year. The bookmark's founder is then seated in that
world (``engine.setup.seat_founder``) and the game goes on from the player's own seed.

The pre-run world is the same for every game from a bookmark, so it is cached: in memory always, and on disk
when a cache folder is given (keyed by bookmark and content fingerprint). This lives outside the engine because
it drives the engine with a sim policy.
"""

from __future__ import annotations

from pathlib import Path

from .engine.content import Bookmark, Content
from .engine.model import GameState
from .engine.save import from_json, to_json
from .engine.setup import new_game, seat_founder

PRERUN_POLICY = "cautious"
PRERUN_TRIES = 20  # a pre-run whose lineage dies out is played again from the next seed

_memory: dict[tuple[str, str], str] = {}


def needs_prerun(content: Content, bookmark_id: str | None) -> bool:
    bm = content.scenario.bookmark(bookmark_id)
    return bm is not None and bm.year > content.scenario.start_year


def prerun(content: Content, bookmark: Bookmark) -> GameState:
    """The world played headless up to the bookmark's year (deterministic for a bookmark and content)."""
    from .sim.policies import POLICIES
    from .sim.runner import play_game

    terms = (bookmark.year - content.scenario.start_year) * 3
    for k in range(PRERUN_TRIES):
        state = play_game(content, bookmark.prerun_seed + k, POLICIES[PRERUN_POLICY](), max_terms=terms)
        if state.game_over is None and state.date.year == bookmark.year:
            return state
    raise RuntimeError(f"bookmark {bookmark.id}: no pre-run reached {bookmark.year}")


def _cache_path(cache_dir: str | Path, bookmark: Bookmark, content: Content) -> Path:
    return Path(cache_dir) / f"world-{bookmark.id}-{content.fingerprint}.json"


def world_json(content: Content, bookmark: Bookmark, cache_dir: str | Path | None = None) -> str:
    """The pre-run world as save JSON, from the cache if it's there."""
    key = (bookmark.id, content.fingerprint)
    if key in _memory:
        return _memory[key]
    path = _cache_path(cache_dir, bookmark, content) if cache_dir is not None else None
    if path is not None and path.exists():
        text = path.read_text(encoding="utf-8")
    else:
        text = to_json(prerun(content, bookmark))
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    _memory[key] = text
    return text


def start(content: Content, seed: int, bookmark_id: str | None = None,
          cache_dir: str | Path | None = None) -> GameState:
    """A new game from a bookmark (None: the scenario's default start)."""
    bm = content.scenario.bookmark(bookmark_id)
    if bm is None or bm.year == content.scenario.start_year:
        return new_game(content, seed, bookmark_id)
    world = from_json(world_json(content, bm, cache_dir))
    return seat_founder(world, content, bm, seed)
