"""Play Doktorvater in the terminal.

    uv run python -m doktorvater.ui              # new game, seed 1
    uv run python -m doktorvater.ui --seed 42
    uv run python -m doktorvater.ui --load saves/quicksave.json
"""

from __future__ import annotations

import argparse
from pathlib import Path

from doktorvater.engine import Session

from .app import DEFAULT_SAVE, DoktorvaterApp


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m doktorvater.ui")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--load", type=Path, default=None, help="load a saved game")
    ap.add_argument("--save-path", type=Path, default=DEFAULT_SAVE)
    args = ap.parse_args(argv)
    session = Session.load(args.load) if args.load else Session.new(args.seed)
    DoktorvaterApp(session, save_path=args.save_path).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
