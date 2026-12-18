"""Balance games in parallel: each game is independent, so they spread across processes.

Every worker loads the content once (with the same overrides) and plays whole games. Rows come back in seed
order, so a parallel run writes exactly the CSV a sequential one would.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor

from doktorvater.engine import load_content
from doktorvater.engine.content import Content

from .policies import POLICIES
from .runner import Trace, play_game, summarize, summary_row

_content: Content | None = None


def _init(overrides: dict[str, object]) -> None:
    global _content
    _content = load_content(overrides=overrides)


def play_row(content: Content, seed: int, policy_name: str, max_terms: int | None) -> dict[str, object]:
    policy = POLICIES[policy_name]()
    trace = Trace()
    state = play_game(content, seed, policy, max_terms=max_terms, trace=trace)
    return summary_row(summarize(state, content, policy, trace))


def _one(args: tuple[int, str, int | None]) -> dict[str, object]:
    assert _content is not None
    return play_row(_content, *args)


def default_jobs(games: int) -> int:
    return max(1, min(games, os.cpu_count() or 1))


def rows(overrides: dict[str, object], seeds: list[int], policy_name: str, max_terms: int | None,
         jobs: int) -> Iterator[dict[str, object]]:
    """Summary rows for these seeds, in order, played by ``jobs`` processes (1: in this process)."""
    if jobs <= 1:
        content = load_content(overrides=overrides)
        for seed in seeds:
            yield play_row(content, seed, policy_name, max_terms)
        return
    with ProcessPoolExecutor(max_workers=jobs, initializer=_init, initargs=(overrides,)) as pool:
        yield from pool.map(_one, [(s, policy_name, max_terms) for s in seeds])
