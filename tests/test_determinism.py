"""Same seed + same choices = identical state. Saves resume exactly."""

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from doktorvater.engine import advance_term, new_game, to_json
from doktorvater.engine import turn as turn_mod
from doktorvater.engine.save import from_json

from .helpers import play


def _noisy_phase(ctx):
    """A test-only phase that consumes randomness every term, like real systems will."""
    rng = ctx.state.rng
    ctx.state.add_log(f"{rng.random():.12f} {rng.normal(0, 1):.12f} {rng.randint(0, 10**6)}", kind="test")


@pytest.fixture
def noisy(monkeypatch):
    monkeypatch.setattr(turn_mod, "PHASES", (*turn_mod.PHASES, _noisy_phase))


def _run(content, seed, terms):
    return play(new_game(content, seed), content, terms)


def test_same_seed_same_state(content, noisy):
    assert to_json(_run(content, 7, 30)) == to_json(_run(content, 7, 30))


def test_different_seeds_differ(content, noisy):
    assert to_json(_run(content, 7, 3)) != to_json(_run(content, 8, 3))


def test_save_and_resume_matches_uninterrupted_run(content, noisy):
    straight = _run(content, 11, 40)

    halfway = _run(content, 11, 20)
    resumed = play(from_json(to_json(halfway)), content, 20)

    assert to_json(resumed) == to_json(straight)


def test_round_trip_is_lossless(content):
    state = _run(content, 3, 5)
    assert to_json(from_json(to_json(state))) == to_json(state)


def test_full_game_reaches_the_end(content):
    state = play(new_game(content, 1), content, 400)
    assert state.game_over is not None
    assert state.game_over.reason in ("time", "extinction")


@pytest.mark.parametrize("hashseed", ["0", "12345"])
def test_independent_of_python_hash_seed(content, hashseed):
    """Set and dict-order bugs show up as different results under different hash seeds."""
    script = textwrap.dedent(
        """
        import hashlib
        import sys
        sys.path.insert(0, r'TESTS_PARENT')
        from tests.helpers import play
        from doktorvater.engine import load_content, new_game, to_json
        c = load_content()
        s = play(new_game(c, 5), c, 9)
        print(hashlib.sha256(to_json(s).encode()).hexdigest())
        """
    )
    script = script.replace("TESTS_PARENT", str(Path(__file__).resolve().parent.parent))
    env = {**os.environ, "PYTHONHASHSEED": hashseed}
    out = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True, check=True)
    expected = __import__("hashlib").sha256(to_json(_run(content, 5, 9)).encode()).hexdigest()
    assert out.stdout.strip() == expected
