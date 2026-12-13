"""The game's single seeded random number generator.

All randomness in the engine goes through a ``GameRng`` stored on the
``GameState``. Never use the ``random`` module's global functions, and never
iterate over an unordered collection (a ``set``, or a dict whose insertion
order depends on hashing) when drawing random numbers: always sort first.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from typing import TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class RngState(BaseModel):
    """JSON-serializable snapshot of ``random.Random.getstate()``."""

    version: int
    internal: list[int]
    gauss_next: float | None = None


class GameRng:
    """Thin wrapper over ``random.Random`` with the draws the engine needs."""

    def __init__(self, seed: int | None = None, state: RngState | None = None) -> None:
        self._r = random.Random(seed)
        if state is not None:
            self.set_state(state)

    # --- state -----------------------------------------------------------
    def get_state(self) -> RngState:
        version, internal, gauss_next = self._r.getstate()
        return RngState(version=version, internal=list(internal), gauss_next=gauss_next)

    def set_state(self, state: RngState) -> None:
        self._r.setstate((state.version, tuple(state.internal), state.gauss_next))

    # --- draws -----------------------------------------------------------
    def random(self) -> float:
        return self._r.random()

    def uniform(self, a: float, b: float) -> float:
        return self._r.uniform(a, b)

    def randint(self, a: int, b: int) -> int:
        return self._r.randint(a, b)

    def normal(self, mean: float = 0.0, sd: float = 1.0) -> float:
        return self._r.gauss(mean, sd)

    def clipped_normal(self, mean: float, sd: float, lo: float, hi: float) -> float:
        return min(hi, max(lo, self._r.gauss(mean, sd)))

    def lognormal_noise(self, sd: float) -> float:
        """Multiplicative noise with median 1: ``exp(normal(0, sd))``."""
        return math.exp(self._r.gauss(0.0, sd))

    def bernoulli(self, p: float) -> bool:
        return self._r.random() < p

    def choice(self, items: Sequence[T]) -> T:
        if not items:
            raise ValueError("choice from empty sequence")
        return items[self._r.randrange(len(items))]

    def weighted_choice(self, items: Sequence[T], weights: Sequence[float]) -> T:
        if len(items) != len(weights) or not items:
            raise ValueError("items and weights must be non-empty and the same length")
        total = sum(weights)
        if total <= 0:
            raise ValueError("weights must sum to a positive number")
        x = self._r.random() * total
        acc = 0.0
        for item, w in zip(items, weights):
            acc += w
            if x < acc:
                return item
        return items[-1]

    def sample(self, items: Sequence[T], k: int) -> list[T]:
        return self._r.sample(list(items), k)

    def shuffled(self, items: Sequence[T]) -> list[T]:
        out = list(items)
        self._r.shuffle(out)
        return out
