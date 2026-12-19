"""The advising pair, advising styles, friendship and rivalry, event chains, contact (12, D5).

**Dyad events.** Advising conflicts come from how student and advisor differ: method (one speculative, the other
pedantic), politics, religion, money, age, background, and whether the student has outgrown the teacher. Each term
one of the player's students may be the occasion (a chance per student, a cooldown per student); the differences
go to the events as hook data (hook ``dyad``), and the events' own conditions decide which fits. Nothing is rolled
from a table: an event that doesn't fit the pair can't fire.

**Styles.** The player's advising style (hands-off, close supervision, patron, students as labor) changes what an
advised month does, and student traits take to it or chafe at it.

**Bond events** come the same way from a friendship or rivalry (hook ``bond``), with the pair's state as data.

**Chains.** An event's ``chain`` effect schedules a follow-up event (hook ``chain``) for the same people some terms
later: a visit becomes a friend's confidence, then a loan, then a repayment or a quarrel.

**Contact.** The player's interactions with someone are recorded: further ones in the same term yield less, and
recent contact slows the fading of a friendship at a distance.
"""

from __future__ import annotations

from ..content import AdvisingStyle, Content
from ..model import ChainStep, Character, EventHook, GameState, Position
from .relationships import friendship


def style_of(content: Content, c: Character) -> AdvisingStyle:
    styles = content.advising.styles
    return styles.get(c.advising_style) or styles.get("balanced") or AdvisingStyle(name="Balanced")


def set_style(state: GameState, content: Content, style_id: str) -> None:
    if style_id not in content.advising.styles:
        raise ValueError(f"no such advising style: {style_id}")
    state.player.advising_style = style_id


def _fit(style: AdvisingStyle, student: Character) -> float:
    traits = set(student.traits) | set(student.hidden_traits)
    if traits & set(style.dislikes):
        return 0.5
    if traits & set(style.likes):
        return 1.5
    return 1.0


def affinity_factor(content: Content, advisor: Character, student: Character) -> float:
    """What the advisor's style does to the affinity an advised month brings (the player only)."""
    st = style_of(content, advisor)
    if st.affinity == 1.0 and not st.likes and not st.dislikes:
        return 1.0
    a = st.affinity
    fit = _fit(st, student)
    return a * fit if a >= 1.0 else a / fit


def training_factor(content: Content, advisor: Character) -> float:
    return style_of(content, advisor).training


def style_term(state: GameState, content: Content) -> None:
    """Each term: Inspiration and resentment from the player's style."""
    p = state.player
    if not p.alive:
        return
    st = style_of(content, p)
    if not (st.inspiration or st.affinity_per_term):
        return
    mx = content.balance.advising.affinity_max
    for s in state.students_index().get(p.id, []):
        if st.inspiration:
            s.stats_true.set("inspiration", min(20.0, max(0.0, s.stats_true.inspiration + st.inspiration * _fit(st, s))))
        if st.affinity_per_term:
            d = st.affinity_per_term * (2.0 - _fit(st, s))
            s.affinity_to_advisor = round(min(mx, max(0.0, s.affinity_to_advisor + d)), 2)


def style_year_end(state: GameState, content: Content) -> None:
    """The patron pays for books, rooms and travel; if the purse is empty, the students notice."""
    p = state.player
    st = style_of(content, p)
    if not p.alive or not st.money:
        return
    students = state.students_index().get(p.id, [])
    cost = st.money * len(students)
    if cost <= 0:
        return
    if p.money >= cost:
        p.money = round(p.money - cost, 2)
    else:
        for s in students:
            s.affinity_to_advisor = round(max(0.0, s.affinity_to_advisor - 5.0), 2)
        from .research import _notice

        _notice(state, "You could not pay what your students have come to expect from you this year; they notice.")


def labor(state: GameState, content: Content, months: dict[str, float]) -> dict[str, float]:
    """Students as labor: a share of the player's students' research months goes to the player's own problem."""
    p = state.player
    st = style_of(content, p)
    if not p.alive or not st.labor_share or p.current_problem_id is None or p.id not in months:
        return months
    out = dict(months)
    extra = 0.0
    for s in state.students_index().get(p.id, []):
        m = out.get(s.id, 0.0)
        if m <= 0 or s.current_problem_id == p.current_problem_id:
            continue
        take = m * st.labor_share
        out[s.id] = m - take
        extra += take * st.labor_efficiency
    out[p.id] = out[p.id] + extra
    return out


def recommendation_factor(state: GameState, content: Content, c: Character) -> float:
    """The patron's word for their own students counts for more."""
    p = state.player
    if p.id in c.advisor_ids and p.alive:
        return style_of(content, p).recommendation
    return 1.0


# --- the advising pair ----------------------------------------------------------------------------------------


def dyad_data(state: GameState, content: Content, a: Character, s: Character) -> dict[str, str]:
    """How the pair differ, as strings for the events' data_in filters."""
    ds = content.advising.dyad
    sg = s.stats_true.insight - s.stats_true.rigor
    ag = a.stats_true.insight - a.stats_true.rigor
    method = "student_speculative" if sg - ag >= ds.method_gap else "student_pedantic" if ag - sg >= ds.method_gap else "same"
    year = state.date.year
    from . import stress

    return {
        "method": method,
        "politics": "same" if s.ideology == a.ideology else "differ",
        "religion": "same" if s.registered_religion == a.registered_religion else "differ",
        "money": "ok" if s.self_funded or s.money >= 300 else "poor",
        "age": "older" if s.age(year) >= 24 else "young",
        "background": s.background or "",
        "outgrown": "yes" if s.stats_true.insight >= a.stats_true.insight + ds.outgrown_insight else "no",
        "affinity": "low" if s.affinity_to_advisor < 30 else "high" if s.affinity_to_advisor >= 70 else "mid",
        "strained": "yes" if stress.level(content, s) >= 2 else "no",
        "style": a.advising_style,
        "ideology": s.ideology,
    }


def dyad_term(state: GameState, content: Content) -> None:
    """Perhaps one of the player's students is the occasion for an advising event this term."""
    p = state.player
    if not p.alive:
        return
    ds = content.advising.dyad
    now = state.date.index
    rng = state.rng
    fired = 0
    for s in state.students_index().get(p.id, []):
        if fired >= ds.max_per_term:
            break
        if now - state.dyad_last.get(s.id, -999) < ds.cooldown_terms or not rng.bernoulli(ds.chance_per_term):
            continue
        state.event_hooks.append(EventHook(kind="dyad", roles={"student": s.id}, data=dyad_data(state, content, p, s)))
        state.dyad_last[s.id] = now  # tried; whether an event fits is up to the events
        fired += 1


# --- friendship and rivalry ------------------------------------------------------------------------------------


def bond_term(state: GameState, content: Content) -> None:
    p = state.player
    if not p.alive:
        return
    bs = content.advising.bond
    rng = state.rng
    if not rng.bernoulli(bs.chance_per_term):
        return
    now = state.date.index
    pool = []
    for oid, rel in state.relations_of(p.id):
        c = state.characters.get(oid)
        if c is None or not c.alive or c.position == Position.STUDENT or now - state.bond_last.get(c.id, -999) < bs.cooldown_terms:
            continue
        fr = rel.friendship
        if fr >= bs.min_friendship or fr <= bs.max_friendship:
            pool.append((c, fr))
    if not pool:
        return
    pool.sort(key=lambda x: x[0].id)
    c, fr = rng.choice(pool)
    state.bond_last[c.id] = now
    pc = state.problems.get(p.current_problem_id or "")
    data = {
        "bond": "friend" if fr > 0 else "rival",
        "same_university": "yes" if c.university_id and c.university_id == p.university_id else "no",
        "same_school": "yes" if c.school_id and c.school_id == p.school_id else "no",
        "same_problem": "yes" if pc is not None and c.current_problem_id == pc.id else "no",
        "same_discipline": "yes" if c.discipline_id == p.discipline_id else "no",
        "ill": "yes" if c.age(state.date.year) >= 60 else "no",
    }
    state.event_hooks.append(EventHook(kind="bond", roles={"other": c.id}, data=data))


# --- chains ------------------------------------------------------------------------------------------------------


def schedule(state: GameState, event_id: str, terms: int, roles: dict[str, str], data: dict) -> None:  # type: ignore[type-arg]
    state.chains.append(ChainStep(event_id=event_id, term=state.date.index + max(1, terms), roles=dict(roles),
                                  data={k: v for k, v in data.items() if isinstance(v, (str, int, float, bool))}))


def due_chains(state: GameState) -> list[ChainStep]:
    now = state.date.index
    due = [c for c in state.chains if c.term <= now]
    state.chains = [c for c in state.chains if c.term > now]
    return due


# --- contact -----------------------------------------------------------------------------------------------------


def contact_factor(state: GameState, content: Content, cid: str) -> float:
    """Gains from another interaction with the same person this term."""
    n = state.contact_count.get(cid, 0)
    return content.advising.contact.repeat_factor ** n


def record_contact(state: GameState, cid: str) -> None:
    state.contact[cid] = state.date.index
    state.contact_count[cid] = state.contact_count.get(cid, 0) + 1


def holds(state: GameState, content: Content, a: str, b: str) -> bool:
    """Whether recent contact by the player holds off the fading between ``a`` and ``b``."""
    pid = state.player_character_id
    other = b if a == pid else a if b == pid else None
    if other is None:
        return False
    last = state.contact.get(other)
    return last is not None and state.date.index - last <= content.advising.contact.hold_terms


def term_start(state: GameState) -> None:
    state.contact_count = {}
    if len(state.contact) > 400:  # forget contact long past
        now = state.date.index
        state.contact = {k: v for k, v in state.contact.items() if now - v <= 12}

