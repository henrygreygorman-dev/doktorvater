"""The lineage: who descends from whom, and who still considers themselves yours."""

from __future__ import annotations

from dataclasses import dataclass

from ..content import Content
from ..model import Character, GameState, Position


def students_of_any(state: GameState, advisor_id: str) -> list[Character]:
    """Everyone (alive or not, any career stage) who had this advisor, in id order."""
    return [state.characters[k] for k in sorted(state.characters) if advisor_id in state.characters[k].advisor_ids]


def current_students(state: GameState, advisor_id: str) -> list[Character]:
    return [c for c in students_of_any(state, advisor_id) if c.alive and c.position == Position.STUDENT]


@dataclass(frozen=True)
class LineageEntry:
    character_id: str
    depth: int
    parent_id: str | None


def descendants(state: GameState, root_id: str) -> list[LineageEntry]:
    """Depth-first walk of the academic family tree below ``root_id`` (root included, depth 0)."""
    out: list[LineageEntry] = []
    seen: set[str] = set()

    def walk(cid: str, depth: int, parent: str | None) -> None:
        if cid in seen:
            return
        seen.add(cid)
        out.append(LineageEntry(cid, depth, parent))
        for s in students_of_any(state, cid):
            walk(s.id, depth + 1, cid)

    walk(root_id, 0, None)
    return out


def chain_affinity(state: GameState, ancestor_id: str, descendant_id: str) -> float | None:
    """The weakest affinity link on the best path from descendant up to ancestor (None if not related).

    With co-advising a student can have two advisors, so take the best path.
    """
    memo: dict[str, float | None] = {}

    def best(cid: str) -> float | None:
        if cid == ancestor_id:
            return float("inf")
        if cid in memo:
            return memo[cid]
        memo[cid] = None  # guards against cycles
        c = state.characters[cid]
        result: float | None = None
        for aid in sorted(c.advisor_ids):
            up = best(aid)
            if up is not None:
                link = min(up, c.affinity_to_advisor)
                result = link if result is None else max(result, link)
        memo[cid] = result
        return result

    value = best(descendant_id)
    return None if value is None or value == float("inf") else value


@dataclass(frozen=True)
class HeirCandidate:
    character_id: str
    eligible: bool
    reason: str  # why eligible ("affinity chain 55") or not ("affinity 32 < 40")
    lost_student: bool = False


def heir_candidates(state: GameState, content: Content) -> list[HeirCandidate]:
    """Possible heirs for the current player character, eligible ones first.

    08: living descendants aged >= 20 whose affinity chain to the current
    character is >= heir_affinity. If none, the "lost student" rule: any
    living member of the whole lineage with affinity >= lost_student_affinity.
    """
    sb = content.balance.succession
    year = state.date.year
    current = state.player_character_id
    out: list[HeirCandidate] = []

    for e in descendants(state, current)[1:]:
        c = state.characters[e.character_id]
        if not c.alive:
            continue
        aff = chain_affinity(state, current, c.id)
        if c.age(year) < sb.heir_min_age:
            out.append(HeirCandidate(c.id, False, f"too young ({c.age(year)})"))
        elif aff is None or aff < sb.heir_affinity:
            out.append(HeirCandidate(c.id, False, f"affinity {aff or 0:.0f} < {sb.heir_affinity:.0f}"))
        else:
            out.append(HeirCandidate(c.id, True, f"affinity {aff:.0f}"))

    if any(h.eligible for h in out):
        return sorted(out, key=lambda h: (not h.eligible, h.character_id))

    # The lost-student rule: anyone in the wider lineage who still feels some loyalty.
    known = {h.character_id for h in out}
    for e in descendants(state, state.lineage_root_id)[1:]:
        c = state.characters[e.character_id]
        if not c.alive or c.id == current or c.id in known or c.age(year) < sb.heir_min_age:
            continue
        if c.affinity_to_advisor >= sb.lost_student_affinity:
            out.append(HeirCandidate(c.id, True, f"a lost student, affinity {c.affinity_to_advisor:.0f}", lost_student=True))
    # Your own descendants who fell short of the heir threshold may still qualify as lost students.
    for i, h in enumerate(out):
        if h.eligible:
            continue
        c = state.characters[h.character_id]
        if c.affinity_to_advisor >= sb.lost_student_affinity and c.age(year) >= sb.heir_min_age:
            out[i] = HeirCandidate(c.id, True, f"a lost student, affinity {c.affinity_to_advisor:.0f}", lost_student=True)
    return sorted(out, key=lambda h: (not h.eligible, h.character_id))
