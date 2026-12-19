"""Stress: the felt price of acting against one's nature, convictions and circumstances (10, M9.3).

Stress runs 0..100 with levels at 25, 50 and 75 (content/stress.yaml). It
costs work-months at each level. At level 2 and above a character may take up a
way of coping (drink, withdrawal, temper, melancholy); at level 3 a hidden
vulnerability decides whether stress becomes an episode: one to three terms of
very little work, no lectures, no new students. Episodes are not tied to
Insight and are never presented as a reward (01).

Visibility (design rule 3): the player sees their own stress, its level and
this term's reasons in full; their own vulnerability stays hidden; others'
stress is a word, as reliable as the relationship allows.
"""

from __future__ import annotations

from ..calendar import Term
from ..content import Content
from ..model import SCUTWORK_ACTIONS, ActionType, Character, EventHook, GameState, Position, StressNote
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .budget import TermBudget

A = ActionType
NOTES_KEPT = 36  # the player's recent stress notes (about four years)


def _sd(content: Content):  # type: ignore[no-untyped-def]
    return content.stress


def level(content: Content, c: Character) -> int:
    sd = _sd(content)
    if sd is None:
        return 0
    return sum(1 for t in sd.levels if c.stress >= t)


def in_episode(state: GameState, c: Character) -> bool:
    return c.episode_until is not None and state.date.index <= c.episode_until


def work_multiplier(content: Content, c: Character, term_index: int) -> float:
    """What stress leaves of a character's work-months (pure: used by the budget)."""
    sd = _sd(content)
    if sd is None:
        return 1.0
    if c.episode_until is not None and term_index <= c.episode_until:
        return float(sd.episode["work_multiplier"])
    return float(sd.work_multiplier[level(content, c)])


def word(content: Content, c: Character) -> str:
    sd = _sd(content)
    return sd.words[min(level(content, c), len(sd.words) - 1)] if sd else ""


def add(state: GameState, content: Content, c: Character, amount: float, reason: str, *, chronic: bool = False) -> None:
    """Change ``c``'s stress. A positive, acute change is a stressor: it spoils a quiet vacation. Chronic ones
    (debt, the years without a call, one's temperament at work) don't (09, M9)."""
    if amount == 0 or not c.alive or content.stress is None:
        return
    before = c.stress
    c.stress = round(max(0.0, min(100.0, c.stress + amount)), 2)
    if amount > 0 and not chronic:
        c.stressed_this_term = True
    if c.id == state.player_character_id and c.stress != before:
        moved = c.stress - before
        last = state.stress_notes[-1] if state.stress_notes else None
        if last is not None and last.term == state.date.index and last.reason == reason:
            last.amount = round(last.amount + moved, 1)  # one line per reason per term
        else:
            state.stress_notes.append(StressNote(term=state.date.index, reason=reason, amount=round(moved, 1)))
        state.stress_notes[:] = [n for n in state.stress_notes if abs(n.amount) >= 0.1][-NOTES_KEPT:]


def _has(c: Character, trait: str) -> bool:
    return trait in c.traits or trait in c.hidden_traits


def choice_price(content: Content, c: Character, key: str) -> list[tuple[str, float]]:
    """What a choice would cost (or relieve) ``c``, by trait: [(trait, amount)]."""
    sd = _sd(content)
    if sd is None:
        return []
    return [(t, float(v)) for t, v in sorted(sd.choices.get(key, {}).items()) if _has(c, t)]


def price_parts(content: Content, c: Character, key: str | None,
                against_ideologies: list[str] | None = None) -> list[tuple[float, str]]:
    """What a choice would cost (+) or relieve (-) ``c`` in stress, and why: [(amount, reason)]."""
    parts: list[tuple[float, str]] = []
    if key:
        for t, v in choice_price(content, c, key):
            name = content.traits[t].name if t in content.traits else t
            parts.append((v, f"against your {name} nature" if v > 0 else f"suits your {name} nature"))
    if against_ideologies and c.ideology in against_ideologies and content.stress is not None:
        cost = content.stress.against_conviction * c.conviction
        if cost >= 1:
            parts.append((cost, "against your convictions"))
    return parts


def _signed(v: float) -> str:
    return f"+{v:.0f}" if v > 0 else f"\u2212{abs(v):.0f}"


def price_label(content: Content, c: Character, key: str | None, against_ideologies: list[str] | None = None) -> str:
    """The net price shown next to an option, e.g. " (+15 stress)"; the reasons are in price_tip."""
    parts = price_parts(content, c, key, against_ideologies)
    total = sum(v for v, _ in parts)
    return f" ({_signed(total)} stress)" if parts and round(total) != 0 else ""


def describe_parts(parts: list[tuple[float, str]]) -> str:
    """"Stress +10: against your Ambitious nature." (reasons in brackets when there are several)."""
    total = sum(v for v, _ in parts)
    if len(parts) == 1:
        return f"Stress {_signed(total)}: {parts[0][1]}."
    return f"Stress {_signed(total)}: " + "; ".join(f"{why} ({_signed(v)})" for v, why in parts) + "."


def price_tip(content: Content, c: Character, key: str | None, against_ideologies: list[str] | None = None,
              *, extra: str | None = None, others: list[str] | None = None) -> str | None:
    """The hover text for an option: its stress for ``c`` and why, or that it leaves their stress alone.

    ``others`` are lines about other people's stress; ``extra`` is anything else worth saying.
    """
    parts = price_parts(content, c, key, against_ideologies)
    lines = []
    if parts:
        lines.append(describe_parts(parts))
    elif key or against_ideologies or others:
        lines.append("No effect on your stress.")
    lines += others or []
    if extra:
        lines.append(extra)
    return " ".join(lines) if lines else None


def choice(state: GameState, content: Content, c: Character, key: str) -> float:
    """``c`` makes a choice named in stress.yaml's ``choices``. Returns the change."""
    total = 0.0
    for t, v in choice_price(content, c, key):
        name = content.traits[t].name if t in content.traits else t
        add(state, content, c, v, f"{'against' if v > 0 else 'true to'} your {name} nature")
        total += v
    return total


def against_conviction(state: GameState, content: Content, c: Character, ideologies: list[str]) -> float:
    """An event choice that cuts against ``c``'s ideology: 30 x conviction (a lukewarm liberal shrugs)."""
    if content.stress is None or c.ideology not in ideologies:
        return 0.0
    cost = content.stress.against_conviction * c.conviction
    add(state, content, c, cost, "acting against your convictions")
    if c.id == state.player_character_id and cost >= 5:
        state.add_log(f"{c.name} acts against their convictions.", kind="stress", character_ids=[c.id],
                      epigraph="stress")
    return cost


def maybe_flip(state: GameState, content: Content, c: Character, key: str, chance: float) -> None:
    """Acting against type can change you: a trait the choice cut against may turn into its opposite."""
    for t, v in choice_price(content, c, key):
        if v <= 0 or t not in c.traits:
            continue
        opposite = content.traits[t].opposite if t in content.traits else None
        if opposite and state.rng.bernoulli(chance):
            c.traits.remove(t)
            if opposite not in c.traits:
                c.traits.append(opposite)
            state.add_log(f"{c.name} is no longer {content.traits[t].name.lower()}: "
                          f"they have become {content.traits[opposite].name.lower()}.", kind="trait", character_ids=[c.id])
            return


def circumstance(state: GameState, content: Content, c: Character, key: str, reason: str,
                 multiplier: float = 1.0) -> None:
    sd = _sd(content)
    if sd is not None:
        add(state, content, c, float(sd.circumstance[key]) * multiplier, reason)


# --- per term -----------------------------------------------------------------------------------


def allocation_stress(content: Content, c: Character, months: dict[ActionType, float], *, vacation: bool,
                      n_students: int) -> list[tuple[str, float, ActionType | None]]:
    """Stress from how a term's months are spent, by temperament: [(reason, amount, action)]. Pure."""
    sd = _sd(content)
    if sd is None:
        return []
    out: list[tuple[str, float, ActionType | None]] = []
    total = sum(months.values()) or 1.0
    for t, rule in sorted(sd.temperament.items()):
        if not _has(c, t):
            continue
        name = content.traits[t].name if t in content.traits else t
        for a, rate in rule.get("per_month", {}).items():
            m = months.get(A(a), 0.0)
            if m > 0:
                out.append((f"you are {name}", rate * m, A(a)))
        if not rule.get("relief_vacation_only") or vacation:
            for a, rate in rule.get("relief_per_month", {}).items():
                m = months.get(A(a), 0.0)
                if m > 0:
                    out.append((f"you are {name}", rate * m, A(a)))
        over = rule.get("students_over")
        if over and n_students > over["count"]:
            out.append((f"you are {name}: {n_students} students", over["per_student"] * (n_students - over["count"]), A.ADVISE))
        bench = rule.get("bench_share_over")
        if bench and (months.get(A.RESEARCH, 0.0) + months.get(A.READ, 0.0)) / total >= bench["share"]:
            out.append((f"you are {name}: all bench, no company", float(bench["stress"]), A.RESEARCH))
    return out


def term_update(state: GameState, content: Content, budgets: dict[str, TermBudget]) -> None:
    """Allocation, circumstance and recovery for everyone who worked this term; episodes start and end."""
    sd = _sd(content)
    if sd is None:
        return
    now = state.date.index
    vacation = state.date.term == Term.VACATION
    index = state.students_index()
    cs, rec = sd.circumstance, sd.recovery
    friends_here = _friends_here(state, content)
    for cid in sorted(budgets):
        c = state.characters[cid]
        if not c.alive or c.position == Position.STUDENT:
            continue
        b = budgets[cid]
        k = b.terms  # a background character's budget is a whole year (10, M10): everything per term, ×3
        for reason, amount, _ in allocation_stress(content, c, b.months, vacation=vacation,
                                                   n_students=len(index.get(cid, []))):
            add(state, content, c, amount, reason, chronic=True)
        if c.money < 0:
            add(state, content, c, cs["debt_per_term"] * k, "debt", chronic=True)
        if c.position == Position.PRIVATDOZENT and c.doctorate_term is not None:
            if (now - c.doctorate_term) / 3 > cs["privatdozent_years_free"]:
                add(state, content, c, cs["privatdozent_per_term"] * k, "years as a Privatdozent without a call", chronic=True)
        scut = b.teaching_months * b.scutwork_multiplier + sum(
            b.months.get(a, 0.0) * b.scutwork_multiplier for a in SCUTWORK_ACTIONS)
        if scut / k > cs["scutwork_over"]["months"]:
            add(state, content, c, cs["scutwork_over"]["stress"] * k, "too much scutwork", chronic=True)
        # Coping brings its own relief.
        if _coped(c, "drinker"):
            add(state, content, c, sd.coping["drinker_relief"] * k, "drink")
        if _coped(c, "recluse") and (b.months.get(A.RESEARCH, 0) + b.months.get(A.READ, 0)) >= 0.6 * (b.total_months or 1):
            add(state, content, c, sd.coping["recluse_relief"] * k, "solitude")
        # Recovery.
        if k > 1:  # a year: one vacation and the teaching terms
            if not c.stressed_this_term:
                add(state, content, c, rec["vacation"], "a quiet vacation")
            add(state, content, c, rec["teaching_term"] * (k - 1), "the ordinary run of a term")
        elif vacation:
            if not c.stressed_this_term:
                add(state, content, c, rec["vacation"], "a quiet vacation")
        else:
            add(state, content, c, rec["teaching_term"], "the ordinary run of a term")
        n = friends_here.get(cid, 0)
        if n:
            add(state, content, c, max(rec["friend_relief_max"], rec["friend_same_university"] * n) * k, "friends close by")
        c.stressed_this_term = False
        _episodes(state, content, c, now)


def _coped(c: Character, trait: str) -> bool:
    return f"coping:{trait}" in c.marks


def _friends_here(state: GameState, content: Content) -> dict[str, int]:
    th = content.balance.relationships.friend_threshold
    out: dict[str, int] = {}
    chars = state.characters
    for key in [k for k, rel in state.relationships.items() if rel.friendship >= th]:
        a, b = key.split("|")
        ca, cb = chars.get(a), chars.get(b)
        if ca and cb and ca.university_id is not None and ca.university_id == cb.university_id:
            out[a] = out.get(a, 0) + 1
            out[b] = out.get(b, 0) + 1
    return out


def _episodes(state: GameState, content: Content, c: Character, now: int) -> None:
    sd = _sd(content)
    ep = sd.episode
    if c.episode_until is not None and now > c.episode_until:
        c.episode_until = None
        c.stress = min(c.stress, float(ep["stress_after"]))
        if c.id == state.player_character_id:
            state.add_log(f"{c.name} is able to work again.", kind="stress", character_ids=[c.id])
        return
    if c.episode_until is not None or level(content, c) < 3:
        return
    if not state.rng.bernoulli(c.vulnerability * float(ep["chance_per_term"])):
        return
    lo, hi = ep["terms"]
    c.episode_until = now + state.rng.randint(int(lo), int(hi))
    p = state.player
    if c.id == p.id:
        from .research import _notice

        state.add_log(f"{c.name} breaks down and cannot work.", kind="stress", character_ids=[c.id])
        _notice(state, "You cannot go on as you have been. For a while you will do very little: no lectures, no new "
                       "students, only a little work. Friends and a quiet vacation help; so does time.")
        return
    state.add_log(f"{c.name} is unwell and withdraws from work for a time.", kind="stress", character_ids=[c.id])
    if p.alive and (p.id in c.advisor_ids or (c.university_id is not None and c.university_id == p.university_id
                                               and c.position in (Position.PRIVATDOZENT, Position.EXTRAORDINARIUS,
                                                                  Position.ORDINARIUS))):
        state.event_hooks.append(EventHook(kind="episode", roles={"sufferer": c.id}))


# --- yearly -------------------------------------------------------------------------------------


def year_end(state: GameState, content: Content) -> None:
    """Coping traits at level 2+; drink's toll on Rigor; acting against type four years running may change you."""
    sd = _sd(content)
    if sd is None:
        return
    rng = state.rng
    for c in state.living_characters():
        if c.position == Position.STUDENT:
            continue
        lv = level(content, c)
        coped = any(m.startswith("coping:") for m in c.marks)
        if lv >= 2 and (lv >= 3 or not coped) and rng.bernoulli(float(sd.coping["chance_per_year"])):
            options = [t for t in sd.coping["traits"] if t in content.traits and not _has(c, t)]
            if options:
                t = rng.choice(sorted(options))
                c.traits.append(t)
                c.marks.append(f"coping:{t}")
                if c.id == state.player_character_id:
                    state.add_log(f"{c.name} has become {content.traits[t].name.lower()}.", kind="stress",
                                  character_ids=[c.id])
        if _coped(c, "drinker"):
            lo = content.balance.stats.min
            c.stats_true.set("rigor", max(lo, c.stats_true.rigor + float(sd.coping["drinker_rigor_per_year"])))
        _against_type_year(state, content, c)


def _against_type_year(state: GameState, content: Content, c: Character) -> None:
    sd = _sd(content)
    alloc = c.allocation or {}
    social = alloc.get(A.CULTIVATE, 0.0) + alloc.get(A.CORRESPOND, 0.0)
    bench = alloc.get(A.RESEARCH, 0.0) + alloc.get(A.READ, 0.0)
    checks = {"solitary": social >= 0.25, "gregarious": bench >= 0.8}
    for t, against in checks.items():
        if t not in c.traits:
            c.against_type_years.pop(t, None)
            continue
        years = c.against_type_years.get(t, 0) + 1 if against else 0
        c.against_type_years[t] = years
        if years >= sd.allocation_flip_years and state.rng.bernoulli(sd.allocation_flip_chance):
            opposite = content.traits[t].opposite
            c.traits.remove(t)
            if opposite and opposite not in c.traits:
                c.traits.append(opposite)
            c.against_type_years.pop(t, None)
            state.add_log(f"Years of it have changed {c.name}: no longer {content.traits[t].name.lower()}.",
                          kind="trait", character_ids=[c.id])


# --- what the player can tell of others ---------------------------------------------------------


def others_word(state: GameState, content: Content, c: Character) -> tuple[str | None, str]:
    """What the player can tell of someone's state of mind: (word or None if unknown, how reliable)."""
    p = state.player
    if c.id == p.id:
        return word(content, c), "exact"
    from .relationships import friendship

    f = friendship(state, p.id, c.id)
    same = c.university_id is not None and c.university_id == p.university_id
    charm = p.stats_true.charm
    if in_episode(state, c) and (same or p.id in c.advisor_ids or f >= 40):
        return "unwell, not working", "accurate"
    if (p.id in c.advisor_ids and c.advised_months_last_term > 0) or (f >= 60 and same) or (same and charm >= 15):
        return word(content, c), "accurate"
    if f >= 40 or same or charm >= 13:
        # Approximate: off by a level, half the time, unless they're at ease.
        true = level(content, c)
        seen = true
        if true > 0 and (sum(map(ord, c.id)) + state.date.year) % 2 == 0:  # deterministic, not hash()
            seen = true - 1
        return content.stress.words[seen] if content.stress else None, "approximate"
    return None, "unknown"
