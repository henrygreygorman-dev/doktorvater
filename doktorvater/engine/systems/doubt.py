"""Doubt, replication and refutation (12, D3).

Every unsound finding has a hidden flaw type. Characters **notice** problems when they read a finding or build on it
(the chance depends on the flaw and on the stats that catch it, and on who wrote it); a notice is a **doubt** (a
flag), kept privately. A replication gives a **reading**: the hidden truth plus noise plus bias (deference to the
eminent, friendship, hostility, the other side of a paradigm), shown to the player only as a verbal band. After a
reading one may sit on it, support the finding, write privately to its author, hand it to someone else, or attack it
(query, correction, full refutation). An attack resolves in two stages: persuasion now (not decided by truth) and
vindication later, when the truth comes out. Authors answer: concede, quarrel in public (a Streit), patch, audit
their attacker, or ignore it. NPCs attack only when importance, a reason to doubt and a clear reading line up, or
out of a grudge and poor judgment; most false results die by neglect.

Programs: findings are core or peripheral; doubts, failed builds and attacks add to a program's anomalies, which
feed the strain on its paradigm; doubts held back are its latent doubt, released in a wave when its head dies or
retires, when an eminent defector attacks its core, or when its paradigm falls.
"""

from __future__ import annotations

import math

from .. import formulas as F
from ..content import Content, DoubtSettings
from ..decisions import open_decision, register_resolver
from ..model import Attack, Character, Decision, DecisionOption, Doubt, Finding, GameState, Position, Replication, Streit
from .relationships import change as change_friendship
from .relationships import friendship

READING = "reading"  # the player's decision after a replication
ATTACKED = "attacked"  # the player's work is publicly attacked
LETTER = "letter_received"  # someone writes privately about the player's work

INTENSITIES = ("query", "correction", "full")
WORKING = (Position.PRIVATDOZENT, Position.EXTRAORDINARIUS, Position.ORDINARIUS)
BANDS = ((1.0, "strongly supports"), (0.35, "leans toward supporting"), (-0.35, "is inconclusive"),
         (-1.0, "leans against"), (-99.0, "strongly against"))
_SENTENCE = {"strongly supports": "strongly supports the result", "leans toward supporting": "leans toward supporting the result",
             "is inconclusive": "is inconclusive about the result", "leans against": "leans against the result",
             "strongly against": "is strongly against the result"}


def settings(content: Content) -> DoubtSettings:
    assert content.doubt is not None
    return content.doubt.settings


def _key(fid: str, cid: str) -> str:
    return f"{fid}|{cid}"


def doubt_of(state: GameState, f: Finding, c: Character) -> Doubt | None:
    return state.doubts.get(_key(f.id, c.id))


def lead_author(state: GameState, f: Finding) -> Character:
    a = max(f.authors, key=lambda x: (x.credit_share, x.character_id))
    return state.characters[a.character_id]


def is_author(f: Finding, c: Character) -> bool:
    return any(a.character_id == c.id for a in f.authors)


def _discipline(state: GameState, f: Finding) -> str:
    return state.problems[f.problem_id].discipline_id


def _rb(content: Content):  # type: ignore[no-untyped-def]
    return content.balance.relationships


# --- at publication ------------------------------------------------------------------------------------------------


def tag_finding(state: GameState, content: Content, f: Finding) -> None:
    """A new finding's hidden flaw type (if unsound), and whether its program stands on it."""
    if content.doubt is None:
        return
    p = state.problems[f.problem_id]
    if not f.sound_true:
        w = content.doubt.flaw_weights(p.discipline_id)
        kinds = sorted(k for k, v in w.items() if v > 0)
        f.flaw = state.rng.weighted_choice(kinds, [w[k] for k in kinds])
    same = [q for q in state.problems.values() if q.program_id == p.program_id]
    rests = any(state.problems[r].program_id == p.program_id for r in p.requires if r in state.problems)
    dependents = sum(1 for q in same if p.id in q.requires)
    f.core = not rests or dependents >= 2


# --- noticing (D3.2) ------------------------------------------------------------------------------------------------


def _opposed_paradigm(state: GameState, content: Content, c: Character, f: Finding) -> bool:
    prog = content.programs.get(f.program_id)
    if prog is None or prog.paradigm_id is None:
        return False
    for pid, ps in state.paradigms.items():
        st = ps.stances.get(c.id)
        if st is None:
            continue
        pd = content.paradigms[pid]
        if st == "converts" and pd.challenges == prog.paradigm_id:
            return True
        if st == "resists" and pid == prog.paradigm_id:
            return True
    return False


def _school(state: GameState, a: Character, b: Character) -> bool:
    return a.id in b.advisor_ids or b.id in a.advisor_ids


def scrutiny(state: GameState, content: Content, c: Character, f: Finding) -> float:
    """How hard a reader looks: harder at rivals and across a paradigm contest, more kindly at friends and school."""
    s = settings(content)
    rb = _rb(content)
    out = 1.0
    authors = [state.characters[a.character_id] for a in f.authors]
    fr = max(friendship(state, c.id, a.id) for a in authors)
    if fr >= rb.friend_threshold:
        out *= s.scrutiny_friend
    elif min(friendship(state, c.id, a.id) for a in authors) <= rb.rival_threshold:
        out *= s.scrutiny_rival
    if any(_school(state, c, a) for a in authors):
        out *= s.scrutiny_school
    if _opposed_paradigm(state, content, c, f):
        out *= s.scrutiny_paradigm
    p = state.problems.get(f.problem_id)
    if p is not None and content.fields.contest:  # D6.4: policy-relevant work is read harder
        out *= content.fields.contest.get(p.discipline_id, 1.0)
    return out


def sensitivity(content: Content, c: Character, flaw: str) -> float:
    assert content.doubt is not None
    w = content.doubt.sensitivity.get(flaw, {"rigor": 1.0})
    st = c.stats_true
    return sum(getattr(st, k) * v for k, v in w.items()) / max(1e-9, sum(w.values())) / 10.0


def add_doubt(state: GameState, content: Content, c: Character, f: Finding, strength: float, source: str) -> Doubt:
    d = state.doubts.get(_key(f.id, c.id))
    if d is None:
        d = Doubt(finding_id=f.id, character_id=c.id, strength=round(strength, 3), source=source, term=state.date.index)
        state.doubts[d.finding_id + "|" + d.character_id] = d
        add_anomaly(state, content, f.program_id, settings(content).anomaly_flag)
    elif strength > d.strength:
        d.strength = round(strength, 3)
    return d


def notice(state: GameState, content: Content, c: Character, f: Finding, source: str, months: float = 1.0) -> Doubt | None:
    """Whether ``c``, looking at ``f`` for ``months``, comes away with a reason to doubt it."""
    if content.doubt is None or not f.published or f.refuted or is_author(f, c) or not c.alive or months <= 0:
        return None
    s = settings(content)
    rng = state.rng
    k = scrutiny(state, content, c, f)
    if not f.sound_true:
        sens = sensitivity(content, c, f.flaw or "calculation")
        rate = s.notice_rate * sens * k * (s.fabrication_factor if f.flaw == "fabrication" else 1.0)
        if not rng.bernoulli(1.0 - math.exp(-rate * months)):
            return None
        strength = rng.uniform(0.4, 1.0) * min(1.5, sens)
    else:
        st = c.stats_true
        rate = s.false_flag_rate * max(0.2, 1.0 + s.false_flag_slope * (st.insight - st.rigor)) * k * k
        if not rng.bernoulli(1.0 - math.exp(-rate * months)):
            return None
        strength = rng.uniform(0.2, 0.7)
    d = add_doubt(state, content, c, f, strength, source)
    mine = state.problems.get(c.current_problem_id or "")
    matters = f.importance_estimate >= 3.0 or (mine is not None and f.problem_id in mine.requires)
    if c.id == state.player_character_id and d.acted is None and d.reading_n == 0 and d.strength >= 0.5 and matters:
        from .research import _names, _notice

        p = state.problems[f.problem_id]
        how = {"read": "Reading", "built_on": "Building on", "failed_build": "After your work on it failed, going over"}
        _notice(state, f"{how.get(source, 'Looking at')} {_names(state, f)}’s “{p.name}”, something doesn't sit right "
                       f"with you ({word(d.strength)}). You could replicate it (Literature tab) to see for yourself.")
    return d


def word(strength: float) -> str:
    return "a strong doubt" if strength >= 0.9 else "a doubt" if strength >= 0.5 else "a faint unease"


def on_reading(state: GameState, content: Content, c: Character, months: float) -> None:
    """The player's reading months: they look hard at a few findings in their field and those their work rests on."""
    if content.doubt is None or months <= 0:
        return
    s = settings(content)
    pool = _field_findings(state, c)
    if not pool:
        return
    n = min(len(pool), s.reading_findings)
    picks = state.rng.sample(pool, n)
    for f in picks:
        notice(state, content, c, f, "read", months / n)


def _field_findings(state: GameState, c: Character) -> list[Finding]:
    """Published, standing work the character would read: what their current problem rests on, and the top of their
    field by importance."""
    out: dict[str, Finding] = {}
    p = state.problems.get(c.current_problem_id or "")
    if p is not None:
        for req in p.requires:
            fid = state.problems[req].finding_id
            if fid and fid in state.findings and not state.findings[fid].refuted:
                out[fid] = state.findings[fid]
    top = state.term_cached(f"doubt_top:{c.discipline_id}", lambda: sorted(
        (f for f in state.findings.values()
         if f.published and not f.refuted and state.problems[f.problem_id].discipline_id == c.discipline_id),
        key=lambda f: (-f.importance_estimate, f.id))[:15])
    for f in top:
        out.setdefault(f.id, f)
    return [f for k, f in sorted(out.items()) if not is_author(f, c) and not f.refuted]


def npc_noticing(state: GameState, content: Content, c: Character) -> None:
    """Year end, for an NPC who read: sparse, one finding at most."""
    if content.doubt is None or not state.rng.bernoulli(settings(content).npc_notice_chance):
        return
    pool = _field_findings(state, c)
    if pool:
        notice(state, content, c, state.rng.choice(pool), "read", 2.0)


def on_build(state: GameState, content: Content, c: Character, deps: list[Finding], failed: bool) -> None:
    """Building on findings is reading them closely; an unexplained failure, more so."""
    if content.doubt is None:
        return
    s = settings(content)
    for f in deps:
        if failed:
            add_anomaly(state, content, f.program_id, s.anomaly_failed_build / max(1, len(deps)))
        else:
            add_anomaly(state, content, f.program_id, -s.anomaly_progress)
        notice(state, content, c, f, "failed_build" if failed else "built_on",
               s.failed_build_months if failed else s.build_notice_months)


def add_anomaly(state: GameState, content: Content, program_id: str, amount: float) -> None:
    v = round(max(0.0, state.program_anomalies.get(program_id, 0.0) + amount), 3)
    if v <= 0:
        state.program_anomalies.pop(program_id, None)
    else:
        state.program_anomalies[program_id] = v


def anomaly_strain(state: GameState, content: Content, programs: set[str]) -> float:
    if content.doubt is None:
        return 0.0
    s = settings(content)
    return min(s.strain_cap, s.strain_weight * sum(state.program_anomalies.get(p, 0.0) for p in programs))


def program_word(state: GameState, content: Content, program_id: str) -> str:
    a = state.program_anomalies.get(program_id, 0.0)
    return "progressive" if a < 1 else "murmurs of doubt" if a < 3 else "degenerating"


def latent_doubt(state: GameState, program_id: str) -> float:
    """Doubts about a program's standing findings that nobody has acted on (hidden)."""
    out = 0.0
    for d in state.doubts.values():
        f = state.findings.get(d.finding_id)
        if f is not None and f.program_id == program_id and not f.refuted and d.acted in (None, "sit"):
            out += d.strength
    return round(out, 3)


# --- the reading (D3.3) -------------------------------------------------------------------------------------------


def reading_sigma(state: GameState, content: Content, c: Character, f: Finding) -> float:
    from . import equipment

    s = settings(content)
    assert content.doubt is not None
    p = state.problems[f.problem_id]
    sigma = content.doubt.verb(p.discipline_id).sigma
    sigma *= (12.0 / max(4.0, c.stats_true.rigor)) ** 0.7
    sigma *= 1.0 + s.difficulty_sigma * max(0.0, math.log(max(1.0, p.difficulty) / 100.0))
    if equipment.lacking(state, c, p):
        sigma *= 1.4
    from .collections import sigma_factor

    return sigma * sigma_factor(state, content, c, p.discipline_id)  # D6.2: the specimens at hand


def bias(state: GameState, content: Content, c: Character, f: Finding) -> float:
    s = settings(content)
    author = lead_author(state, f)
    out = 0.0
    if not ({"combative", "ambitious"} & (set(c.traits) | set(c.hidden_traits))):
        out += s.deference * min(1.0, author.prestige / 200.0)
    fr = friendship(state, c.id, author.id)
    out += s.friendship_bias * max(0.0, fr) / 100.0
    out -= s.hostility_bias * max(0.0, -fr) / 100.0
    if _opposed_paradigm(state, content, c, f):
        out -= s.paradigm_bias
    return out


def draw_reading(state: GameState, content: Content, c: Character, f: Finding) -> float:
    truth = 1.0 if f.sound_true else -1.0
    return truth + state.rng.normal(0.0, reading_sigma(state, content, c, f)) + bias(state, content, c, f)


def band(value: float) -> str:
    return next(w for lim, w in BANDS if value >= lim)


def shown_band(content: Content, c: Character, value: float) -> str:
    """What the reader believes: the overconfident (Inspiration well above Rigor) see one step too sure."""
    s = settings(content)
    if c.stats_true.inspiration - c.stats_true.rigor >= s.overconfident_gap:
        if 0.35 <= value < 1.0:
            value = 1.0
        elif -1.0 < value <= -0.35:
            value = -1.0
    return band(value)


def trust_note(state: GameState, content: Content, c: Character, f: Finding, n: int) -> str:
    sigma = reading_sigma(state, content, c, f) / math.sqrt(max(1, n))
    assert content.doubt is not None
    verb = content.doubt.verb(_discipline(state, f)).verb
    if sigma < 0.5:
        return f"you can trust it: to {verb} was within your powers"
    if sigma < 0.9:
        return f"reasonably reliable, as far as one can {verb}"
    return f"trust it little: to {verb} properly was beyond your means"


def complete_replication(state: GameState, content: Content, c: Character, f: Finding) -> None:
    """A finished replication: a private reading, then a choice (player) or a policy (NPC)."""
    r = draw_reading(state, content, c, f)
    d = add_doubt(state, content, c, f, 0.0, "replication")
    d.reading_sum = round(d.reading_sum + r, 4)
    d.reading_n += 1
    mean = d.reading or 0.0
    if mean < 0:
        d.strength = round(max(d.strength, min(1.5, -mean)), 3)  # a reading against is itself a reason to doubt
    d.acted = None  # a replication earns nothing by itself until made public
    if c.id == state.player_character_id:
        _open_reading(state, content, c, f, d)
    else:
        npc_decide(state, content, c, f, d)


# --- the decision (D3.4) -----------------------------------------------------------------------------------------------


def can_attack(content: Content, d: Doubt | None) -> str | None:
    """The gate: no attack without a reason to doubt (a flag at least this strong) and a reading that doesn't support."""
    s = settings(content)
    if d is None or d.strength < s.attack_flag_min:
        return "you have no real reason to doubt it"
    if d.reading is not None and d.reading > 0.35:
        return "your own reading supports it"
    return None


def _ally(state: GameState, content: Content, c: Character, f: Finding) -> Character | None:
    """Someone to hand a result to: one's own doctoral student or Privatdozent first, then a friend in the field."""
    disc = _discipline(state, f)
    pool = [s for s in state.students_index().get(c.id, []) if s.alive and not is_author(f, s)]
    rb = _rb(content)
    pool += [state.characters[o] for o, rel in state.relations_of(c.id)
             if rel.friendship >= rb.friend_threshold and o in state.characters and state.characters[o].alive
             and state.characters[o].discipline_id == disc and state.characters[o].position in WORKING
             and not is_author(f, state.characters[o])]
    if not pool:
        return None
    return max(pool, key=lambda x: (friendship(state, c.id, x.id), x.id))


def _open_reading(state: GameState, content: Content, c: Character, f: Finding, d: Doubt) -> None:
    from .research import _names

    p = state.problems[f.problem_id]
    author = lead_author(state, f)
    mean = d.reading or 0.0
    shown = shown_band(content, c, mean)
    note = trust_note(state, content, c, f, d.reading_n)
    gate = can_attack(content, d)
    ally = _ally(state, content, c, f)
    s = settings(content)
    n_sup = len(f.supporters)
    opts = [
        DecisionOption(id="sit", label="Keep it to yourself",
                       tip="Nothing changes in the world. You learn something (Erudition ↑) and stop trusting it. If "
                           "you sit on a clear failure in important work, that is remembered."),
        DecisionOption(id="support", label="Publish a confirmation",
                       tip=f"Its standing rises; you gain a little prestige{' (it has been confirmed before, so less)' if n_sup else ''}"
                           f", and its authors warm to you. If it falls later, you share the embarrassment."),
        DecisionOption(id="qualified", label="Publish a qualified confirmation",
                       tip="Half the gain, half the embarrassment if it falls."),
        DecisionOption(id="letter", label=f"Write privately to {author.name}", enabled=author.alive,
                       locked_reason=None if author.alive else "the author is dead",
                       tip=f"A letter (a quarter month of correspondence). They may concede, correct it, answer you, "
                           f"or dig in; the friendship follows their answer."),
        DecisionOption(id="hand", label=f"Give it to {ally.name} to publish" if ally else "Give it to someone to publish",
                       enabled=ally is not None and gate is None,
                       locked_reason=gate or (None if ally else "no student or friend in the field to give it to"),
                       tip=f"They make the case and take the credit and the risk; you keep out of it, unless it comes "
                           f"out ({s.hand_exposed:.0%} chance), which costs you standing."),
    ]
    for i in INTENSITIES:
        label = {"query": "Publish a query", "correction": "Publish a correction",
                 "full": "Publish a full refutation"}[i]
        tip = {"query": "A question in print: little to win, little to lose.",
               "correction": "Say plainly where it goes wrong: a real gain if the field agrees, a real loss if not.",
               "full": "Say it is wrong and why: the most to win, and to lose. Persuasion is not truth: the field "
                       "may agree with you and be wrong, or not, and be wrong; the truth comes out later."}[i]
        opts.append(DecisionOption(id=f"attack_{i}", label=label, enabled=gate is None, locked_reason=gate, tip=tip))
    text = (f"Your replication of {_names(state, f)}’s “{p.name}” is done{' again' if d.reading_n > 1 else ''}. "
            f"Your reading {_SENTENCE.get(shown, shown + ' the result')} ({note}).")
    if f.core:
        text += " It is one of the results its program stands on."
    if f.built_on:
        text += f" {f.built_on} later results rest on it."
    open_decision(state, READING, text, opts, character_id=c.id, payload={"finding_id": f.id})


@register_resolver(READING)
def _resolve_reading(state: GameState, content: Content, dec: Decision, option_id: str) -> None:
    f = state.findings.get(dec.payload["finding_id"])
    if f is None:
        return
    act(state, content, state.player, f, option_id)


def act(state: GameState, content: Content, c: Character, f: Finding, option: str) -> None:
    """What one does with a reading: the same for the player and NPCs."""
    d = add_doubt(state, content, c, f, 0.0, "replication")
    if f.refuted:
        d.acted = "sit"
        return
    if option == "sit":
        sit(state, content, c, f, d)
    elif option in ("support", "qualified"):
        support(state, content, c, f, qualified=option == "qualified")
        d.acted = "support"
    elif option == "letter":
        letter(state, content, c, f)
        d.acted = "letter"
    elif option == "hand":
        ally = _ally(state, content, c, f)
        if ally is not None:
            hand(state, content, c, ally, f, d)
        d.acted = "hand"
    elif option.startswith("attack_"):
        if can_attack(content, d) is None:
            attack(state, content, c, f, option.removeprefix("attack_"), strength=abs(d.reading or d.strength))
        d.acted = "attack"


def sit(state: GameState, content: Content, c: Character, f: Finding, d: Doubt) -> None:
    from .events import add_ledger, set_stat

    s = settings(content)
    d.acted = "sit"
    set_stat(state, content, c, "erudition", s.sit_erudition)
    mean = d.reading
    if (c.id == state.player_character_id and mean is not None and mean <= -1.0
            and f.importance_estimate >= s.omission_importance):
        p = state.problems[f.problem_id]
        add_ledger(state, c, "omission",
                   f"Kept silent about a failed replication of “{p.name}”, on which {f.built_on} results rested",
                   [a.character_id for a in f.authors], magnitude=round(f.importance_estimate * (1 + f.built_on / 5), 2),
                   finding_ids=[f.id], source="sat_on_reading")


def support(state: GameState, content: Content, c: Character, f: Finding, qualified: bool = False) -> None:
    from . import testing
    from .research import _names

    s = settings(content)
    rb = _rb(content)
    n = len(f.supporters)
    w = 0.5 if qualified else 1.0
    author = lead_author(state, f)
    rival = friendship(state, c.id, author.id) <= rb.rival_threshold
    weight = w * (s.rival_support_weight if rival else 1.0)
    f.supporters[c.id] = w
    f.replications.append(Replication(character_id=c.id, term=state.date.index, confirmed=True))
    c.prestige += f.importance_estimate * s.support_prestige * w / (1 + n)
    for a in f.authors:
        if a.character_id != c.id:
            change_friendship(state, c.id, a.character_id, s.rival_support_friendship if rival else s.support_friendship * w)
    p = state.problems[f.problem_id]
    state.add_log(f"{c.name} {'cautiously ' if qualified else ''}confirms {_names(state, f)}’s “{p.name}”"
                  f"{', a rival’s result' if rival else ''}.", kind="replication",
                  character_ids=[c.id] + [a.character_id for a in f.authors])
    testing.adjust_confidence(state, content, f, s.support_confidence * weight / (1 + 0.3 * n))
    _tell_player_author(state, f, f"{c.name} has published a {'qualified ' if qualified else ''}confirmation of your "
                                  f"“{p.name}”.")


def _tell_player_author(state: GameState, f: Finding, text: str) -> None:
    from .research import _notice

    if any(a.character_id == state.player_character_id for a in f.authors) and state.player.alive:
        _notice(state, text)


def embarrass_supporters(state: GameState, content: Content, f: Finding) -> None:
    """Called when a finding falls: those who vouched for it share the embarrassment."""
    if content.doubt is None:
        return
    s = settings(content)
    for cid, w in sorted(f.supporters.items()):
        c = state.characters.get(cid)
        if c is not None:
            c.prestige = max(0.0, c.prestige - f.importance_estimate * s.vouch_embarrassment * w)


# --- letters (write privately) -----------------------------------------------------------------------------------------


def letter(state: GameState, content: Content, c: Character, f: Finding) -> None:
    from ..model import MonthDemand

    author = lead_author(state, f)
    if c.id == state.player_character_id:
        state.month_demands.append(MonthDemand(pool="correspond", months=settings(content).letter_months,
                                               until_term=state.date.index + 1, reason=f"a letter to {author.name}"))
    if author.id == state.player_character_id:
        _open_letter(state, content, c, f)
        return
    respond(state, content, author, f, c, _author_choice(state, content, author, f, public=False))


def _author_choice(state: GameState, content: Content, author: Character, f: Finding, public: bool) -> str:
    """An author answering doubts, by temperament and by what they privately know."""
    traits = set(author.traits) | set(author.hidden_traits)
    proud = bool({"vain", "stubborn", "combative"} & traits)
    knows = not f.sound_true and author.stats_true.rigor >= 14  # they half-know it's wrong
    w = {
        "concede": (1.5 if knows else 0.3) * (0.3 if proud else 1.0) * (1 + (author.stats_true.forbearance - 10) / 20),
        "patch": 1.0 if not f.sound_true else 0.4,
        "reply": 1.2,
        "dig_in": 0.6 * (2.5 if proud else 1.0),
    }
    if public:
        w["counter"] = 0.4 * (2.0 if "combative" in traits else 1.0)
        w["ignore"] = 0.6
    ks = sorted(w)
    return state.rng.weighted_choice(ks, [max(0.01, w[k]) for k in ks])


def respond(state: GameState, content: Content, author: Character, f: Finding, writer: Character, choice: str) -> None:
    """The author's answer to a private letter."""
    from . import testing
    from .research import _names, _notice

    p = state.problems[f.problem_id]
    player = writer.id == state.player_character_id
    if choice == "concede":
        change_friendship(state, writer.id, author.id, 10)
        writer.prestige += f.importance_estimate * 0.3
        state.add_log(f"{author.name} withdraws “{p.name}” after a private letter from {writer.name}.", kind="refutation",
                      character_ids=[author.id, writer.id])
        testing.refute(state, content, f, by=None)
        msg = f"{author.name} writes back that you are right, and withdraws “{p.name}”. Word gets around, kindly."
    elif choice == "patch":
        f.patched += 1
        testing.adjust_confidence(state, content, f, -0.3)
        add_anomaly(state, content, f.program_id, 0.5)
        change_friendship(state, writer.id, author.id, 5)
        msg = f"{author.name} thanks you and publishes a correction to “{p.name}” that meets your point, more or less."
    elif choice == "reply":
        msg = f"{author.name} answers your letter at length. You are not persuaded, nor are they."
    else:
        change_friendship(state, writer.id, author.id, -10)
        if not f.sound_true and author.stats_true.rigor >= 14:
            from .events import add_ledger

            add_ledger(state, author, "act", f"Defended “{p.name}” after a private warning, against their own doubts",
                       [writer.id], finding_ids=[f.id], revealed=False, source="dug_in")
        msg = f"{author.name} replies coldly that “{p.name}” stands. You have made no friend."
    if player:
        _notice(state, msg)


def _open_letter(state: GameState, content: Content, writer: Character, f: Finding) -> None:
    p = state.problems[f.problem_id]
    opts = [DecisionOption(id="concede", label="Admit the error and withdraw it",
                           tip="The result is withdrawn; you lose what it earned you, but not as badly as a public "
                               "refutation, and the writer is grateful."),
            DecisionOption(id="patch", label="Publish a correction that meets the point",
                           tip="Cheap, and it absorbs the doubt; too many patches and a program starts to look tired."),
            DecisionOption(id="reply", label="Answer at length", tip="Nothing changes."),
            DecisionOption(id="dig_in", label="Reply that it stands", tip="The writer is put out.")]
    open_decision(state, LETTER, f"{writer.name} writes to you privately: they have tried to reproduce your “{p.name}” "
                                 f"and could not. They have not published anything.", opts,
                  character_id=state.player_character_id, payload={"finding_id": f.id, "writer_id": writer.id})


@register_resolver(LETTER)
def _resolve_letter(state: GameState, content: Content, dec: Decision, option_id: str) -> None:
    f = state.findings.get(dec.payload["finding_id"])
    w = state.characters.get(dec.payload["writer_id"])
    if f is None or w is None or f.refuted:
        return
    if option_id == "concede":
        state.add_log(f"{state.player.name} withdraws “{state.problems[f.problem_id].name}”.", kind="refutation",
                      character_ids=[state.player_character_id, w.id])
        from . import testing

        testing.refute(state, content, f, by=None)
        change_friendship(state, w.id, state.player_character_id, 10)
        for a in f.authors:  # withdrawing is not as bad as being refuted: half back
            c = state.characters[a.character_id]
            c.prestige += f.importance_estimate * a.credit_share * content.balance.prestige.publish_author_multiplier * 0.5
    elif option_id == "patch":
        from . import testing

        f.patched += 1
        testing.adjust_confidence(state, content, f, -0.3)
        add_anomaly(state, content, f.program_id, 0.5)
    elif option_id == "dig_in":
        change_friendship(state, w.id, state.player_character_id, -10)


# --- handing it on ---------------------------------------------------------------------------------------------------


def hand(state: GameState, content: Content, c: Character, ally: Character, f: Finding, d: Doubt) -> None:
    from .research import _notice

    s = settings(content)
    change_friendship(state, c.id, ally.id, 4)
    attack(state, content, ally, f, "correction", strength=abs(d.reading or d.strength), via=c)
    if state.rng.bernoulli(s.hand_exposed):
        author = lead_author(state, f)
        c.prestige = max(0.0, c.prestige - f.importance_estimate * 0.3)
        from .events import set_stat

        set_stat(state, content, c, "respectability", -0.5)
        change_friendship(state, c.id, author.id, -15)
        state.add_log(f"It comes out that {c.name} put {ally.name} up to the attack.", kind="refutation",
                      character_ids=[c.id, ally.id, author.id])
        if c.id == state.player_character_id:
            _notice(state, f"It has come out that you put {ally.name} up to it. People think less of the dodge.")


# --- attacks (D3.5) -----------------------------------------------------------------------------------------------------


def _members(state: GameState, program_id: str) -> int:
    return sum(1 for c in state.living_in(*WORKING)
               if c.current_problem_id and state.problems[c.current_problem_id].program_id == program_id)


def _friends_in_field(state: GameState, content: Content, c: Character, disc: str) -> int:
    rb = _rb(content)
    return sum(1 for o, rel in state.relations_of(c.id)
               if rel.friendship >= rb.friend_threshold and o in state.characters and state.characters[o].alive
               and state.characters[o].discipline_id == disc)


def has_alternative(state: GameState, c: Character, f: Finding) -> bool:
    """A program of one's own: published work in another program of the same field in the last fifteen years."""
    disc = _discipline(state, f)
    since = state.date.index - 45
    return any(g.program_id != f.program_id and g.published and not g.refuted and (g.published_term or 0) >= since
               and state.problems[g.problem_id].discipline_id == disc and is_author(g, c)
               for g in state.findings.values())


def persuasion(state: GameState, content: Content, attacker: Character, f: Finding, intensity: str, strength: float,
               allies: int = 0) -> float:
    """The log-odds that the field is persuaded (not that the attacker is right)."""
    s = settings(content)
    author = lead_author(state, f)
    disc = _discipline(state, f)
    st = attacker.stats_true
    x = s.persuade_base + s.w_reading * min(2.0, strength)
    x += s.w_rigor * (st.rigor - 10) / 10 + s.w_charm * (st.charm - 10) / 10
    x += s.w_standing * math.log((attacker.prestige + 20) / (author.prestige + 20))
    x += s.w_allies * (_friends_in_field(state, content, attacker, disc) + allies
                       - _friends_in_field(state, content, author, disc)) / 5
    x += s.w_reading * 0.3 * sum(1 for r in f.replications if not r.confirmed)
    if f.core:
        x -= s.w_defense * math.log1p(_members(state, f.program_id))
        if has_alternative(state, attacker, f):
            x += s.alternative_bonus
    x -= s.intensity_threshold[intensity]
    return x


def attack(state: GameState, content: Content, attacker: Character, f: Finding, intensity: str, *, strength: float,
           grudge: bool = False, cascade: bool = False, via: Character | None = None) -> Attack:
    from . import knowledge, stress, testing
    from .research import _names, _notice

    s = settings(content)
    rb = _rb(content)
    author = lead_author(state, f)
    p = state.problems[f.problem_id]
    alternative = f.core and has_alternative(state, attacker, f)
    x = persuasion(state, content, attacker, f, intensity, strength)
    persuaded = state.rng.bernoulli(F.sigmoid(x))
    at = Attack(id=state.new_id("a"), attacker_id=attacker.id, finding_id=f.id, intensity=intensity,  # type: ignore[arg-type]
                term=state.date.index, persuaded=persuaded, grudge=grudge, cascade=cascade, strength=round(strength, 3))
    state.attacks.append(at)
    f.replications.append(Replication(character_id=attacker.id, term=state.date.index, confirmed=False))
    add_anomaly(state, content, f.program_id, s.anomaly_attack * (2 if persuaded else 1))
    down = author.prestige < 0.3 * attacker.prestige and f.built_on == 0
    gain_k = (s.punch_down if down else 1.0) * (1.5 if alternative else 1.0)
    noun = {"query": "a query about", "correction": "a correction to", "full": "a refutation of"}[intensity]
    verdict = "and the field is persuaded" if persuaded else "but the field is not persuaded"
    state.add_log(f"{attacker.name} publishes {noun} {_names(state, f)}’s “{p.name}”, {verdict}.",
                  kind="refutation", character_ids=[attacker.id] + [a.character_id for a in f.authors])
    knowledge.public_act(state, attacker, f"attacked {_names(state, f)}’s “{p.name}” in print, {state.date.year}",
                         ["combative"])
    before = attacker.prestige
    if persuaded:
        attacker.prestige += f.importance_estimate * s.attack_prestige[intensity] * (1 + f.built_on / 4) * gain_k
        circle = [o for o, rel in state.relations_of(author.id)
                  if rel.friendship >= rb.friend_threshold and o != attacker.id and o in state.characters]
        circle += [x.id for x in state.students_index().get(author.id, [])]
        for o in sorted(set(circle))[:5]:
            change_friendship(state, o, attacker.id, s.circle_friendship)
        if intensity == "full":
            testing.refute(state, content, f, by=attacker.id)
        else:
            testing.adjust_confidence(state, content, f, -s.intensity_confidence[intensity], by=attacker.id)
        if down:
            for t in author.advisor_ids:
                change_friendship(state, t, attacker.id, -10)
        if f.core and attacker.prestige >= s.defector_prestige and not cascade:
            release(state, content, f.program_id, f"{attacker.name}’s attack on “{p.name}”")
    else:
        attacker.prestige = max(0.0, attacker.prestige - f.importance_estimate * s.fail_prestige[intensity])
        stress.add(state, content, attacker, s.fail_stress, "an attack that fell flat")
        change_friendship(state, attacker.id, author.id, -10)
    at.prestige_delta = round(attacker.prestige - before, 3)
    if attacker.id == state.player_character_id:
        _notice(state, f"Your {noun.split(' ', 1)[1].rsplit(' ', 1)[0]} on “{p.name}” is out, {verdict}."
                       + (" Whether you were right will come out in time." if persuaded or not f.refuted else ""))
    if via is not None and via.id == state.player_character_id:
        _notice(state, f"{attacker.name} has published your doubts about “{p.name}”, {verdict}.")
    if not f.refuted and author.alive and author.id != attacker.id:
        if author.id == state.player_character_id:
            _open_attacked(state, content, at, f, attacker)
        else:
            author_answers(state, content, at, f, attacker, author, _author_choice(state, content, author, f, public=True))
    return at


def _open_attacked(state: GameState, content: Content, at: Attack, f: Finding, attacker: Character) -> None:
    p = state.problems[f.problem_id]
    opts = [
        DecisionOption(id="concede", label="Concede", tip="The result is withdrawn. Painful, but it ends there."),
        DecisionOption(id="reply", label="Reply in print",
                       tip="A Streit: for a few terms friends and students take sides, both of you under strain; "
                           "then the field decides again."),
        DecisionOption(id="patch", label="Patch it",
                       tip="Adjust the result to meet the objection: cheap, but a program that patches too often looks "
                           "tired."),
        DecisionOption(id="counter", label=f"Go through {attacker.name}'s own work",
                       tip="You may find something; you will certainly make an enemy."),
        DecisionOption(id="ignore", label="Ignore it", tip="Silence. Sometimes it works."),
    ]
    noun = {"query": "a query about", "correction": "a correction to", "full": "a refutation of"}[at.intensity]
    open_decision(state, ATTACKED, f"{attacker.name} has published {noun} your “{p.name}”"
                                   f"{', and the field is listening' if at.persuaded else ', though few are persuaded'}.",
                  opts, character_id=state.player_character_id, payload={"attack_id": at.id})


@register_resolver(ATTACKED)
def _resolve_attacked(state: GameState, content: Content, dec: Decision, option_id: str) -> None:
    at = next((a for a in state.attacks if a.id == dec.payload["attack_id"]), None)
    if at is None:
        return
    f = state.findings[at.finding_id]
    if f.refuted:
        return
    author_answers(state, content, at, f, state.characters[at.attacker_id], state.player, option_id)


def author_answers(state: GameState, content: Content, at: Attack, f: Finding, attacker: Character, author: Character,
                   choice: str) -> None:
    from . import testing

    s = settings(content)
    p = state.problems[f.problem_id]
    if choice == "concede":
        state.add_log(f"{author.name} concedes, and withdraws “{p.name}”.", kind="refutation",
                      character_ids=[author.id, attacker.id])
        testing.refute(state, content, f, by=attacker.id)
    elif choice in ("reply", "dig_in") and max(author.prestige, attacker.prestige) < s.streit_prestige:
        state.add_log(f"{author.name} answers {attacker.name}’s criticism of “{p.name}” in a short rejoinder.",
                      kind="refutation", character_ids=[author.id, attacker.id])
    elif choice in ("reply", "dig_in"):
        lo, hi = s.streit_terms
        state.streits.append(Streit(attack_id=at.id, attacker_id=attacker.id, author_id=author.id, finding_id=f.id,
                                    until_term=state.date.index + state.rng.randint(lo, hi)))
        state.add_log(f"{author.name} answers {attacker.name} in print: a Streit over “{p.name}” begins.", kind="streit",
                      character_ids=[author.id, attacker.id])
    elif choice == "patch":
        f.patched += 1
        testing.adjust_confidence(state, content, f, s.patch_confidence if at.persuaded else s.patch_confidence / 2)
        add_anomaly(state, content, f.program_id, 0.5)
    elif choice == "counter":
        mine = [g for g in state.findings.values() if g.published and not g.refuted and is_author(g, attacker)]
        if mine:
            g = max(mine, key=lambda g: (g.importance_estimate, g.id))
            notice(state, content, author, g, "counter", 3.0)
        change_friendship(state, author.id, attacker.id, -15)


def streits_term(state: GameState, content: Content) -> None:
    """Each term of a Streit, friends take sides and both suffer; at its end the field decides again."""
    if not state.streits:
        return
    from . import stress, testing

    s = settings(content)
    rb = _rb(content)
    keep = []
    for st in state.streits:
        a, b = state.characters.get(st.attacker_id), state.characters.get(st.author_id)
        f = state.findings.get(st.finding_id)
        if a is None or b is None or f is None or f.refuted or not a.alive or not b.alive:
            continue
        sides = {}
        for me, other in ((a, b), (b, a)):
            friends = sorted(o for o, rel in state.relations_of(me.id) if rel.friendship >= rb.friend_threshold
                             and o != other.id and o in state.characters and state.characters[o].alive)
            sides[me.id] = friends[:3]
            for o in friends[:3]:
                change_friendship(state, o, other.id, s.streit_side_friendship)
            stress.add(state, content, me, s.streit_stress, "a Streit in print")
        if state.date.index < st.until_term:
            keep.append(st)
            continue
        p = state.problems[f.problem_id]
        x = persuasion(state, content, a, f, "correction", 1.0,
                       allies=len(sides[a.id]) - len(sides[b.id]))
        if state.rng.bernoulli(F.sigmoid(x)):
            state.add_log(f"The Streit over “{p.name}” ends with the field on {a.name}’s side.", kind="streit",
                          character_ids=[a.id, b.id])
            testing.adjust_confidence(state, content, f, -1.0, by=a.id)
            a.prestige += f.importance_estimate * 0.5
        else:
            state.add_log(f"The Streit over “{p.name}” ends with {b.name} holding the field.", kind="streit",
                          character_ids=[a.id, b.id])
            a.prestige = max(0.0, a.prestige - f.importance_estimate * 0.5)
            testing.adjust_confidence(state, content, f, 0.5)
    state.streits = keep


# --- NPC policy (D3.7) ------------------------------------------------------------------------------------------------


def attack_threshold(state: GameState, content: Content, c: Character, f: Finding) -> tuple[float, bool]:
    """The reading against an NPC needs before attacking, and whether it is a grudge that brought it that low."""
    s = settings(content)
    author = lead_author(state, f)
    base = s.npc_attack_base + s.npc_attack_prestige * author.prestige / 100
    base += s.npc_attack_forbearance * (c.stats_true.forbearance - 10) / 10
    thr = base
    hostility = max(0.0, -friendship(state, c.id, author.id)) / 100
    thr -= s.npc_grudge * hostility
    if c.stats_true.rigor < 10:
        thr -= s.npc_low_rigor * (10 - c.stats_true.rigor) / 10
    traits = set(c.traits) | set(c.hidden_traits)
    if "ambitious" in traits and c.stats_true.inspiration >= 14 and author.prestige >= 100:
        thr -= s.npc_ambition
    return thr, thr < base - 0.25 and hostility >= 0.2


def npc_decide(state: GameState, content: Content, c: Character, f: Finding, d: Doubt) -> None:
    s = settings(content)
    rng = state.rng
    mean = d.reading or 0.0
    if mean >= s.npc_support_reading:
        if rng.bernoulli(s.npc_support_chance):
            act(state, content, c, f, "support" if mean >= 1.3 else "qualified")
        else:
            d.acted = "sit"
        return
    thr, grudge = attack_threshold(state, content, c, f)
    if (-mean >= thr and can_attack(content, d) is None
            and (f.importance_estimate >= s.npc_attack_importance or grudge)):
        intensity = "full" if -mean >= thr + 0.6 else "correction"
        attack(state, content, c, f, intensity, strength=-mean, grudge=grudge)
        d.acted = "attack"
        return
    if mean <= -0.35 and lead_author(state, f).alive and rng.bernoulli(s.npc_letter_chance):
        letter(state, content, c, f)
        d.acted = "letter"
        return
    d.acted = "sit"


def npc_replications(state: GameState, content: Content) -> None:
    """NPCs replicate what they have reason to doubt (and, rarely, for no reason)."""
    from . import testing

    s = settings(content)
    rng = state.rng
    by_char: dict[str, list[Doubt]] = {}
    for d in state.doubts.values():
        if d.acted is None and d.reading_n == 0 and d.strength >= s.npc_replicate_flag:
            by_char.setdefault(d.character_id, []).append(d)
    for cid in sorted(by_char):
        c = state.characters.get(cid)
        if (c is None or cid == state.player_character_id or not c.alive or c.replicating_finding_id is not None
                or c.position not in WORKING or not rng.bernoulli(s.npc_replicate_chance)):
            continue
        ds = sorted(by_char[cid], key=lambda d: (-state.findings[d.finding_id].importance_estimate, d.finding_id))
        f = state.findings[ds[0].finding_id]
        if testing.can_replicate(state, c, f) is None:
            testing.start_replication(state, content, c, f)
    if s.npc_routine_replication > 0:
        top: dict[str, list[Finding]] = {}
        for c in state.living_in(*WORKING):
            if c.id == state.player_character_id or c.replicating_finding_id is not None:
                continue
            if not rng.bernoulli(s.npc_routine_replication):
                continue
            pool = top.setdefault(c.discipline_id, _field_findings(state, c))
            pool = [f for f in pool if testing.can_replicate(state, c, f) is None]
            if pool:
                testing.start_replication(state, content, c, rng.weighted_choice(
                    pool, [max(0.01, f.importance_estimate) for f in pool]))


# --- latent doubt and cascades (D3.8) -----------------------------------------------------------------------------------


def release(state: GameState, content: Content, program_id: str, why: str, spare: set[str] | None = None) -> int:
    """A trigger: doubts held back about a program's findings come out in a wave."""
    s = settings(content)
    rng = state.rng
    last = state.program_released.get(program_id)
    if last is not None and state.date.index - last < s.cascade_cooldown_years * 3:
        return 0
    if latent_doubt(state, program_id) < s.cascade_latent:
        return 0
    held = sorted((d for d in state.doubts.values()
                   if d.acted in (None, "sit") and d.strength >= s.cascade_min
                   and d.finding_id in state.findings and state.findings[d.finding_id].program_id == program_id
                   and not state.findings[d.finding_id].refuted and d.character_id != state.player_character_id
                   and d.finding_id not in (spare or ())),
                  key=lambda d: (-d.strength, d.finding_id, d.character_id))
    n = 0
    for d in held:
        if n >= s.cascade_max:
            break
        c = state.characters.get(d.character_id)
        f = state.findings[d.finding_id]
        if c is None or not c.alive or c.position not in WORKING or f.refuted or not rng.bernoulli(s.cascade_chance):
            continue
        if c.id in f.supporters:  # a support turned into a retraction
            f.supporters.pop(c.id)
            from . import testing

            testing.adjust_confidence(state, content, f, -0.3)
        attack(state, content, c, f, "correction", strength=max(d.strength, -(d.reading or 0.0)), cascade=True)
        d.acted = "attack"
        n += 1
    if n:
        state.program_released[program_id] = state.date.index
        name = content.programs[program_id].name if program_id in content.programs else program_id
        state.add_log(f"After {why}, doubts about {name} that many had kept to themselves come out: {n} "
                      f"{'attack' if n == 1 else 'attacks'} in print. Everyone, it seems, had suspected it.",
                      kind="cascade")
    return n


def reinterpret(state: GameState, content: Content, program_ids: list[str], spare: set[str] | None = None) -> None:
    """A paradigm falls: its programs' findings are suddenly suspect to many readers at once, then the wave.

    ``spare``: findings that are not suspect for it (the hinge that brought the new paradigm in sits in an old program).
    """
    s = settings(content)
    rng = state.rng
    spare = spare or set()
    for pid in sorted(program_ids):
        fs = sorted((f for f in state.findings.values() if f.program_id == pid and f.published and not f.refuted
                     and f.id not in spare),
                    key=lambda f: (-f.importance_estimate, f.id))[:10]
        if not fs:
            continue
        disc = _discipline(state, fs[0])
        readers = [c for c in state.living_in(*WORKING) if c.discipline_id == disc]
        for _ in range(min(s.reinterpretation_flags, len(readers))):
            c, f = rng.choice(readers), rng.choice(fs)
            if not is_author(f, c):
                add_doubt(state, content, c, f, rng.uniform(0.5, 1.0) if not f.sound_true else rng.uniform(0.3, 0.6),
                          "reinterpretation")
        release(state, content, pid, "the fall of its paradigm", spare=spare)


def _heads(state: GameState) -> dict[str, str]:
    credit: dict[str, dict[str, float]] = {}
    for f in state.findings.values():
        if not f.published or f.refuted:
            continue
        for a in f.authors:
            credit.setdefault(f.program_id, {})
            credit[f.program_id][a.character_id] = credit[f.program_id].get(a.character_id, 0.0) + f.importance_estimate * a.credit_share
    out = {}
    for pid, by in credit.items():
        living = {k: v for k, v in by.items() if state.characters[k].alive and state.characters[k].position in WORKING}
        if living:
            out[pid] = max(sorted(living), key=lambda k: living[k])
    return out


# --- vindication and the year ------------------------------------------------------------------------------------------


def year_end(state: GameState, content: Content) -> None:
    if content.doubt is None:
        return
    s = settings(content)
    _vindicate(state, content)
    _rehabilitate(state, content)
    for pid in list(state.program_anomalies):
        add_anomaly(state, content, pid, state.program_anomalies[pid] * (s.anomaly_decay - 1.0))
    # a program's head gone: the trigger for its latent doubt
    heads = _heads(state)
    for pid, old in sorted(state.program_heads.items()):
        c = state.characters.get(old)
        if (heads.get(pid) != old and c is not None and (not c.alive or c.position not in WORKING)
                and c.prestige >= s.head_prestige):
            release(state, content, pid, f"the {'death' if not c.alive else 'retirement'} of {c.name}")
    state.program_heads = heads
    _prune(state)


def _vindicate(state: GameState, content: Content) -> None:
    s = settings(content)
    now = state.date.index
    for at in state.attacks:
        if at.settled:
            continue
        f = state.findings.get(at.finding_id)
        c = state.characters.get(at.attacker_id)
        if f is None or c is None:
            at.settled = True
            continue
        if f.refuted and not at.persuaded and f.refuted_term and f.refuted_term > at.term:
            c.prestige += f.importance_estimate * s.priority_credit  # the unheeded were right first
            at.prestige_delta = round(at.prestige_delta + f.importance_estimate * s.priority_credit, 3)
            state.add_log(f"{c.name}, who doubted “{state.problems[f.problem_id].name}” in print when few listened, "
                          f"is remembered as having been right.", kind="refutation", character_ids=[c.id])
            at.settled = True
        elif now - at.term > 90:
            at.settled = True


def _rehabilitate(state: GameState, content: Content) -> None:
    """A sound result wrongly refuted comes back once its question is answered again soundly."""
    from .events import add_ledger

    s = settings(content)
    year = state.date.year
    pb = content.balance.prestige
    tb = content.balance.testing
    for f in state.findings.values():
        if not f.refuted or not f.sound_true or f.rehabilitated or f.refuted_term is None:
            continue
        if (state.date.index - f.refuted_term) < s.rehab_after_years * 3:
            continue
        p = state.problems[f.problem_id]
        g = state.findings.get(p.finding_id or "")
        if g is None or not g.sound_true or not g.published or not state.rng.bernoulli(s.rehab_chance):
            continue
        f.rehabilitated = True
        for a in f.authors:
            c = state.characters[a.character_id]
            c.prestige += f.importance_estimate * a.credit_share * pb.publish_author_multiplier * tb.refuted_author_penalty * 0.5
        state.add_log(f"“{p.name}”, refuted years ago, turns out to have been right after all ({year}).",
                      kind="refutation", character_ids=[a.character_id for a in f.authors])
        for at in state.attacks:
            if at.finding_id == f.id and at.persuaded and not at.settled:
                c = state.characters.get(at.attacker_id)
                at.settled = True
                if c is None:
                    continue
                c.prestige = max(0.0, c.prestige - f.importance_estimate * s.rehab_penalty)
                at.prestige_delta = round(at.prestige_delta - f.importance_estimate * s.rehab_penalty, 3)
                add_ledger(state, c, "act", f"Persuaded the field against “{p.name}”, which was sound",
                           [a.character_id for a in f.authors], magnitude=round(f.importance_true, 2),
                           finding_ids=[f.id], revealed=False, source="wrong_attack")


def _prune(state: GameState) -> None:
    """Doubts about refuted work, and the doubts of the dead (but not the player's), are forgotten."""
    for k in list(state.doubts):
        d = state.doubts[k]
        f = state.findings.get(d.finding_id)
        c = state.characters.get(d.character_id)
        if f is None or f.refuted or c is None or (not c.alive and c.id != state.player_character_id):
            del state.doubts[k]
    if len(state.attacks) > 400:
        state.attacks = [a for a in state.attacks if not a.settled] + [a for a in state.attacks if a.settled][-200:]
