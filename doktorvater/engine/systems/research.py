"""Research: progress on shared problems, findings, publishing, holding and scooping.

Everyone (player lineage and NPCs) races on the same problems. Whoever
reaches a problem's difficulty and *publishes* first takes priority. Within
one term, the first character (in a shuffled order) to complete a problem
gets it for that term; others' progress is capped just below completion, so
the player can always decide publish-or-hold before anyone else can act.
"""

from __future__ import annotations

from .. import formulas as F
from ..content import Content
from ..decisions import open_decision, register_resolver
from ..model import Authorship, Character, Decision, DecisionOption, EventHook, Finding, GameState, Position, Problem
from . import awareness, collaboration, equipment, fieldwork, paradigms, stress
from .careers import research_factor
from .problems import attemptable_by, is_open

NOTICE = "notice"
CHOOSE_PROBLEM = "choose_problem"
PUBLISH_OR_HOLD = "publish_or_hold"
FOUND_ERROR = "found_error"  # D3.10: the player finds an error in the work before it counts as done
REWORK_KEEPS = 0.67  # of the progress, going back to work on it
READ_OPTION = "__read__"


# --- skill and progress --------------------------------------------------------


def advisor_inspiration(state: GameState, c: Character) -> float | None:
    for aid in c.advisor_ids:
        adv = state.characters.get(aid)
        if adv and adv.alive and adv.university_id == c.university_id:
            return adv.stats_true.inspiration
    return None


def expected_progress_per_month(state: GameState, content: Content, c: Character, p: Problem,
                                planning: bool = False) -> float:
    """Progress per research month without noise (also used for NPC planning: ``planning`` counts a problem
    that needs fieldwork as if they were in the field)."""
    if p.fieldwork is not None and not planning and fieldwork.blocks(state, c, p):
        return 0.0  # only in the field (10, M11.3)
    disc = content.disciplines[p.discipline_id]
    s = c.stats_true
    insight, in_field = collaboration.team_insight_and_field(state, c, p)  # a team works with its best Insight
    skill = F.effective_skill(
        insight, s.erudition, s.rigor, disc.stat_weights,
        off_discipline=not in_field, breadth=s.breadth, balance=content.balance,
    )
    if equipment.lacking(state, c, p):
        return 0.0  # moved away from the apparatus, or it fell into disrepair
    return (
        skill
        * equipment.multiplier(state, content, c.university_id, p.program_id)
        * F.inspiration_multiplier(advisor_inspiration(state, c), content.balance)
        * research_factor(content, c, p.discipline_id)  # a career outside the chair, or a firm's share (10, M10.4)
    )


# --- findings ------------------------------------------------------------------


def create_finding(
    state: GameState, content: Content, c: Character, p: Problem, *, rigor_penalty: float = 0.0, rushed: bool = False,
    finish: bool = True,
) -> Finding:
    """``finish`` False: the work isn't over yet (the player has found an error in it); see ``finish_work``."""
    rng = state.rng
    r = content.balance.research
    s = c.stats_true
    shares = collaboration.work_shares(p, c.id)  # joint work: who did how much
    team = [c, *(state.characters[x] for x in shares if x != c.id)]
    rigor = collaboration.blended_rigor(team) if len(team) > 1 else s.rigor
    insight = max(x.stats_true.insight for x in team)
    # Romantics make bigger leaps and more errors; Rationalists are slower and sturdier (02 "Cultural axis").
    ib = content.balance.ideology
    sound = rng.bernoulli(F.soundness_probability(rigor - rigor_penalty - ib.romantic_rigor * c.romantic_axis, content.balance))
    importance = p.importance_true * (r.importance_insight_base + insight / r.importance_insight_divisor)
    importance *= 1.0 + ib.romantic_importance * c.romantic_axis
    importance *= rng.lognormal_noise(r.importance_noise_sd)
    apparent_rigor = c.stats_estimate["rigor"].mean if "rigor" in c.stats_estimate else s.rigor
    f = Finding(
        id=state.new_id("f"),
        problem_id=p.id,
        program_id=p.program_id,
        type=p.type,
        authors=[
            Authorship(character_id=x.id, credit_share=round(shares[x.id], 4),
                       work_share=round(shares[x.id], 4) if len(team) > 1 else None)
            for x in team
        ],
        completed_term=state.date.index,
        held=True,
        rushed=rushed,
        sound_true=sound,
        importance_true=round(importance, 4),
        confidence_logodds=round(F.initial_confidence_logodds(apparent_rigor - rigor_penalty, c.prestige, content.balance), 4),
        importance_estimate=round(importance * rng.lognormal_noise(r.importance_estimate_noise_sd), 4),
        depends_on=[state.problems[req].finding_id for req in p.requires if state.problems[req].finding_id],
    )
    state.findings[f.id] = f
    from . import doubt

    doubt.tag_finding(state, content, f)  # D3: hidden flaw type, core or periphery
    if finish:
        finish_work(state, c, p)
    return f


def finish_work(state: GameState, c: Character, p: Problem) -> None:
    """The lead and their team are done with the problem."""
    p.progress_true.pop(c.id, None)
    p.progress_rumor.pop(c.id, None)
    if c.current_problem_id == p.id:
        c.current_problem_id = None
    collaboration.after_finding(state, c, p)


def _authors(state: GameState, f: Finding) -> list[Character]:
    return [state.characters[a.character_id] for a in f.authors]


def _names(state: GameState, f: Finding) -> str:
    return " and ".join(c.name for c in _authors(state, f))


def _credit_teachers(state: GameState, content: Content, author: Character, prestige: float) -> None:
    """A student's work reflects on the teacher, and (less) on the teacher's teachers.

    Current students pass on a larger share than former students. Each
    generation further up gets ``teacher_share_decay`` of the one below.
    """
    pb = content.balance.prestige
    share = pb.teacher_share_student if author.position == Position.STUDENT else pb.teacher_share_alumnus
    level, seen = [author], {author.id}
    for _ in range(pb.teacher_share_depth):
        nxt = []
        for c in level:
            for aid in sorted(c.advisor_ids):
                if aid in seen or aid not in state.characters:
                    continue
                seen.add(aid)
                teacher = state.characters[aid]
                if teacher.alive:
                    teacher.prestige += prestige * share
                nxt.append(teacher)
        level, share = nxt, share * pb.teacher_share_decay
        if not level:
            break


def publish(state: GameState, content: Content, f: Finding) -> None:
    """Send a finished finding out (08 M8): a journal prints it now, or it waits in press or on an editor's desk."""
    from . import offices

    p = state.problems[f.problem_id]
    if p.closed or f.scooped or f.in_press:
        raise ValueError(f"finding {f.id} can no longer be published")
    collaboration.settle_pending_split(state, content, f)
    if offices.submit(state, content, f):
        lead = state.characters[f.authors[0].character_id]
        k = content.careers.contracts
        if lead.contract_until is not None and p.discipline_id in k.get("disciplines", []):
            # The firm's secrecy: what was found under contract appears later (10, M10.4).
            from ..model import Submission

            f.in_press = True
            state.submissions.append(Submission(finding_id=f.id, journal_id=f.venue_id or "",
                                                until_term=state.until(int(k.get("delay_terms", 2)))))
            return
        print_finding(state, content, f)


def print_finding(state: GameState, content: Content, f: Finding) -> None:
    """The finding appears: priority, prestige (marked by the venue), and closing the problem."""
    from . import offices

    p = state.problems[f.problem_id]
    if p.closed or f.scooped:
        raise ValueError(f"finding {f.id} can no longer be printed")
    pb = content.balance.prestige
    venue = offices.venue_effects(state, content, f)
    f.held = False
    f.hold_until_term = None
    f.published_term = state.date.index
    p.closed = True
    p.finding_id = f.id
    state.discipline_reputation[p.discipline_id] = (
        state.discipline_reputation.get(p.discipline_id, 0.0) + f.importance_estimate
    )

    from . import careers, currents

    weather = currents.importance_factor(state, content, p.program_id)  # D1.3: a debate running hot or cold
    for a in f.authors:
        author = state.characters[a.character_id]
        author.prestige += (f.importance_estimate * a.credit_share * pb.publish_author_multiplier * venue
                            * careers.prestige_factor(content, author, state.date.year) * weather)
        if weather != 1.0:
            currents.on_publication(state, content, author, p.program_id, f.importance_estimate, a.credit_share)
        if content.figures:
            from . import culture

            culture.on_publication(state, content, author, p.program_id)
        careers.on_publish(state, content, author, p.discipline_id)
        if author.university_id is not None:
            uni = state.universities[author.university_id]
            uni.prestige_by_discipline[p.discipline_id] = (
                uni.prestige_by_discipline.get(p.discipline_id, 0.0)
                + f.importance_estimate * a.credit_share * pb.publish_university_multiplier
            )
        _credit_teachers(state, content, author, f.importance_estimate * a.credit_share * pb.publish_author_multiplier * venue)
    author_ids = [a.character_id for a in f.authors]
    where = (f" in the {content.journals[f.venue_id].name}" if f.venue_kind == "journal" and f.venue_id in content.journals
             else " privately, turned down everywhere" if f.venue_kind == "private" else "")
    state.add_log(
        f"{_names(state, f)} published “{p.name}”{where}.",
        kind="publication",
        character_ids=author_ids,
    )

    _resolve_race(state, content, f, p, author_ids)
    _check_milestones(state, content, p.program_id)
    awareness.on_publish(state, content, p.id, author_ids)
    paradigms.on_publish(state, content, f)
    offices.on_print(state, content, f)


def _resolve_race(state: GameState, content: Content, f: Finding, p: Problem, winners: list[str]) -> None:
    """Everyone else on this problem loses: held findings are scooped, progress is lost."""
    near_tie = content.balance.research.near_tie_threshold * p.difficulty
    player_id = state.player_character_id

    from . import offices

    for other in sorted(state.findings.values(), key=lambda x: x.id):
        if other.problem_id != p.id or not (other.held or other.in_press) or other.id == f.id:
            continue
        other.held = False
        other.scooped = True
        if other.in_press:
            offices.on_scooped(state, other)
        losers = [a.character_id for a in other.authors]
        for lid in losers:
            for wid in winners:
                if lid != wid:
                    rel = state.relationship(lid, wid)
                    rel.friendship = max(-100.0, rel.friendship - 20.0)
                    rel.history.append(f"scooped on {p.name} ({state.date.year})")
        state.add_log(
            f"{_names(state, other)} had a result on “{p.name}” in hand (or in press) and lost priority.",
            kind="scooped",
            character_ids=losers,
        )
        from . import stress

        for lid in losers:
            stress.circumstance(state, content, state.characters[lid], "scooped", "scooped")
            if player_id in winners and lid != player_id:
                state.add_flag(f"beaten:{lid}")  # a gracious letter may answer it (10, M9.2)
        if player_id in losers:
            if error_pending(state, other.id):  # it is scooped, not a near-tie as well
                state.pending_decisions = [d for d in state.pending_decisions if d.kind != FOUND_ERROR]
                p.progress_true.pop(player_id, None)
            _notice(state, f"You have been scooped. {_names(state, f)} published “{p.name}” first; "
                           "the result you were holding has lost its priority.")

    behind = sorted((cid for cid in p.progress_true if cid not in winners), key=lambda cid: (-p.progress_true[cid], cid))
    # Only the closest to finishing dispute it; anyone further back just loses the work.
    disputing = {cid for cid in behind[:content.balance.research.near_tie_max] if p.progress_true[cid] >= near_tie}
    for cid in sorted(behind):
        progress = p.progress_true[cid]
        c = state.characters[cid]
        if cid in disputing:
            for wid in winners:
                rel = state.relationship(cid, wid)
                rel.friendship = max(-100.0, rel.friendship - 10.0)
                rel.history.append(f"near-tie on {p.name} ({state.date.year})")
            state.add_log(f"{c.name} was close behind on “{p.name}”.", kind="near_tie", character_ids=[cid, *winners])
            if player_id in (cid, *winners):
                state.event_hooks.append(EventHook(
                    kind="near_tie", roles={"winner": winners[0], "loser": cid, "finding": f.id},
                    data={"finding_importance": round(f.importance_estimate, 3)},
                ))
        if cid == player_id and c.current_problem_id == p.id:
            pct = min(99, int(100 * progress / p.difficulty))
            _notice(state, f"{_names(state, f)} published “{p.name}” before you could finish. "
                           f"You were {pct}% of the way there; that work is lost.")
    for c in state.living_characters():
        if c.current_problem_id == p.id:
            c.current_problem_id = None
            collaboration.leave(state, c)
            collaboration.disband(state, c)
    p.progress_true.clear()
    p.progress_rumor.clear()
    p.team_work.clear()


def _check_milestones(state: GameState, content: Content, program_id: str) -> None:
    prog = content.programs[program_id]
    ps = state.programs[program_id]
    published = [f for f in state.findings.values() if f.program_id == program_id and f.published]
    while ps.milestones_reached < len(prog.milestones) and len(published) >= prog.milestones[ps.milestones_reached].n_findings:
        m = prog.milestones[ps.milestones_reached]
        ps.milestones_reached += 1
        credit: dict[str, float] = {}
        for f in published:
            for a in f.authors:
                credit[a.character_id] = credit.get(a.character_id, 0.0) + a.credit_share * f.importance_estimate
        total = sum(credit.values()) or 1.0
        for cid in sorted(credit):
            state.characters[cid].prestige += m.reward * credit[cid] / total
        done = ps.milestones_reached == len(prog.milestones)
        state.add_log(
            f"{prog.name} reaches {'its last' if done else 'a'} milestone: {m.n_findings} published findings.",
            kind="milestone",
            character_ids=sorted(credit),
            epigraph="program_completed" if done else None,
        )


# --- decisions -----------------------------------------------------------------


def set_aside_closed_problem(state: GameState, content: Content) -> None:
    """If the player's current problem is no longer open (what it rests on was refuted, say), set it aside.

    Progress on it is kept for when it opens again. Without this the player would be working on a problem nobody
    can attempt until the next research phase dropped it silently (and the UI has nothing to show for it).
    """
    c = state.player
    p = state.problems.get(c.current_problem_id or "")
    if not c.alive or p is None or is_open(state, p):
        return
    if c.joined_id is not None:  # working on someone else's problem: just leave their team
        collaboration.leave(state, c)
        c.current_problem_id = None
        return
    if fieldwork.in_field(c, state.date.index) and c.fieldwork_problem_id == p.id:
        fieldwork.end(state, content, c, "the question the work served is in doubt")
    collaboration.leave(state, c)
    c.current_problem_id = None
    if p.closed:
        return  # solved by someone: the finding's own notices say so
    unmet = [state.problems[r].name for r in p.requires if state.problems[r].finding_id is None]
    why = (f"It rests on {', '.join(f'“{n}”' for n in unmet)}, which is open again" if unmet
           else "It can't be worked on for now")
    _notice(state, f"You set aside “{p.name}”. {why}. Your progress on it is kept for when it can be taken up again.")


def _notice(state: GameState, text: str, epigraph: str | None = None) -> None:
    open_decision(state, NOTICE, text, [DecisionOption(id="ok", label="Noted")], character_id=state.player_character_id,
                  epigraph=epigraph)


@register_resolver(NOTICE)
def _resolve_notice(state: GameState, content: Content, d: Decision, option_id: str) -> None:
    pass


def problem_label(state: GameState, content: Content, c: Character, p: Problem) -> str:
    planning = p.fieldwork is not None  # fieldwork: the months it would take in the field
    rate = expected_progress_per_month(state, content, c, p, planning=planning)
    off = "" if p.discipline_id == c.discipline_id else f", {content.disciplines[p.discipline_id].name}"
    remaining = p.difficulty - p.progress_true.get(c.id, 0.0)
    if rate <= 0:
        effort = "can't be worked on for now"
    else:
        effort = f"~{remaining / rate:.0f} research-months" + (" in the field" if planning else "")
    return f"{p.name} · {content.programs[p.program_id].name} (importance ≈ {p.importance_estimate:.1f}, {effort}{off})"


def open_choose_problem(state: GameState, content: Content) -> None:
    c = state.player
    if any(d.kind == CHOOSE_PROBLEM for d in state.pending_decisions):
        return
    n = content.balance.problems.choice_options
    # Own discipline first, then by apparent importance; the full list is always in the UI.
    candidates = sorted(
        attemptable_by(state, c.id),
        key=lambda p: (p.discipline_id != c.discipline_id, -p.importance_estimate, p.id),
    )[:n]
    # What they have just heard of is on their mind, however it ranks.
    shown = {p.id for p in candidates}
    can = {p.id: p for p in attemptable_by(state, c.id)}
    candidates += [can[k] for k in awareness.just_heard(state) if k in can and k not in shown][:3]
    options = [DecisionOption(id=p.id, label=problem_label(state, content, c, p)) for p in candidates]
    options.append(DecisionOption(id=READ_OPTION, label="Nothing for now: read widely (Erudition only)"))
    open_decision(
        state, CHOOSE_PROBLEM, f"{c.name} needs a problem to work on.", options, character_id=c.id,
        payload={"problem_ids": [p.id for p in candidates]},
    )


@register_resolver(CHOOSE_PROBLEM)
def _resolve_choose_problem(state: GameState, content: Content, d: Decision, option_id: str) -> None:
    try:
        set_current_problem(state, state.player, None if option_id == READ_OPTION else option_id)
    except ValueError as e:  # the world moved since the options were drawn up (apparatus decayed, a rival published)
        state.add_log(f"{state.player.name} can't take that up after all: {e}.", kind="research",
                      character_ids=[state.player_character_id])


def reading_flag(character_id: str) -> str:
    """Set while a character has deliberately chosen to read instead of taking a problem."""
    return f"reading:{character_id}"


def set_current_problem(state: GameState, c: Character, problem_id: str | None) -> None:
    if problem_id != c.current_problem_id:
        collaboration.disband(state, c)  # a lead who changes course releases the team
        collaboration.leave(state, c)
    flag = reading_flag(c.id)
    if problem_id is None:
        state.add_flag(flag)
    elif flag in state.event_flags:
        state.event_flags.remove(flag)
    if problem_id is not None:
        p = state.problems.get(problem_id)
        if p is None or not is_open(state, p):
            raise ValueError(f"problem {problem_id} cannot be attempted now")
        if problem_id not in {x.id for x in attemptable_by(state, c.id)}:
            missing = equipment.lacking(state, c, p)
            if missing:
                raise ValueError(f"{p.name} needs apparatus your university lacks: {', '.join(missing)}")
            raise ValueError(f"{c.name} already holds a result on {p.name}")
    c.current_problem_id = problem_id
    # Choosing a problem by command also satisfies a pending choose-problem prompt.
    if c.id == state.player_character_id:
        state.pending_decisions = [d for d in state.pending_decisions if d.kind != CHOOSE_PROBLEM]


def error_pending(state: GameState, finding_id: str | None = None) -> bool:
    """Whether the player has yet to decide what to do about an error in their own finished work."""
    return any(d.kind == FOUND_ERROR and finding_id in (None, d.payload["finding_id"]) for d in state.pending_decisions)


def open_found_error(state: GameState, content: Content, f: Finding) -> None:
    """D3.10: before the work counts as done (the credit, the journal, the way home), the player finds an error in it."""
    p = state.problems[f.problem_id]
    pc = state.player
    stay = ""
    if fieldwork.leads_party(pc, p):
        cost = fieldwork.next_term_cost(state, content, pc, p)
        stay = (f" You stay in {fieldwork.place_name(content, p)}: another term costs {cost:,.0f} marks." if pc.money >= cost
                else f" You can't afford another term in the field ({cost:,.0f} marks), so you come home first.")
    open_decision(
        state, FOUND_ERROR,
        f"The work on “{p.name}” is all but done. Going over it once more, you find an error in it.",
        [DecisionOption(id="rework", label="Go back to work on it",
                        tip="You keep about two thirds of your progress, and anyone working with you stays on." + stay),
         DecisionOption(id="as_is", label="Let it stand, error and all",
                        tip="The work is done: you decide next about credit and publication.")],
        character_id=pc.id, payload={"finding_id": f.id, "title": "An error in your work"},
    )


@register_resolver(FOUND_ERROR)
def _resolve_found_error(state: GameState, content: Content, d: Decision, option_id: str) -> None:
    f = state.findings[d.payload["finding_id"]]
    p = state.problems[f.problem_id]
    pc = state.player
    if not f.held or p.closed:
        return
    away = fieldwork.leads_party(pc, p)
    if option_id == "rework":
        f.held = False
        f.withdrawn = True
        p.progress_true[pc.id] = REWORK_KEEPS * p.difficulty
        for cid in p.team_work.get(pc.id, {}):
            p.team_work[pc.id][cid] *= REWORK_KEEPS
        state.add_log(f"{pc.name} finds an error in the work on “{p.name}” and goes back to it.", kind="research",
                      character_ids=[pc.id])
        if away:
            fieldwork.another_term(state, content, pc, p)
        return
    finish_work(state, pc, p)
    if away:
        fieldwork.end(state, content, pc, "the work is done")
    if len(f.authors) > 1:
        collaboration.open_credit_split(state, content, f)
    open_publish_or_hold(state, content, f, caught=True)
    if pc.current_problem_id is None and not state.has_flag(reading_flag(pc.id)):
        open_choose_problem(state, content)


def open_publish_or_hold(state: GameState, content: Content, f: Finding, caught: bool = False) -> None:
    """``caught``: the player knows of an error in it (publishing it all the same goes on the ledger)."""
    p = state.problems[f.problem_id]
    rivals = sorted(cid for cid in p.progress_rumor if cid != state.player_character_id)
    rival_txt = (
        " Known to be working on it: "
        + ", ".join(f"{state.characters[r].name} (~{p.progress_rumor[r]:.0%})" for r in rivals)
        + "."
        if rivals
        else " Nobody else is known to be working on it."
    )
    growth = content.balance.research.hold_importance_growth
    audit_txt = " You know there is an error in it." if caught else ""
    open_decision(
        state,
        PUBLISH_OR_HOLD,
        f"A result on “{p.name}” is ready (importance ≈ {f.importance_estimate:.1f}).{rival_txt}{audit_txt}",
        [
            DecisionOption(id="publish", label="Publish now and claim priority"
                           + stress.price_label(content, state.player, "publish_at_once"),
                           tip=stress.price_tip(content, state.player, "publish_at_once")),
            DecisionOption(id="hold", label=f"Hold it and keep polishing (+{growth - 1:.0%} value per term, risk of being scooped)"
                           + stress.price_label(content, state.player, "hold"),
                           tip=stress.price_tip(content, state.player, "hold")),
        ],
        character_id=state.player_character_id,
        payload={"finding_id": f.id, "caught": caught},
    )


def _self_audit(state: GameState, content: Content, f: Finding) -> bool:
    """D3.10: the player checks their own work before calling it done; Rigor catches errors, and so on by flaw type."""
    if content.doubt is None or f.sound_true:
        return False
    from . import doubt

    import math

    sens = doubt.sensitivity(content, state.player, f.flaw or "calculation")
    return state.rng.bernoulli(1.0 - math.exp(-content.doubt.settings.notice_rate * sens * 1.5))


@register_resolver(PUBLISH_OR_HOLD)
def _resolve_publish_or_hold(state: GameState, content: Content, d: Decision, option_id: str) -> None:
    f = state.findings[d.payload["finding_id"]]
    pc = state.player
    if option_id == "rework":  # only in saves from before FOUND_ERROR, when this prompt offered it
        p = state.problems[f.problem_id]
        f.held, f.withdrawn = False, True
        p.progress_true[pc.id] = REWORK_KEEPS * p.difficulty
        if pc.current_problem_id is None and pc.joined_id is None and is_open(state, p):
            pc.current_problem_id = p.id
            state.pending_decisions = [x for x in state.pending_decisions if x.kind != CHOOSE_PROBLEM]
        return
    stress.choice(state, content, pc, "publish_at_once" if option_id == "publish" else "hold")
    if option_id == "publish" and f.held:
        if d.payload.get("caught"):
            from .events import add_ledger

            add_ledger(state, pc, "act", f"Published “{state.problems[f.problem_id].name}” knowing it had an error",
                       [], magnitude=round(f.importance_estimate, 2), finding_ids=[f.id], revealed=False,
                       source="published_known_error")
        publish(state, content, f)


def rush(state: GameState, content: Content, c: Character) -> Finding:
    """Publish early (at >= rush_threshold progress) with a Rigor penalty on soundness."""
    r = content.balance.research
    if c.joined_id is not None:
        raise ValueError("the lead decides when to publish joint work")
    p = state.problems.get(c.current_problem_id or "")
    if p is None or not is_open(state, p):
        raise ValueError("no open problem to rush")
    progress = p.progress_true.get(c.id, 0.0)
    if progress < r.rush_threshold * p.difficulty:
        raise ValueError(f"rushing needs {r.rush_threshold:.0%} progress; at {progress / p.difficulty:.0%}")
    f = create_finding(state, content, c, p, rigor_penalty=r.rush_rigor_penalty, rushed=True)
    publish(state, content, f)
    fieldwork.go_home_if_over(state, content, c)
    stress.choice(state, content, c, "rush")
    return f


# --- NPC planning --------------------------------------------------------------


def choose_problem_for_npc(
    state: GameState, content: Content, c: Character, research_months: float, candidates: list[Problem] | None = None
) -> None:
    if candidates is None:
        candidates = attemptable_by(state, c.id)
    hinges = content.challenger_by_hinge()
    if any(p.id in hinges for p in candidates):  # a premature foundation is a crank's work (04 "Paradigm shifts")
        candidates = [
            p for p in candidates
            if p.id not in hinges or not (
                ("courageous" not in c.traits and paradigms.premature(state, content, p.id))
                or (state.player.alive and state.has_flag(paradigms.blocked_flag(c.id, p.id)))
            )
        ]
    if not candidates or research_months <= 0:
        return
    from .offices import prize_for

    pull = content.balance.offices.prize_pull
    if any(p.fieldwork is not None for p in candidates):  # only fieldwork they could set out for now
        candidates = [p for p in candidates if p.fieldwork is None or fieldwork.why_not(state, content, c, p) is None]
        if not candidates:
            return
    willing = content.fieldwork.npc_willingness if content.fieldwork is not None else 0.0
    weights = []
    for p in candidates:
        rate = expected_progress_per_month(state, content, c, p, planning=True) * research_months  # per term
        terms = (p.difficulty - p.progress_true.get(c.id, 0.0)) / max(rate, 1e-6)
        w = max(p.importance_estimate, 0.05) / (1.0 + terms / 6.0)
        if p.discipline_id != c.discipline_id:
            w *= F.off_discipline_multiplier(c.stats_true.breadth, content.balance) ** 2 * 0.5
        if not p.minor and prize_for(state, p.id) is not None:
            w *= pull  # a prize question pulls effort (03 "Academies and prizes")
        if p.fieldwork is not None:
            w *= willing  # travel is a big step
        weights.append(w)
    if sum(weights) <= 0:  # nothing they could make headway on (e.g. only far-off fields, no Breadth)
        return
    chosen = state.rng.weighted_choice(candidates, weights)
    c.current_problem_id = chosen.id
    if chosen.fieldwork is not None:
        fieldwork.start(state, content, c, chosen)


# --- the research phase ------------------------------------------------------------


def tick_held_findings(state: GameState, content: Content) -> None:
    growth = content.balance.research.hold_importance_growth
    for fid in sorted(state.findings):
        f = state.findings[fid]
        if not f.held:
            continue
        if f.hold_until_term is not None and state.date.index >= f.hold_until_term:
            publish(state, content, f)
            continue
        f.importance_true *= growth
        f.importance_estimate *= growth


def run_research(state: GameState, content: Content, research_months: dict[str, float]) -> None:
    """Progress for every researching character, in a shuffled order."""
    from . import relationships, testing  # both build on this module

    r = content.balance.research
    social = relationships.program_multipliers(state, content, research_months)
    nb = content.balance.npc
    player_id = state.player_character_id
    completed_this_term: set[str] = set()
    new_findings: list[Finding] = []

    for cid in state.rng.shuffled(sorted(research_months)):
        c = state.characters[cid]
        months = research_months[cid]
        if months <= 0 or not c.alive:
            continue
        c.stats_true.set("erudition", c.stats_true.erudition + r.erudition_per_month * months)
        p = state.problems.get(c.current_problem_id or "")
        if p is None:
            continue
        if not is_open(state, p):
            c.current_problem_id = None
            collaboration.leave(state, c)
            continue
        lead = c
        if c.joined_id is not None:
            if not collaboration.still_valid(state, c):
                collaboration.leave(state, c)  # the lead died, moved on, or changed course
                c.current_problem_id = None
                continue
            lead = state.characters[c.joined_id]
        gain = months * expected_progress_per_month(state, content, c, p) * social.get(cid, 1.0) * state.rng.lognormal_noise(r.noise_sd)
        if lead is not c:
            gain *= collaboration.efficiency(state, content, c, lead, p)
        collaboration.record(state, lead, c, p, gain)
        progress = p.progress_true.get(lead.id, 0.0) + gain
        if p.id in completed_this_term:
            progress = min(progress, p.difficulty * 0.999)
        p.progress_true[lead.id] = progress
        if progress >= p.difficulty:
            if not testing.attempt_build(state, content, lead, p):
                continue  # what it rested on was unsound, and the work failed
            completed_this_term.add(p.id)
            f = create_finding(state, content, lead, p, finish=False)
            if lead.id == player_id and _self_audit(state, content, f):
                p.progress_true[lead.id] = p.difficulty * 0.999
                open_found_error(state, content, f)  # the work isn't over until they have decided about it
                continue
            finish_work(state, lead, p)
            new_findings.append(f)

    update_rumors(state, content)

    for f in new_findings:
        author = state.characters[f.authors[0].character_id]
        if len(f.authors) > 1:
            if author.id == player_id:
                collaboration.open_credit_split(state, content, f)
            else:
                collaboration.apply_split(state, content, f, collaboration.npc_split(author))
        if author.id == player_id:
            open_publish_or_hold(state, content, f)
        elif "perfectionist" in author.traits or "perfectionist" in author.hidden_traits:
            f.hold_until_term = state.date.index + state.rng.randint(nb.perfectionist_hold_min, nb.perfectionist_hold_max)
        else:
            publish(state, content, f)


def update_rumors(state: GameState, content: Content) -> None:
    """What the player hears about who is working on what, and how far along they are.

    Correspondence decides it (03, 08): colleagues at your own university are
    always known; others are heard of by chance, more often with more months of
    letters and if they're friends. Letters also make estimates sharper; rivals
    write less, or mislead. Someone you heard of before but not this term keeps
    their last (stale) estimate.
    """
    from .offices import editor_disciplines
    from .relationships import friendship

    cb = content.balance.correspondence
    rb = content.balance.relationships
    sd0 = content.balance.problems.rumor_noise_sd
    pl = state.player
    letters = pl.correspond_months if pl.alive else 0.0
    sharpen = (1.0 + cb.noise_reduction_per_month * letters) ** 0.5
    edits = editor_disciplines(state, content, pl.id) if pl.alive else set()  # the editor sees the field's work early
    edit_bonus = content.balance.offices.editor_hear_bonus
    for pid in sorted(state.problems):
        p = state.problems[pid]
        if p.closed:
            continue
        heard: dict[str, float] = {}
        for cid in sorted(p.progress_true):
            c = state.characters[cid]
            if cid == pl.id or not c.alive or c.current_problem_id != p.id:
                continue
            f = friendship(state, pl.id, cid)
            if pl.university_id is not None and c.university_id == pl.university_id:
                chance = 1.0
            else:
                chance = cb.base_hear_chance + cb.hear_per_month * letters
                if f >= rb.friend_threshold:
                    chance += cb.friend_hear_bonus
                if p.discipline_id in edits:
                    chance += edit_bonus
            if state.rng.bernoulli(min(1.0, chance)):
                # Hearing who is working on what is also how you hear of the question itself (in your own field).
                if p.discipline_id == pl.discipline_id:
                    awareness.learn(state, pl, p, f"You hear that {c.name} is working on a question")
                sd = sd0 * (cb.rival_noise_multiplier if f <= rb.rival_threshold else 1.0) / sharpen
                frac = p.progress_true[cid] / p.difficulty
                heard[cid] = round(min(0.99, frac * state.rng.lognormal_noise(sd)), 3)
            elif cid in p.progress_rumor:
                heard[cid] = p.progress_rumor[cid]
        p.progress_rumor = heard


def is_researcher(c: Character) -> bool:
    return c.alive and c.position != Position.NONE
