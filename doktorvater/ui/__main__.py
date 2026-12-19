"""Play Doktorvater in the terminal.

    uv run python -m doktorvater.ui                          # the start screen: pick where to start
    uv run python -m doktorvater.ui --bookmark berlin_1834   # start there directly
    uv run python -m doktorvater.ui --seed 42
    uv run python -m doktorvater.ui --load saves/quicksave.json

Later bookmarks play the world up to their year first; the world is cached in saves/worlds.
"""

from __future__ import annotations

import argparse
import sys
import textwrap
from pathlib import Path

from doktorvater import bookmarks
from doktorvater.engine import Session, load_content

from .app import DEFAULT_SAVE, DoktorvaterApp

WORLD_CACHE = Path("saves") / "worlds"


def start_screen(content) -> str | None:  # type: ignore[no-untyped-def]
    """A plain start screen before the game opens: pick a bookmark (Enter: the first)."""
    marks = content.scenario.bookmarks
    if not marks or not sys.stdin.isatty():
        return None
    print("\nDOKTORVATER: where do you start?\n")
    for i, b in enumerate(marks, 1):
        f = b.founder or content.scenario.founder
        later = "  (the world is played up to this year first)" if bookmarks.needs_prerun(content, b.id) else ""
        print(f"  {i}. {b.year}, {content.universities[f.university_id].name}: {b.name}{later}")
        print(textwrap.indent(textwrap.fill(b.description.strip(), 88), "       "))
    while True:
        raw = input(f"\nNumber [1-{len(marks)}, Enter for 1]: ").strip()
        if not raw:
            return marks[0].id
        if raw.isdigit() and 1 <= int(raw) <= len(marks):
            return marks[int(raw) - 1].id


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m doktorvater.ui")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--bookmark", default=None, help="where to start (see content/scenario.yaml)")
    ap.add_argument("--load", type=Path, default=None, help="load a saved game")
    ap.add_argument("--save-path", type=Path, default=DEFAULT_SAVE)
    args = ap.parse_args(argv)
    if args.load:
        session = Session.load(args.load)
    else:
        content = load_content()
        mark = args.bookmark or start_screen(content)
        if bookmarks.needs_prerun(content, mark):
            print("Playing the world up to the start (a minute or so the first time)…")
        session = Session(content, bookmarks.start(content, args.seed, mark, cache_dir=WORLD_CACHE))
    DoktorvaterApp(session, save_path=args.save_path).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
