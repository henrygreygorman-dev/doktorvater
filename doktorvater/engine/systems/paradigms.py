"""Paradigm shifts (04 "Paradigm shifts", 08 M7). Not a button.

- **Strain** on a reigning paradigm is hidden: anomalies left open, anomalies solved the
  wrong way, refutations in its programs. The player reads a noisy estimate each year,
  sharper with Insight and Rigor.
- **The new foundation** is a challenger's hinge problem. Published while the strain is
  below the challenger's threshold, its author is taken for a crank. NPCs leave a premature
  hinge alone unless they are Courageous.
- **The adoption campaign:** every year each ordinarius in the field converts, waits or
  resists, from the evidence, the strain, their own stake in the old programs, age,
  their teacher and their feelings about the founder. Converts stay converted.
- **The scramble** once most chairs have converted: the old programs' open problems lose
  importance, apparatus the old paradigm depended on loses levels, unconverted old
  specialists lose Erudition, early converts and the founder are paid.
- **The dynasty on top:** when one of the player's own students takes up the hinge, the
  player backs them or blocks them.
"""

from __future__ import annotations

import math

from ..calendar import TERMS_PER_YEAR
from ..content import Content, ParadigmDef
from ..decisions import open_decision, register_resolver
from ..model import Character, Decision, DecisionOption, Finding, GameState, ParadigmState, Position
from . import collaboration
from .problems import is_open
from .relationships import friendship

STANCE = "paradigm_stance"
HINGE_STUDENT = "hinge_student"
STANCES = ("converts", "waits", "resists")
DECLARING_POSITIONS = (Position.PRIVATDOZENT, Position.EXTRAORDINARIUS, Position.ORDINARIUS)


# --- bookkeeping --------------------------------------------------------------------------


def seed(state: GameState, content: Content) -> None:
    """Give every paradigm a state (also for saves from before M7)."""
    for pid in sorted(content.paradigms):
        if pid not in state.paradigms:
            pd = content.paradigms[pid]
            state.paradigms[pid] = ParadigmState(id=pid, status="dormant" if pd.challenges else "reigning")
    draw_temper(state, content)


def draw_temper(state: GameState, content: Content) -> None:
    """Each run, each challenger's field gets its own temper (hidden): the strain it bears before
    the challenger is taken seriously, how hard its chairs resist, how hard the founding question is."""
    b = content.balance.paradigms
    for pid in sorted(content.paradigms):
        pd, ps = content.paradigms[pid], state.paradigms[pid]
        if pd.challenges is None or ps.threshold_true is not None:
            continue
        rng = state.rng
        ps.threshold_true = round(pd.threshold * rng.lognormal_noise(b.threshold_sd), 4)
        ps.conservatism_true = round(rng.normal(0.0, b.conservatism_sd), 4)
        hinge = state.problems.get(pd.hinge or "")
        if hinge is not None and not hinge.closed:
            hinge.difficulty = round(hinge.difficulty * rng.lognormal_noise(b.hinge_difficulty_sd), 4)


def threshold(state: GameState, pd: ParadigmDef) -> float:
    """The strain this run's field bears before a challenger is taken seriously (hidden)."""
    ps = state.paradigms.get(pd.id)
    return ps.threshold_true if ps is not None and ps.threshold_true is not None else pd.threshold


def status(state: GameState, paradigm_id: str) -> str:
    ps = state.paradigms.get(paradigm_id)
    return ps.status if ps is not None else "reigning"


def program_active(state: GameState, content: Content, program_id: str) -> bool:
    """Programs generate new minor work only while their paradigm is alive and founded."""
    prog = content.programs[program_id]
    return status(state, prog.paradigm_id) in ("reigning", "challenging", "adopted")


def programs_of(content: Content, paradigm_id: str) -> list[str]:
    return sorted(k for k, p in content.programs.items() if p.paradigm_id == paradigm_id)


def challenger_of(content: Content, paradigm_id: str) -> ParadigmDef | None:
    return next((p for p in content.paradigms.values() if p.challenges == paradigm_id), None)


# --- strain ----------------------------------------------------------------------------------


def compute_strain(state: GameState, content: Content, pd: ParadigmDef) -> float:
    b = content.balance.paradigms
    year = state.date.year
    s = 0.0
    for aid, kind in sorted(pd.anomalies.items()):
        p = state.problems.get(aid)
        if p is None:
            continue
        if p.closed:
            if kind == "deepens":
                s += b.anomaly_deepened
        elif is_open(state, p):
            opened = p.opened_year if p.opened_year is not None else year
            s += min(b.anomaly_open_cap, b.anomaly_open + b.anomaly_per_year * (year - opened))
    progs = set(programs_of(content, pd.id))
    since = state.date.index - b.refutation_window_years * TERMS_PER_YEAR
    refuted = sum(
        1 for f in state.findings.values()
        if f.refuted and f.program_id in progs and (f.refuted_term or 0) >= since
    )
    s += min(b.refutation_cap, b.refutation_weight * refuted)
    from .doubt import anomaly_strain

    s += anomaly_strain(state, content, progs)  # D3.8: doubts, failed builds and attacks on its programs
    return round(s, 4)


def reading_sd(content: Content, c: Character) -> float:
    b = content.balance.paradigms
    return b.estimate_noise * max(0.15, 1.0 - (c.stats_true.insight + c.stats_true.rigor) / 30.0)


def strain_label(estimate: float | None, threshold: float) -> str:
    if estimate is None:
        return "—"
    r = estimate / threshold
    if r < 0.25:
        return "quiet"
    if r < 0.6:
        return "murmurs"
    if r < 1.0:
        return "strained"
    return "in crisis"


def premature(state: GameState, content: Content, problem_id: str) -> bool:
    """A hinge whose old paradigm isn't strained enough yet (hidden truth: engine use only)."""
    pd = content.challenger_by_hinge().get(problem_id)
    if pd is None or status(state, pd.id) != "dormant":
        return False
    old = state.paradigms.get(pd.challenges or "")
    return old is None or old.strain_true < threshold(state, pd)


def update_strain(state: GameState, content: Content) -> None:
    year = state.date.year
    for pd in content.paradigms.values():
        for aid in pd.anomalies:
            p = state.problems.get(aid)
            if p is not None and p.opened_year is None and not p.closed and is_open(state, p):
                p.opened_year = year
    pl = state.player
    for pid in sorted(content.paradigms):
        pd, ps = content.paradigms[pid], state.paradigms[pid]
        ps.strain_true = compute_strain(state, content, pd)
        if ps.status in ("reigning", "adopted") and challenger_of(content, pid) is not None and pl.alive:
            ps.strain_estimate = round(max(0.0, ps.strain_true + state.rng.normal(0.0, reading_sd(content, pl))), 3)


# --- the new foundation --------------------------------------------------------------------


def _notify(state: GameState, text: str) -> None:
    if state.player.alive:
        open_decision(state, "notice", text, [DecisionOption(id="ok", label="Noted")],
                      character_id=state.player_character_id)


def can_declare(state: GameState, content: Content, pd: ParadigmDef) -> bool:
    pl = state.player
    return (pl.alive and pl.position in DECLARING_POSITIONS and pl.discipline_id in pd.disciplines
            and status(state, pd.id) == "challenging")


def on_publish(state: GameState, content: Content, f: Finding) -> None:
    """A hinge published: a challenge opens (with a crank's welcome if too early)."""
    pd = content.challenger_by_hinge().get(f.problem_id)
    if pd is None or status(state, pd.id) != "dormant":
        return
    b = content.balance.paradigms
    ps = state.paradigms[pd.id]
    lead = state.characters[f.authors[0].character_id]
    ps.status = "challenging"
    ps.hinge_finding_id = f.id
    ps.founder_id = lead.id
    ps.founded_term = state.date.index
    ps.crank = _old_strain(state, pd) < threshold(state, pd)
    ps.stances = {}
    ps.converted_at = {}
    old_name = content.paradigms[pd.challenges].name  # type: ignore[index]
    if ps.crank:
        f.confidence_logodds = round(f.confidence_logodds + b.crank_confidence, 4)
        for a in f.authors:
            c = state.characters[a.character_id]
            c.stats_true.set("respectability", c.stats_true.respectability - b.crank_respectability)
        state.add_log(f"{lead.name} proposes {pd.name} against {old_name}. Most of the field takes it for a crank's "
                      "speculation.", kind="paradigm", character_ids=[a.character_id for a in f.authors])
    else:
        state.add_log(f"{lead.name} proposes {pd.name}: a challenge to {old_name}.", kind="paradigm",
                      character_ids=[a.character_id for a in f.authors])
    if lead.position == Position.ORDINARIUS or lead.id == state.player_character_id:
        _convert(state, content, pd, ps, lead.id)
    if can_declare(state, content, pd) and lead.id != state.player_character_id:
        crank = " Most take it for a crank's speculation." if ps.crank else ""
        open_decision(
            state, STANCE,
            f"{lead.name} has proposed {pd.name}, against {old_name}.{crank} Every chair in the field will have to "
            "take a side. Where do you stand? (You can change this later from the Programs tab.)",
            [DecisionOption(id="converts", label=f"Convert to {pd.name}"),
             DecisionOption(id="waits", label="Wait and see"),
             DecisionOption(id="resists", label=f"Defend {old_name}")],
            character_id=state.player_character_id, payload={"paradigm_id": pd.id},
        )
    elif lead.id == state.player_character_id:
        crank = (" It is early: most of the field takes it for a crank's speculation, and your respectability "
                 "suffers. Time, and the anomalies, may change their minds.") if ps.crank else ""
        _notify(state, f"Your result founds {pd.name}, a challenge to {old_name}.{crank} Each chair in the field "
                       "will now convert, wait or resist; your students in chairs will lean your way.")


def _old_strain(state: GameState, pd: ParadigmDef) -> float:
    old = state.paradigms.get(pd.challenges or "")
    return old.strain_true if old is not None else 0.0


def on_refuted(state: GameState, content: Content, f: Finding) -> None:
    """The founding result refuted before adoption: the challenge collapses."""
    for pid in sorted(state.paradigms):
        ps = state.paradigms[pid]
        if ps.hinge_finding_id == f.id and ps.status == "challenging":
            ps.status = "dormant"
            ps.hinge_finding_id = ps.founder_id = ps.founded_term = None
            ps.crank = False
            ps.stances = {}
            ps.converted_at = {}
            state.add_log(f"With its founding result refuted, {content.paradigms[pid].name} collapses.",
                          kind="paradigm", epigraph="paradigm_falls")


# --- the adoption campaign --------------------------------------------------------------------


def electorate(state: GameState, pd: ParadigmDef) -> list[Character]:
    return [c for c in state.living_characters()
            if c.position == Position.ORDINARIUS and c.discipline_id in pd.disciplines]


def converted_share(state: GameState, pd: ParadigmDef, ps: ParadigmState) -> tuple[float, int, int]:
    chairs = electorate(state, pd)
    n = sum(1 for c in chairs if ps.stances.get(c.id) == "converts")
    return (n / len(chairs) if chairs else 0.0), n, len(chairs)


def _credit_by_author(state: GameState, programs: set[str]) -> dict[str, float]:
    out: dict[str, float] = {}
    for f in state.findings.values():
        if f.published and not f.refuted and f.program_id in programs:
            for a in f.authors:
                out[a.character_id] = out.get(a.character_id, 0.0) + a.credit_share
    return out


def stance_score(state: GameState, content: Content, pd: ParadigmDef, ps: ParadigmState, c: Character,
                 evidence: float, old_credit: dict[str, float], new_credit: dict[str, float]) -> float:
    """How far a chair leans toward the new paradigm (before noise)."""
    b = content.balance.paradigms
    strain = _old_strain(state, pd)
    s = b.stance_base + b.evidence_weight * math.log1p(evidence) + b.strain_weight * strain
    s -= ps.conservatism_true  # this run's temper of the field (hidden)
    if ps.crank:
        s -= b.crank_stigma * max(0.0, 1.0 - strain / threshold(state, pd))
    s -= b.stake_weight * min(b.stake_cap, old_credit.get(c.id, 0.0))
    s += b.own_new_weight * new_credit.get(c.id, 0.0)
    s -= b.age_weight * max(0, c.age(state.date.year) - 40)
    for aid in c.advisor_ids:
        if aid == ps.founder_id or ps.stances.get(aid) == "converts":
            s += b.teacher_pull
        elif ps.stances.get(aid) == "resists":
            s -= b.teacher_pull
        elif aid not in ps.stances:  # the teacher's own work speaks for them
            if new_credit.get(aid, 0.0) > 0:
                s += b.teacher_pull / 2
            elif old_credit.get(aid, 0.0) > 0:
                s -= b.teacher_pull / 2
    if ps.founder_id and ps.founder_id != c.id:
        s += b.friend_pull * friendship(state, c.id, ps.founder_id) / 100.0
    if "courageous" in c.traits:
        s += b.trait_pull
    if "cautious" in c.traits:
        s -= b.trait_pull
    return s


def _convert(state: GameState, content: Content, pd: ParadigmDef, ps: ParadigmState, cid: str) -> None:
    if ps.stances.get(cid) != "converts":
        ps.converted_at[cid] = round(converted_share(state, pd, ps)[0], 3)
    ps.stances[cid] = "converts"


def campaign(state: GameState, content: Content, pd: ParadigmDef) -> None:
    b = content.balance.paradigms
    ps = state.paradigms[pd.id]
    old_progs = set(programs_of(content, pd.challenges or ""))
    new_progs = set(programs_of(content, pd.id))
    old_credit = _credit_by_author(state, old_progs)
    new_credit = _credit_by_author(state, new_progs)
    from .offices import evidence_weight

    # What reputable journals print counts for more (03 "Steering a paradigm").
    evidence = sum(evidence_weight(content, f) for f in state.findings.values()
                   if f.published and not f.refuted and f.program_id in new_progs)
    alive = {c.id for c in state.living_characters()}
    ps.stances = {k: v for k, v in ps.stances.items() if k in alive}
    pid = state.player_character_id
    for c in sorted(electorate(state, pd), key=lambda x: x.id):
        if c.id == pid or ps.stances.get(c.id) == "converts":
            continue
        if c.id == ps.founder_id:  # a founder who reaches a chair stands by their own work
            _convert(state, content, pd, ps, c.id)
            continue
        s = stance_score(state, content, pd, ps, c, evidence, old_credit, new_credit) + state.rng.normal(0.0, b.stance_noise)
        if s >= b.convert_threshold:
            _convert(state, content, pd, ps, c.id)
            if c.id in _lineage(state):
                state.add_log(f"{c.name} converts to {pd.name}.", kind="paradigm", character_ids=[c.id])
        else:
            ps.stances[c.id] = "resists" if s <= b.resist_threshold else "waits"
    if pid in ps.stances and not can_declare(state, content, pd):
        del ps.stances[pid]  # the player has left the field (or the chair)
    share, _, chairs = converted_share(state, pd, ps)
    if chairs and share >= b.adoption_share:
        adopt(state, content, pd)


def _lineage(state: GameState) -> set[str]:
    from .lineage import descendants

    return {e.character_id for e in descendants(state, state.lineage_root_id)}


def declare(state: GameState, content: Content, paradigm_id: str, stance: str) -> None:
    pd = content.paradigms.get(paradigm_id)
    if pd is None or stance not in STANCES:
        raise ValueError("no such paradigm or stance")
    if not can_declare(state, content, pd):
        raise ValueError(f"you have no say on {pd.name} now")
    ps = state.paradigms[pd.id]
    pid = state.player_character_id
    if pid == ps.founder_id and stance != "converts":
        raise ValueError("you founded it")
    if stance == "converts":
        _convert(state, content, pd, ps, pid)
    else:
        ps.stances[pid] = stance  # type: ignore[assignment]
        ps.converted_at.pop(pid, None)
    words = {"converts": f"declares for {pd.name}", "waits": f"keeps an open mind on {pd.name}",
             "resists": f"defends {content.paradigms[pd.challenges].name}"}  # type: ignore[index]
    state.add_log(f"{state.player.name} {words[stance]}.", kind="paradigm", character_ids=[pid])
    share, _, chairs = converted_share(state, pd, ps)
    if chairs and share >= content.balance.paradigms.adoption_share:
        adopt(state, content, pd)


@register_resolver(STANCE)
def _resolve_stance(state: GameState, content: Content, d: Decision, option_id: str) -> None:
    pd = content.paradigms[d.payload["paradigm_id"]]
    if can_declare(state, content, pd):
        declare(state, content, pd.id, option_id)


# --- the scramble ---------------------------------------------------------------------------


def adopt(state: GameState, content: Content, pd: ParadigmDef) -> None:
    b = content.balance.paradigms
    ps = state.paradigms[pd.id]
    old_pd = content.paradigms[pd.challenges]  # type: ignore[index]
    old = state.paradigms[old_pd.id]
    ps.status = "adopted"
    ps.adopted_term = state.date.index
    old.status = "superseded"
    year = state.date.year

    # Old programs degenerate: their open questions matter less.
    old_progs = set(programs_of(content, old_pd.id))
    if content.doubt is not None:  # D3.8: the old findings are suddenly suspect, and the doubts come out
        from .doubt import reinterpret

        reinterpret(state, content, sorted(old_progs), spare={ps.hinge_finding_id} if ps.hinge_finding_id else None)
    from .schools import paradigm_split

    paradigm_split(state, content, pd.id)  # D4.2: schools divide by who converted
    for p in state.problems.values():
        if p.program_id in old_progs and not p.closed:
            p.importance_true = round(p.importance_true * b.importance_fall, 4)
            p.importance_estimate = round(p.importance_estimate * b.importance_fall, 4)
    # Apparatus the old paradigm depended on loses its place.
    for kind, levels in sorted(pd.devalues.items()):
        for uni in state.universities.values():
            if uni.equipment.get(kind, 0) > 0:
                uni.equipment[kind] = max(0, uni.equipment[kind] - levels)
    # Old-school specialists: their learning is in the wrong things now.
    for c in state.living_characters():
        if (c.discipline_id in pd.disciplines and c.age(year) > b.erudition_age
                and ps.stances.get(c.id) != "converts" and c.id != ps.founder_id
                and c.position != Position.NONE):
            c.stats_true.set("erudition", c.stats_true.erudition * (1.0 - b.erudition_discount))
    # Payoffs: originating pays enormously, supporting early pays well, holding out costs.
    f = state.findings.get(ps.hinge_finding_id or "")
    if f is not None:
        f.importance_true = round(f.importance_true * b.hinge_importance_bonus, 4)
        f.importance_estimate = round(f.importance_estimate * b.hinge_importance_bonus, 4)
    founder = state.characters.get(ps.founder_id or "")
    if founder is not None:
        founder.prestige += b.founder_prestige
        if ps.crank:
            founder.stats_true.set("respectability", founder.stats_true.respectability + b.crank_respectability)
    for cid, at in sorted(ps.converted_at.items()):
        c = state.characters.get(cid)
        if c is not None and c.alive and cid != ps.founder_id:
            c.prestige += b.convert_prestige * (1.0 - at)
    for cid, st in sorted(ps.stances.items()):
        c = state.characters.get(cid)
        if st == "resists" and c is not None and c.alive:
            c.prestige = max(0.0, c.prestige - b.resist_prestige)

    who = f", founded by {founder.name}," if founder is not None else ""
    state.add_log(f"{pd.name}{who} is now the view of most chairs: {old_pd.name} is superseded.",
                  kind="paradigm", character_ids=[founder.id] if founder else [], epigraph="paradigm_falls")
    pid = state.player_character_id
    mine = ps.stances.get(pid)
    if pid == ps.founder_id:
        tail = "You founded it: the field is yours."
    elif mine == "converts":
        tail = f"You converted when {ps.converted_at.get(pid, 0):.0%} of the chairs had: early support pays."
    elif mine == "resists":
        tail = "You held out to the end, and it costs you standing."
    else:
        tail = ""
    lost = ", ".join(f"{content.equipment[k].name} (−{v})" for k, v in sorted(pd.devalues.items()))
    lost = f" Apparatus loses its place: {lost}." if lost else ""
    if state.player.alive and (state.player.discipline_id in pd.disciplines or mine is not None):
        _notify(state, f"{pd.name} has won the chairs; {old_pd.name} is superseded. Its open questions now matter "
                       f"less, and older specialists who did not convert find their learning discounted.{lost} {tail}")


# --- the dynasty on top --------------------------------------------------------------------


def blocked_flag(cid: str, problem_id: str) -> str:
    """A student turned away from a hinge stays away while the player lives."""
    return f"hinge_blocked:{cid}:{problem_id}"


def _hinge_student_flag(player_id: str, problem_id: str) -> str:
    """Asked once per player character and hinge: later students on it follow the same course."""
    return f"hinge_student:{player_id}:{problem_id}"


def check_students_on_hinges(state: GameState, content: Content) -> None:
    pl = state.player
    if not pl.alive:
        return
    hinges = content.challenger_by_hinge()
    for c in sorted(state.living_characters(), key=lambda x: x.id):
        if pl.id not in c.advisor_ids or c.position == Position.NONE:
            continue
        pid = c.current_problem_id
        if pid not in hinges or status(state, hinges[pid].id) != "dormant":
            continue
        flag = _hinge_student_flag(pl.id, pid)  # type: ignore[arg-type]
        if state.has_flag(flag) or any(d.kind == HINGE_STUDENT for d in state.pending_decisions):
            continue
        state.add_flag(flag)
        pd = hinges[pid]
        old_pd = content.paradigms[pd.challenges]  # type: ignore[index]
        p = state.problems[pid]  # type: ignore[index]
        old_progs = set(programs_of(content, old_pd.id))
        mine = sum(a.credit_share for f in state.findings.values() if f.published and f.program_id in old_progs
                   for a in f.authors if a.character_id == pl.id)
        stake = (f" Your own work in {old_pd.name} ({mine:.1f} findings' credit) would become a special case, or "
                 "worse.") if mine > 0 else ""
        open_decision(
            state, HINGE_STUDENT,
            f"{c.name}, your student, has taken up “{p.name}”: the question that could found {pd.name} and "
            f"overturn {old_pd.name}.{stake} Back them, and share whatever comes of it; or use your standing to "
            "turn them to something safer.",
            [DecisionOption(id="back", label=f"Back {c.name}"),
             DecisionOption(id="block", label=f"Turn {c.name} to something safer")],
            character_id=pl.id, payload={"student_id": c.id, "problem_id": pid},
        )
        return


@register_resolver(HINGE_STUDENT)
def _resolve_hinge_student(state: GameState, content: Content, d: Decision, option_id: str) -> None:
    from .events import add_ledger

    b = content.balance.paradigms
    pl = state.player
    c = state.characters.get(d.payload["student_id"])
    p = state.problems.get(d.payload["problem_id"])
    if c is None or p is None or not c.alive or c.current_problem_id != p.id or p.closed:
        return
    rel = state.relationship(pl.id, c.id)
    if option_id == "back":
        rel.friendship = min(100.0, rel.friendship + b.back_friendship)
        lead = state.characters.get(c.joined_id or "") or c
        p.progress_true[lead.id] = p.progress_true.get(lead.id, 0.0) + b.back_progress * p.difficulty
        state.add_log(f"{pl.name} backs {c.name}'s work on “{p.name}”.", kind="paradigm", character_ids=[pl.id, c.id])
        return
    rel.friendship = max(-100.0, rel.friendship + b.block_friendship)
    add_ledger(state, pl, "act", f"Turned {c.name} away from “{p.name}”.", [c.id], source="hinge_student")
    defy = b.block_defy_chance * (2.0 if "courageous" in c.traits else 1.0)
    if state.rng.bernoulli(min(1.0, defy)):
        rel.friendship = max(-100.0, rel.friendship + b.block_friendship)
        state.add_log(f"{c.name} goes on with “{p.name}” without {pl.name}'s blessing.", kind="paradigm",
                      character_ids=[pl.id, c.id])
        _notify(state, f"{c.name} will not be turned: they go on with “{p.name}” without your blessing.")
        return
    collaboration.leave(state, c)
    collaboration.disband(state, c)
    c.current_problem_id = None
    state.add_flag(blocked_flag(c.id, p.id))
    state.add_log(f"{c.name} sets “{p.name}” aside at {pl.name}'s urging.", kind="paradigm",
                  character_ids=[pl.id, c.id])


# --- yearly ------------------------------------------------------------------------------------


def year_end(state: GameState, content: Content) -> None:
    seed(state, content)
    update_strain(state, content)
    for pid in sorted(content.paradigms):
        pd = content.paradigms[pid]
        if pd.challenges and state.paradigms[pid].status == "challenging":
            campaign(state, content, pd)
    check_students_on_hinges(state, content)
