"""Who knows which problems (04 "Finding problems").

A problem must be conceivable (``problems.is_open``) *and* known to a
character before they can work on it. Everyone knows the minor problems in
their own discipline; everything else is found by reading, learned from an
advisor, heard from friends and colleagues, or opened by one's own published
work. The same rules apply to the player and to NPCs: the player rolls every
term, NPCs once a year with the year's reading, which keeps long games cheap.
"""

from __future__ import annotations

import math

from .. import formulas as F
from ..content import Content
from ..model import ActionType, Character, GameState, Position, Problem

ACADEMIC = (Position.PRIVATDOZENT, Position.EXTRAORDINARIUS, Position.ORDINARIUS, Position.EMERITUS)


def knows(c: Character, p: Problem) -> bool:
    return (p.minor and p.discipline_id == c.discipline_id) or p.id in c.known_problem_ids


def learn(state: GameState, c: Character, p: Problem, how: str | None = None, *, tell_minor: bool = False) -> bool:
    """Make ``p`` known to ``c``. Returns whether it was new. The player is told, as soon as they can work on it
    (``flush_notice``): at once if it is open, or when it becomes possible.
    Minor problems of other fields pass without a word unless ``tell_minor``."""
    from .problems import is_open

    if knows(c, p):
        return False
    c.known_problem_ids.append(p.id)
    if c.id == state.player_character_id and (tell_minor or not p.minor):
        if not is_open(state, p):
            state.question_news[p.id] = "A question you had seen coming can be taken up now"
        elif how:
            state.question_news[p.id] = how
    return True


def reading_months(c: Character, months: dict[ActionType, float]) -> float:
    """Months spent reading this term: the READ row, plus research months with no problem to work on."""
    m = months.get(ActionType.READ, 0.0)
    if c.current_problem_id is None:
        m += months.get(ActionType.RESEARCH, 0.0)
    return m


def published_programs(state: GameState, c: Character) -> set[str]:
    return programs_by_author(state).get(c.id, set())


def programs_by_author(state: GameState) -> dict[str, set[str]]:
    """Every author's programs, in one pass over the findings."""
    out: dict[str, set[str]] = {}
    for f in state.findings.values():
        if f.published:
            for a in f.authors:
                out.setdefault(a.character_id, set()).add(f.program_id)
    return out


def discovery_chance(content: Content, c: Character, p: Problem, months: float, programs: set[str], year: int) -> float:
    ab = content.balance.awareness
    s = c.stats_true
    skill = (ab.insight_weight * s.insight / 10.0 * p.importance_true / ab.importance_reference
             + ab.erudition_weight * s.erudition / 10.0)
    field = 1.0
    if p.discipline_id != c.discipline_id:
        field = (ab.off_field * F.off_discipline_multiplier(s.breadth, content.balance)
                 * content.adjacency(c.discipline_id, p.discipline_id, year))
    if p.program_id in programs:
        field *= ab.program_bonus
    return 1.0 - math.exp(-months * ab.read_rate * max(0.0, skill) * field)


def read(state: GameState, content: Content, c: Character, months: float, open_now: list[Problem],
         by_author: dict[str, set[str]] | None = None) -> None:
    if months <= 0:
        return
    programs = by_author.get(c.id, set()) if by_author is not None else published_programs(state, c)
    for p in open_now:
        if knows(c, p):
            continue
        if state.rng.bernoulli(discovery_chance(content, c, p, months, programs, state.date.year)):
            learn(state, c, p, _reading_how(state, p))


def _reading_how(state: GameState, p: Problem) -> str:
    """Where a reader would have seen the question: the paper it grows out of, if there is one."""
    for req in p.requires:
        f = state.findings.get(state.problems[req].finding_id or "")
        if f is not None:
            authors = " and ".join(state.characters[a.character_id].name for a in f.authors)
            return f"Reading {authors} on “{state.problems[req].name}”, you see a new question"
    return "Reading widely, you notice a question worth asking"


def term_update(state: GameState, content: Content, budgets: dict) -> None:
    """Reading: the player every term; NPCs accumulate and read at year end."""
    from .problems import open_problems

    open_now = [p for p in open_problems(state)]
    for cid in sorted(budgets):
        c = state.characters[cid]
        if not c.alive:
            continue
        m = reading_months(c, budgets[cid].months)
        if cid == state.player_character_id:
            read(state, content, c, m, open_now)
            from . import doubt

            doubt.on_reading(state, content, c, m)  # D3: reading closely raises doubts
        else:
            c.reading_months_year = round(c.reading_months_year + m, 3)
    if not state.date.is_year_end:
        return
    by_author = programs_by_author(state)
    for cid in sorted(budgets):
        c = state.characters[cid]
        if c.alive and cid != state.player_character_id and c.reading_months_year > 0:
            read(state, content, c, c.reading_months_year, open_now, by_author)
            c.reading_months_year = 0.0
            from . import doubt

            doubt.npc_noticing(state, content, c)
    _seminars(state, content)
    _friends(state, content)
    _prune(state)


def _known_open(state: GameState, c: Character) -> list[Problem]:
    from .problems import is_open

    return [state.problems[k] for k in c.known_problem_ids if k in state.problems and is_open(state, state.problems[k])]


def _share(state: GameState, content: Content, giver: Character, taker: Character, p_known: float, p_current: float,
           how: str) -> None:
    """Talk passes on questions; outside the listener's field, only as far as the fields are close."""
    for p in _known_open(state, giver):
        if knows(taker, p):
            continue
        chance = p_current if giver.current_problem_id == p.id else p_known
        chance *= content.adjacency(taker.discipline_id, p.discipline_id, state.date.year)
        if state.rng.bernoulli(chance):
            learn(state, taker, p, how)


def _seminars(state: GameState, content: Content) -> None:
    """Colleagues in the same discipline at the same university talk (once a year)."""
    ab = content.balance.awareness
    groups: dict[tuple[str, str], list[Character]] = {}
    for c in state.living_characters():
        if c.university_id is not None and (c.position in ACADEMIC or c.position == Position.STUDENT
                                            or c.id == state.player_character_id):
            groups.setdefault((c.university_id, c.discipline_id), []).append(c)
    for key in sorted(groups):
        members = groups[key]
        if len(members) < 2:
            continue
        uni = state.universities[key[0]].name
        for taker in members:
            for giver in members:
                if giver.id != taker.id:
                    _share(state, content, giver, taker, ab.seminar_share, ab.seminar_current_share,
                           f"In the seminar at {uni}, {giver.name} raises a question")


def _friends(state: GameState, content: Content) -> None:
    """Friends tell each other what they're thinking about (once a year)."""
    ab = content.balance.awareness
    threshold = content.balance.relationships.friend_threshold
    for key in sorted(state.relationships):
        if state.relationships[key].friendship < threshold:
            continue
        a_id, b_id = key.split("|")
        a, b = state.characters.get(a_id), state.characters.get(b_id)
        if a is None or b is None or not a.alive or not b.alive:
            continue
        _share(state, content, a, b, ab.friend_share, ab.friend_current_share, f"{a.name} writes about a question")
        _share(state, content, b, a, ab.friend_share, ab.friend_current_share, f"{b.name} writes about a question")


def _prune(state: GameState) -> None:
    """Forget closed problems (they're history now) and the dead's agendas."""
    for c in state.characters.values():
        if not c.known_problem_ids:
            continue
        if not c.alive:
            c.known_problem_ids = []
            continue
        c.known_problem_ids = [k for k in c.known_problem_ids if k in state.problems and not state.problems[k].closed]


# --- other ways of learning -----------------------------------------------------------------------------------


def on_publish(state: GameState, content: Content, problem_id: str, author_ids: list[str]) -> None:
    """Publication opens questions: the authors know at once what their result makes possible."""
    nxt = [q for q in state.problems.values() if problem_id in q.requires and not q.closed]
    for cid in author_ids:
        c = state.characters.get(cid)
        if c is None or not c.alive:
            continue
        for q in sorted(nxt, key=lambda q: q.id):
            learn(state, c, q, "Your result opens a new question")


def teach(state: GameState, content: Content, advisor: Character, student: Character, months: float) -> None:
    """Advising passes on the advisor's agenda, the most promising questions first."""
    if months <= 0:
        return
    rate = content.balance.awareness.teach_per_month * months
    n = int(rate) + (1 if state.rng.bernoulli(rate - int(rate)) else 0)
    if n <= 0:
        return
    unknown = [p for p in _known_open(state, advisor) if not knows(student, p)]
    unknown.sort(key=lambda p: (-p.importance_estimate, p.id))
    for p in unknown[:n]:
        learn(state, student, p, f"{advisor.name} suggests a question")


def seed(state: GameState, content: Content, c: Character, chance: float | None = None) -> None:
    """An established scholar arrives knowing much of their own field."""
    from .problems import open_problems

    chance = content.balance.awareness.initial_known_scholar if chance is None else chance
    for p in open_problems(state, c.discipline_id):
        if not p.minor and state.rng.bernoulli(chance):
            learn(state, c, p)


def inherit(state: GameState, heir: Character, old: Character) -> None:
    """An heir takes over the old character's working agenda."""
    for k in old.known_problem_ids:
        p = state.problems.get(k)
        if p is not None and not p.closed:
            learn(state, heir, p)


def flush_notice(state: GameState, content: Content) -> None:
    """Tell the player what they've found: at the end of a term, and right after anything they did that taught them
    something. A question that can't be worked on yet waits until it can. The news comes before the choice of a
    problem, which is drawn up again so that the new questions are in it."""
    from .problems import is_open
    from .research import CHOOSE_PROBLEM, _notice, open_choose_problem

    if not state.question_news and not state.new_discoveries:
        return
    if not state.player.alive:
        state.question_news, state.new_discoveries = {}, []
        return
    found, state.new_discoveries = state.new_discoveries, []
    for pid, how in list(state.question_news.items()):
        p = state.problems.get(pid)
        if p is not None and not p.closed and not is_open(state, p):
            continue  # not yet
        del state.question_news[pid]
        if p is not None and not p.closed:
            found.append(f"{how}: “{p.name}”")
            state.questions_heard[pid] = state.date.index
    if not found:
        return
    choosing = any(d.kind == CHOOSE_PROBLEM for d in state.pending_decisions)
    if choosing:
        state.pending_decisions = [d for d in state.pending_decisions if d.kind != CHOOSE_PROBLEM]
    head = "A question worth working on:" if len(found) == 1 else "Questions worth working on:"
    _notice(state, head + "\n" + "\n".join(f"• {x}." for x in found))
    for x in found:
        state.add_log(x + ".", kind="discovery", character_ids=[state.player_character_id])
    if choosing:
        open_choose_problem(state, content)


RECENT_TERMS = 6


def just_heard(state: GameState) -> list[str]:
    """The questions the player was told of in the last two years, the latest first."""
    now = state.date.index
    state.questions_heard = {k: t for k, t in state.questions_heard.items() if now - t <= RECENT_TERMS}
    return sorted(state.questions_heard, key=lambda k: (-state.questions_heard[k], k))
