"""Check the content and print research programs as dependency trees (10, M11.2).

    uv run python -m doktorvater.tools.content                 # validate everything
    uv run python -m doktorvater.tools.content --tree          # every program's tree, with dates
    uv run python -m doktorvater.tools.content --tree electromagnetism

Loading already checks ids and references (a broken file won't load at all, and the message says why). On top of
that this finds dependency cycles, problems dated before what they need (no diamagnetism before 1845),
problems nobody can reach before the game ends, programs with too few problems, and disciplines that can't emerge.
Exits 1 if there are errors; warnings don't fail.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field

from doktorvater.engine.content import Content, ProblemDef, ProgramDef, load_content

MIN_PROGRAMS_PER_DISCIPLINE = 4
MIN_NAMED_PROBLEMS = 10


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def problems_by_id(content: Content) -> dict[str, tuple[ProgramDef, ProblemDef]]:
    return {p.id: (prog, p) for prog in content.programs.values() for p in prog.problems}


def _cycles(content: Content) -> list[list[str]]:
    by_id = problems_by_id(content)
    state: dict[str, int] = {}  # 1 visiting, 2 done
    found: list[list[str]] = []

    def visit(pid: str, path: list[str]) -> None:
        state[pid] = 1
        for r in by_id[pid][1].requires:
            if r not in by_id:
                continue
            if state.get(r) == 1:
                found.append(path[path.index(r):] + [r] if r in path else [pid, r])
            elif r not in state:
                visit(r, [*path, r])
        state[pid] = 2

    for pid in sorted(by_id):
        if pid not in state:
            visit(pid, [pid])
    return found


def effective_years(content: Content) -> dict[str, int]:
    """The first year each problem can be attempted: its own date, the dates of everything it needs, and its
    discipline's earliest emergence."""
    by_id = problems_by_id(content)
    start = content.scenario.start_year
    out: dict[str, int] = {}

    def year(pid: str, seen: frozenset[str]) -> int:
        if pid in out:
            return out[pid]
        prog, p = by_id[pid]
        y = max(start, p.earliest_year or start)
        disc = content.disciplines.get(prog.discipline_of(p))
        if disc is not None and disc.emerges is not None:
            y = max(y, disc.emerges.window[0])
        for r in p.requires:
            if r in by_id and r not in seen:
                y = max(y, year(r, seen | {pid}))
        out[pid] = y
        return y

    for pid in sorted(by_id):
        year(pid, frozenset())
    return out


def check(content: Content) -> Report:
    rep = Report()
    by_id = problems_by_id(content)
    for cyc in _cycles(content):
        rep.errors.append("dependency cycle: " + " -> ".join(cyc))
    if rep.errors:
        return rep  # dates are meaningless with cycles
    eff = effective_years(content)
    end = content.scenario.end_year
    for pid, (prog, p) in sorted(by_id.items()):
        if p.earliest_year is not None and not content.scenario.start_year - 200 <= p.earliest_year <= end:
            rep.errors.append(f"problem {pid}: earliest_year {p.earliest_year} is outside the game")
        for r in p.requires:
            ry = eff.get(r)
            if ry is not None and p.earliest_year is not None and ry > p.earliest_year:
                rep.warnings.append(f"problem {pid} ({prog.id}): dated {p.earliest_year} but needs {r}, "
                                    f"which can't come before {ry}")
        if eff[pid] > end:
            rep.errors.append(f"problem {pid}: unreachable before {end} (first possible {eff[pid]})")
        fw = p.fieldwork
        if fw is not None and fw.place not in content.fieldwork_places:
            rep.errors.append(f"problem {pid}: unknown fieldwork place {fw.place}")
    for d in content.disciplines.values():
        progs = [pr for pr in content.programs.values() if d.id in pr.discipline_ids]
        if len(progs) < MIN_PROGRAMS_PER_DISCIPLINE:
            rep.warnings.append(f"discipline {d.id}: {len(progs)} programs (10 asks for {MIN_PROGRAMS_PER_DISCIPLINE})")
        if d.emerges is not None:
            own = [p for pr in progs for p in pr.problems if pr.discipline_of(p) != d.id]
            # minor problems found before the field exists count too, where a program has them by then
            minors = any(len(pr.discipline_ids) > 1 and (pr.minor_from is None or pr.minor_from < d.emerges.window[1])
                         for pr in progs)
            if d.emerges.trigger.findings and len(own) < d.emerges.trigger.findings and not minors:
                rep.errors.append(f"discipline {d.id}: its trigger needs {d.emerges.trigger.findings} findings but its "
                                  f"programs have only {len(own)} problems in other disciplines to find before it exists")
    for prog in content.programs.values():
        if len(prog.problems) < MIN_NAMED_PROBLEMS:
            rep.warnings.append(f"program {prog.id}: {len(prog.problems)} named problems (10 asks for {MIN_NAMED_PROBLEMS}-20)")
        ids = {p.id for p in prog.problems}
        roots = [p for p in prog.problems if not any(r in ids for r in p.requires)]
        if not roots:
            rep.errors.append(f"program {prog.id}: every problem needs another in the program; nothing can start")
    return rep


def tree(content: Content, prog: ProgramDef) -> list[str]:
    """The program as an indented tree: each problem under the last thing it needs, with its first possible year."""
    eff = effective_years(content)
    by_id = problems_by_id(content)
    ids = {p.id for p in prog.problems}
    children: dict[str | None, list[ProblemDef]] = {}
    for p in prog.problems:
        inside = [r for r in p.requires if r in ids]
        parent = max(inside, key=lambda r: (eff[r], r)) if inside else None
        children.setdefault(parent, []).append(p)
    lines = [f"{prog.name} [{prog.id}] ({', '.join(prog.discipline_ids)}; paradigm {prog.paradigm_id})"]

    def walk(parent: str | None, depth: int) -> None:
        for p in sorted(children.get(parent, []), key=lambda q: (eff[q.id], q.id)):
            other = [r for r in p.requires if r not in ids]
            also = [r for r in p.requires if r in ids and r != parent]
            tags = [p.type] if p.type != "result" else []
            if prog.discipline_of(p) != prog.discipline_ids[0]:
                tags.append(prog.discipline_of(p))
            if p.is_anomaly:
                tags.append("anomaly")
            if p.fieldwork is not None:
                tags.append(f"{p.fieldwork.kind} in {p.fieldwork.place}, {p.fieldwork.terms} term{'' if p.fieldwork.terms == 1 else 's'}")
            if p.min_equipment:
                tags.append(", ".join(f"{k} {v}" for k, v in p.min_equipment.items()))
            extra = "".join([f"  +needs {', '.join(also)}" if also else "",
                             f"  +from {', '.join(f'{r} ({by_id[r][0].id})' for r in other)}" if other else ""])
            lines.append(f"{'  ' * depth}- {eff[p.id]}  {p.name} [{p.id}] d{p.difficulty:g} i{p.importance:g}"
                         + (f" ({'; '.join(tags)})" if tags else "") + extra)
            walk(p.id, depth + 1)

    walk(None, 1)
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m doktorvater.tools.content", description=__doc__.split("\n\n")[0])
    ap.add_argument("--tree", nargs="?", const="*", default=None, metavar="PROGRAM",
                    help="print a program's dependency tree, or a discipline's programs (all if none is named)")
    args = ap.parse_args(argv)
    try:
        content = load_content()
    except Exception as e:  # a file that doesn't load: say why and stop
        print(f"content does not load:\n{e}", file=sys.stderr)
        return 1
    if args.tree is not None:
        if args.tree == "*":
            progs = list(content.programs.values())
        elif args.tree in content.programs:
            progs = [content.programs[args.tree]]
        else:  # a discipline: all its programs
            progs = [pr for pr in content.programs.values() if args.tree in pr.discipline_ids]
            if not progs:
                print(f"no program or discipline {args.tree}", file=sys.stderr)
                return 1
        for prog in progs:
            print("\n".join(tree(content, prog)) + "\n")
    rep = check(content)
    for w in rep.warnings:
        print(f"warning: {w}")
    for e in rep.errors:
        print(f"error: {e}")
    n = sum(len(p.problems) for p in content.programs.values())
    print(f"{len(content.disciplines)} disciplines, {len(content.programs)} programs, {n} named problems: "
          f"{len(rep.errors)} errors, {len(rep.warnings)} warnings")
    return 1 if rep.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
