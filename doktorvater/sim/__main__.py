"""Headless simulation runner.

    uv run python -m doktorvater.sim --games 1000 --policy max_research --out runs.csv
    uv run python -m doktorvater.sim --games 200 --set balance.research.noise_sd=0.4

Writes one CSV row per game (to stdout unless --out is given) and a short
summary to stderr.
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from dataclasses import fields

import yaml

from doktorvater.engine import load_content
from doktorvater.engine.calendar import GameDate, Term

from .policies import POLICIES
from .runner import GameSummary, play_game, summarize, summary_row


def parse_overrides(pairs: list[str]) -> dict[str, object]:
    out: dict[str, object] = {}
    for pair in pairs:
        if "=" not in pair:
            raise SystemExit(f"--set expects key=value, got {pair!r}")
        key, raw = pair.split("=", 1)
        out[key.strip()] = yaml.safe_load(raw)  # so numbers and lists parse naturally
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m doktorvater.sim", description=__doc__.split("\n\n")[0])
    ap.add_argument("--games", type=int, default=100)
    ap.add_argument("--policy", choices=sorted(POLICIES), default="null")
    ap.add_argument("--seed", type=int, default=1, help="seed of the first game; game i uses seed + i")
    ap.add_argument("--max-terms", type=int, default=None, help="stop each game after this many terms")
    ap.add_argument("--set", dest="overrides", action="append", default=[], metavar="PATH=VALUE",
                    help="override a content value, e.g. balance.research.noise_sd=0.4 (repeatable)")
    ap.add_argument("--out", default=None, help="CSV file to write (default: stdout)")
    args = ap.parse_args(argv)

    content = load_content(overrides=parse_overrides(args.overrides))
    policy = POLICIES[args.policy]()
    start_index = GameDate(year=content.scenario.start_year, term=Term.WINTER).index

    out = open(args.out, "w", newline="", encoding="utf-8") if args.out else sys.stdout
    t0 = time.perf_counter()
    try:
        writer = csv.DictWriter(out, fieldnames=[f.name for f in fields(GameSummary)])
        writer.writeheader()
        for i in range(args.games):
            state = play_game(content, args.seed + i, policy, max_terms=args.max_terms)
            writer.writerow(summary_row(summarize(state, policy, start_index)))
    finally:
        if out is not sys.stdout:
            out.close()
    dt = time.perf_counter() - t0
    print(f"{args.games} games, policy={policy.name}, content={content.fingerprint}, {dt:.1f}s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
