"""Programs in play (04 "Programs in play"): stake and health.

Both are computed from what the world can see (importance estimates,
confidence, refutations), never from hidden truth, so the view can show them.
"""

from __future__ import annotations

from ..model import Finding, GameState
from . import testing

HEALTH_WINDOW_YEARS = 20


def published_by_program(state: GameState) -> dict[str, list[Finding]]:
    """Published findings grouped by program, in one pass (callers pass a group on to the functions below)."""
    out: dict[str, list[Finding]] = {}
    for f in state.findings.values():
        if f.published:
            out.setdefault(f.program_id, []).append(f)
    return out


def _published(state: GameState, program_id: str, published: list[Finding] | None) -> list[Finding]:
    if published is not None:
        return published
    return [f for f in state.findings.values() if f.program_id == program_id and f.published]


def stakes(state: GameState, program_id: str, published: list[Finding] | None = None) -> dict[str, float]:
    """Each author's visible contribution to a program: importance estimate x confidence x credit."""
    out: dict[str, float] = {}
    for f in _published(state, program_id, published):
        for a in f.authors:
            out[a.character_id] = out.get(a.character_id, 0.0) + testing.estimated_contribution(f, a.credit_share)
    return out


def share(state: GameState, program_id: str, member_ids: set[str], published: list[Finding] | None = None) -> float:
    """A group's stake in a program: its share of everyone's visible contribution (0..1)."""
    s = stakes(state, program_id, published)
    total = sum(s.values())
    return sum(v for cid, v in s.items() if cid in member_ids) / total if total > 0 else 0.0


def health(state: GameState, program_id: str, published: list[Finding] | None = None) -> tuple[str, float, float, int]:
    """Progressive, steady or degenerating, judged from the last twenty years of published work.

    Returns (label, share of recent findings that later work has built on, share refuted, recent count).
    A program whose results get built on is opening questions; one whose results get refuted is patching holes.
    """
    since = (state.date.year - HEALTH_WINDOW_YEARS) * 3
    pub = _published(state, program_id, published)
    recent = [f for f in pub if (f.published_term or 0) >= since]
    if len(recent) < 3:
        return ("young" if not pub else "quiet"), 0.0, 0.0, len(recent)
    built = sum(1 for f in recent if f.built_on > 0) / len(recent)
    refuted = sum(1 for f in recent if f.refuted) / len(recent)
    if refuted >= 0.2 or (built < 0.15 and len(recent) >= 6):
        label = "degenerating"
    elif built >= 0.35 and refuted <= 0.1:
        label = "progressive"
    else:
        label = "steady"
    return label, round(built, 3), round(refuted, 3), len(recent)


def depths(state: GameState, program_id: str, problem_ids: list[str] | None = None) -> dict[str, int]:
    """How far down the dependency tree each of the program's problems sits (0 = needs nothing)."""
    out: dict[str, int] = {}
    ids = problem_ids if problem_ids is not None else [pid for pid in state.problems if state.problems[pid].program_id == program_id]
    for root in sorted(ids):
        # iteratively: minor problems build long chains on one another
        stack, on_stack = [root], {root}
        while stack:
            pid = stack[-1]
            if pid in out:
                stack.pop()
                on_stack.discard(pid)
                continue
            reqs = [r for r in state.problems[pid].requires if r in state.problems]
            todo = [r for r in reqs if r not in out and r not in on_stack]
            if todo:
                stack.extend(todo)
                on_stack.update(todo)
                continue
            out[pid] = 1 + max((out.get(r, 0) for r in reqs), default=-1)
            stack.pop()
            on_stack.discard(pid)
    return out
