"""Joint work (04 "Collaboration").

A team has a lead: members put their research months into the lead's
progress on the lead's problem, so the race is run by the team as one. Who
did how much is kept per problem (``Problem.team_work``); when the work is
done the lead proposes the credit split, and posterity uses the true shares.

- The team works with its best Insight, and without the off-field penalty if
  anyone on it is in the problem's discipline.
- Soundness uses a blend of the team's Rigor: a careful partner catches some,
  not all, of the others' errors.
- A doctoral student set to the advisor's own problem is a pair of hands,
  worth more in experimental fields.
- Partners at other universities work by correspondence, at reduced efficiency.
"""

from __future__ import annotations

from ..content import Content
from ..decisions import open_decision, register_resolver
from ..model import Character, Decision, DecisionOption, Finding, GameState, Position, Problem

CREDIT_SPLIT = "credit_split"
COLLAB_INVITE = "collab_invite"  # an NPC asks the player to join their work
SPLITS = ("generous", "contribution", "self_serving")


def has_trait(c: Character, t: str) -> bool:
    return t in c.traits or t in c.hidden_traits


def members(state: GameState, lead: Character) -> list[Character]:
    return [state.characters[m] for m in lead.team_ids if m in state.characters]


def team(state: GameState, c: Character) -> list[Character]:
    """The whole team a character belongs to, lead first (just the character, if none)."""
    lead = state.characters.get(c.joined_id or "") or c
    return [lead, *members(state, lead)]


def is_student_of(c: Character, lead: Character) -> bool:
    return c.position == Position.STUDENT and lead.id in c.advisor_ids


def join(state: GameState, member: Character, lead: Character) -> None:
    """``member`` puts their research into ``lead``'s current problem."""
    p = state.problems[lead.current_problem_id]  # type: ignore[index]
    leave(state, member)
    disband(state, member)
    member.current_problem_id = p.id
    if p.id not in member.known_problem_ids:
        member.known_problem_ids.append(p.id)  # set to work on it, they know it
    member.joined_id = lead.id
    if member.id not in lead.team_ids:
        lead.team_ids.append(member.id)
    work = p.team_work.setdefault(lead.id, {})
    if lead.id not in work:
        work[lead.id] = p.progress_true.get(lead.id, 0.0)
    own = p.progress_true.pop(member.id, 0.0)  # what they had on it alone joins the team's
    p.progress_rumor.pop(member.id, None)
    if own > 0:
        p.progress_true[lead.id] = p.progress_true.get(lead.id, 0.0) + own
        work[member.id] = work.get(member.id, 0.0) + own


def leave(state: GameState, member: Character) -> None:
    """Stop working for a lead. Work already done still counts at publication."""
    lead = state.characters.get(member.joined_id or "")
    if lead is not None and member.id in lead.team_ids:
        lead.team_ids.remove(member.id)
    member.joined_id = None


def disband(state: GameState, lead: Character) -> None:
    for m in members(state, lead):
        m.joined_id = None
    lead.team_ids = []


def still_valid(state: GameState, member: Character) -> bool:
    lead = state.characters.get(member.joined_id or "")
    return (
        lead is not None and lead.alive and member.alive and lead.joined_id is None
        and lead.current_problem_id is not None and lead.current_problem_id == member.current_problem_id
        and member.id in lead.team_ids
    )


def efficiency(state: GameState, content: Content, member: Character, lead: Character, p: Problem) -> float:
    """How much of a member's progress counts for the team."""
    cb = content.balance.collaboration
    if is_student_of(member, lead):
        base = cb.hands_experimental if content.disciplines[p.discipline_id].experimental else cb.hands_theoretical
        eff = base * (0.5 + member.stats_true.rigor / 20.0)
    else:
        eff = cb.colleague_efficiency
    if member.university_id != lead.university_id:
        eff *= cb.remote_efficiency
    return eff


def team_insight_and_field(state: GameState, c: Character, p: Problem) -> tuple[float, bool]:
    """(the best Insight on the team, whether anyone on it is in the problem's field) for this problem."""
    t = [x for x in team(state, c) if x.alive and x.current_problem_id == p.id] or [c]
    if c not in t:
        t.append(c)
    return max(x.stats_true.insight for x in t), any(x.discipline_id == p.discipline_id for x in t)


def record(state: GameState, lead: Character, contributor: Character, p: Problem, gain: float) -> None:
    if lead.team_ids or lead.id in p.team_work or contributor.id != lead.id:
        work = p.team_work.setdefault(lead.id, {})
        work[contributor.id] = work.get(contributor.id, 0.0) + gain


def work_shares(p: Problem, lead_id: str) -> dict[str, float]:
    """Who did how much of the lead's work on a problem. The lead is always listed, even with nothing done."""
    work = {cid: w for cid, w in sorted(p.team_work.get(lead_id, {}).items()) if w > 0 and cid != lead_id}
    total = sum(work.values()) + max(0.0, p.team_work.get(lead_id, {}).get(lead_id, 0.0))
    if not work or total <= 0:
        return {lead_id: 1.0}
    out = {lead_id: max(0.0, p.team_work[lead_id].get(lead_id, 0.0)) / total}
    out.update({cid: w / total for cid, w in work.items()})
    return out


def blended_rigor(authors: list[Character]) -> float:
    rig = [a.stats_true.rigor for a in authors]
    return 0.5 * (sum(rig) / len(rig) + max(rig))


def after_finding(state: GameState, lead: Character, p: Problem) -> None:
    """The work is done: the team disbands and the record of who did what is cleared."""
    for m in members(state, lead):
        if m.current_problem_id == p.id:
            m.current_problem_id = None
    disband(state, lead)
    p.team_work.pop(lead.id, None)


# --- credit ------------------------------------------------------------------


def split_shares(work: dict[str, float], lead_id: str, how: str, content: Content) -> dict[str, float]:
    cb = content.balance.collaboration
    if len(work) < 2 or how == "contribution":
        return dict(work)
    lead = work[lead_id]
    new_lead = lead * cb.generous_lead_factor if how == "generous" else lead + cb.self_serving_gain * (1.0 - lead)
    rest = 1.0 - lead
    out = {lead_id: new_lead}
    for cid, w in work.items():
        if cid != lead_id:
            out[cid] = (1.0 - new_lead) * (w / rest if rest > 0 else 1.0 / (len(work) - 1))
    return out


def apply_split(state: GameState, content: Content, f: Finding, how: str) -> None:
    """Set the credit shares and their consequences for the relationships (04 "Credit is a choice")."""
    cb = content.balance.collaboration
    lead_id = f.authors[0].character_id
    lead = state.characters[lead_id]
    work = {a.character_id: a.work_share if a.work_share is not None else a.credit_share for a in f.authors}
    shares = split_shares(work, lead_id, how, content)
    for a in f.authors:
        a.credit_share = round(shares[a.character_id], 4)
    f.credit_split = how
    from . import stress

    if how in ("generous", "self_serving"):
        stress.choice(state, content, lead, f"credit_{how}")
    _tell_player(state, f, lead, how)
    if lead.id != state.player_character_id and any(a.character_id == state.player_character_id for a in f.authors):
        from . import knowledge

        word = {"generous": "gave the junior names first", "self_serving": "took the lion's share"}.get(how)
        if word:
            for t in ("generous",) if how == "generous" else ("possessive", "vain"):
                knowledge.observe(state, lead, t, "collaborated",
                                  evidence=f"{word} on “{state.problems[f.problem_id].name}”, {state.date.year}")
    if how == "contribution":
        return
    for a in f.authors[1:]:
        m = state.characters[a.character_id]
        if not m.alive:
            continue
        rel = state.relationship(lead_id, m.id)
        p = state.problems[f.problem_id]
        if how == "generous":
            rel.friendship = min(100.0, rel.friendship + cb.generous_friendship)
            if is_student_of(m, lead):
                m.affinity_to_advisor = min(100.0, m.affinity_to_advisor + cb.generous_affinity)
        else:
            rel.friendship = max(-100.0, rel.friendship + cb.self_serving_friendship)
            if is_student_of(m, lead):
                m.affinity_to_advisor = max(0.0, m.affinity_to_advisor + cb.self_serving_affinity)
            if has_trait(m, "vain") or has_trait(m, "ambitious"):
                rel.friendship = max(-100.0, rel.friendship + cb.grudge_friendship)
                rel.history.append(f"credit taken on {p.name} ({state.date.year})")
    names = ", ".join(state.characters[a.character_id].name for a in f.authors[1:])
    what = "puts the junior names first" if how == "generous" else "takes the lion's share of the credit"
    state.add_log(f"On “{state.problems[f.problem_id].name}”, {lead.name} {what} (with {names}).",
                  kind="collaboration", character_ids=[a.character_id for a in f.authors])


def _tell_player(state: GameState, f: Finding, lead: Character, how: str) -> None:
    """The player on someone else's byline learns what they were given."""
    pid = state.player_character_id
    if lead.id == pid:
        return
    mine = next((a for a in f.authors if a.character_id == pid), None)
    if mine is None:
        return
    what = {"generous": "generously, putting the junior names first",
            "contribution": "by contribution",
            "self_serving": "in their own favour"}[how]
    did = f" You did {mine.work_share:.0%} of the work." if mine.work_share is not None else ""
    open_decision(
        state, "notice",
        f"{lead.name} has finished your joint work on “{state.problems[f.problem_id].name}” and divides the credit "
        f"{what}: you are credited with {mine.credit_share:.0%}.{did}",
        [DecisionOption(id="ok", label="Noted")], character_id=pid,
    )


def npc_split(lead: Character) -> str:
    if has_trait(lead, "generous"):
        return "generous"
    if has_trait(lead, "possessive") or has_trait(lead, "vain"):
        return "self_serving"
    return "contribution"


def open_credit_split(state: GameState, content: Content, f: Finding) -> None:
    lead = state.characters[f.authors[0].character_id]
    work = {a.character_id: a.work_share or 0.0 for a in f.authors}
    lines = ", ".join(f"{state.characters[cid].name} {w:.0%}" for cid, w in work.items())
    opts = []
    for how, label in (("generous", "Generous: put their names first"), ("contribution", "By contribution"),
                       ("self_serving", "Self-serving: take the lion's share")):
        sh = split_shares(work, lead.id, how, content)
        from . import stress

        key = f"credit_{how}" if how != "contribution" else None
        opts.append(DecisionOption(id=how, label=f"{label} (you {sh[lead.id]:.0%}){stress.price_label(content, lead, key)}",
                                   tip=stress.price_tip(content, lead, key) or "No effect on your stress."))
    open_decision(
        state, CREDIT_SPLIT,
        f"Your joint work on “{state.problems[f.problem_id].name}” is done. Who did the work: {lines}. "
        "How will you divide the credit? Generosity wins affinity and helps a student's placement; "
        "taking more costs goodwill, and a Vain or Ambitious collaborator will hold a grudge. "
        "Posterity will see who really did the work.",
        opts, character_id=lead.id, payload={"finding_id": f.id},
    )


@register_resolver(CREDIT_SPLIT)
def _resolve_credit_split(state: GameState, content: Content, d: Decision, option_id: str) -> None:
    f = state.findings.get(d.payload["finding_id"])
    if f is not None and f.credit_split is None:
        apply_split(state, content, f, option_id)


def settle_pending_split(state: GameState, content: Content, f: Finding) -> None:
    """Publishing before choosing a split: by contribution."""
    for d in list(state.pending_decisions):
        if d.kind == CREDIT_SPLIT and d.payload.get("finding_id") == f.id:
            state.pending_decisions.remove(d)
    if f.credit_split is None and len(f.authors) > 1:
        apply_split(state, content, f, "contribution")


# --- invitations and NPC teams ---------------------------------------------------------


def invite_status(state: GameState, content: Content, lead: Character, c: Character) -> str | None:
    """Why ``c`` can't be invited onto ``lead``'s problem, or None."""
    from .relationships import friendship

    cb = content.balance.collaboration
    if lead.current_problem_id is None:
        return "you aren't working on a problem"
    if lead.joined_id is not None:
        return "you are working on someone else's problem"
    if c.id == lead.id or not c.alive:
        return "not possible"
    if c.id in lead.team_ids:
        return f"{c.name} is already working with you"
    if c.position in (Position.NONE, Position.STUDENT):
        return f"{c.name} isn't at a university" if c.position == Position.NONE else "set your own students to work from the Students tab"
    if c.joined_id is not None or c.team_ids:
        return f"{c.name} already has a collaboration"
    if friendship(state, lead.id, c.id) < cb.invite_friendship_min:
        return f"you aren't close enough (friendship {cb.invite_friendship_min:.0f} needed)"
    if state.has_flag(f"invite_declined:{c.id}@{state.date.year}"):
        return f"{c.name} declined this year"
    return None


def accept_chance(state: GameState, content: Content, lead: Character, c: Character) -> float:
    from .relationships import friendship

    cb = content.balance.collaboration
    p = state.problems[lead.current_problem_id]  # type: ignore[index]
    chance = cb.accept_base + friendship(state, lead.id, c.id) / 100.0
    if c.discipline_id == p.discipline_id:
        chance += cb.accept_same_field
    if has_trait(c, "gregarious"):
        chance += 0.15
    if has_trait(c, "solitary"):
        chance -= 0.25
    own = state.problems.get(c.current_problem_id or "")
    if own is not None and own.difficulty > 0 and own.progress_true.get(c.id, 0.0) / own.difficulty > 0.5:
        chance -= 0.25  # deep in their own work
    return max(0.05, min(0.95, chance))


def invite(state: GameState, content: Content, lead: Character, c: Character) -> bool:
    from .awareness import learn

    why = invite_status(state, content, lead, c)
    if why is not None:
        raise ValueError(why)
    p = state.problems[lead.current_problem_id]  # type: ignore[index]
    if not state.rng.bernoulli(accept_chance(state, content, lead, c)):
        state.add_flag(f"invite_declined:{c.id}@{state.date.year}")
        state.add_log(f"{c.name} declines to join {lead.name}'s work on “{p.name}”.", kind="collaboration",
                      character_ids=[lead.id, c.id])
        if lead.id == state.player_character_id:
            from . import knowledge

            for t in ("solitary", "possessive"):
                knowledge.observe(state, c, t, "letter", evidence=f"declined your invitation, {state.date.year}")
        return False
    learn(state, c, p, "invitation")
    join(state, c, lead)
    where = "" if c.university_id == lead.university_id else " by correspondence"
    state.add_log(f"{c.name} joins {lead.name}'s work on “{p.name}”{where}.", kind="collaboration",
                  character_ids=[lead.id, c.id])
    return True


def year_end(state: GameState, content: Content) -> None:
    """NPC friends in the same program team up; NPC professors in experimental fields take students as hands."""
    from .awareness import knows
    from .lineage import current_students

    cb = content.balance.collaboration
    player_id = state.player_character_id
    academics = [c for c in state.living_characters()
                 if c.id != player_id and c.position not in (Position.NONE, Position.STUDENT, Position.EMERITUS)]
    free = {c.id for c in academics if c.joined_id is None and not c.team_ids and c.current_problem_id
            and c.fieldwork_until is None}
    friends: dict[str, list[str]] = {}  # only pairs close enough to team up
    for key in sorted(state.relationships):
        if state.relationships[key].friendship >= cb.npc_team_friendship:
            a, b = key.split("|")
            friends.setdefault(a, []).append(b)
            friends.setdefault(b, []).append(a)
    for lead in sorted(academics, key=lambda c: (-c.prestige, c.id)):
        if lead.id not in free or lead.current_problem_id is None:
            continue
        p = state.problems[lead.current_problem_id]
        if p.closed:
            continue
        # students as hands; a school builder uses them as the player does, in any field (10, M10.2)
        from .careers import school_builder

        school = school_builder(state, content, lead)
        if school or content.disciplines[p.discipline_id].experimental:
            chance = 0.75 if school else cb.npc_hands_chance
            for s in current_students(state, lead.id):
                if (s.alive and s.id != player_id and s.joined_id is None and s.university_id == lead.university_id
                        and state.rng.bernoulli(chance)):
                    join(state, s, lead)
        # a friend in the same program
        for oid in sorted(friends.get(lead.id, [])):
            other = state.characters[oid]
            if oid not in free or other.prestige > lead.prestige:
                continue
            q = state.problems.get(other.current_problem_id or "")
            if q is None or q.program_id != p.program_id:
                continue
            chance = cb.npc_team_chance * (1.0 if other.university_id == lead.university_id else cb.remote_efficiency)
            if state.rng.bernoulli(chance):
                if not knows(other, p):
                    other.known_problem_ids.append(p.id)
                join(state, other, lead)
                free.discard(other.id)
                free.discard(lead.id)
                break
    maybe_invite_player(state, content)


# --- an NPC asks the player -------------------------------------------------------------


def maybe_invite_player(state: GameState, content: Content) -> None:
    """Yearly: perhaps a friend working in the player's field asks the player to join their work."""
    from .awareness import knows, published_programs
    from .equipment import lacking
    from .relationships import friendship

    cb = content.balance.collaboration
    pl = state.player
    if (not pl.alive or pl.position in (Position.NONE, Position.STUDENT, Position.EMERITUS) or pl.joined_id
            or any(d.kind == COLLAB_INVITE for d in state.pending_decisions)):
        return
    if not state.rng.bernoulli(cb.npc_invite_player_chance):
        return
    mine = published_programs(state, pl)
    cands, weights = [], []
    for c in state.living_characters():
        if c.id == pl.id or c.position in (Position.NONE, Position.STUDENT, Position.EMERITUS) or c.joined_id:
            continue
        p = state.problems.get(c.current_problem_id or "")
        if p is None or p.closed or not knows(c, p) or lacking(state, pl, p) or p.id == pl.current_problem_id:
            continue
        if p.discipline_id != pl.discipline_id and p.program_id not in mine:
            continue
        f = friendship(state, pl.id, c.id)
        if f < cb.invite_friendship_min:
            continue
        cands.append(c)
        weights.append(f)
    if not cands:
        return
    lead = state.rng.weighted_choice(cands, weights)
    p = state.problems[lead.current_problem_id]  # type: ignore[index]
    where = state.universities[lead.university_id].name if lead.university_id else "outside the universities"
    by_letter = "" if lead.university_id == pl.university_id else " You would work by letter, at reduced efficiency."
    known = [t for t in lead.traits if t in ("generous", "possessive", "vain")]
    temper = f" They are known as {', '.join(content.traits[t].name for t in known)}." if known else ""
    open_decision(
        state, COLLAB_INVITE,
        f"{lead.name} ({lead.position.value} at {where}) asks you to join their work on “{p.name}” "
        f"({content.programs[p.program_id].name}, importance ≈ {p.importance_estimate:.1f}). Your research months would "
        f"go into their progress; they lead, and they will divide the credit when it is done.{temper}{by_letter} "
        "Your own problem waits (your progress on it is kept), and anyone working with you is released.",
        [DecisionOption(id="accept", label=f"Join {lead.name}"), DecisionOption(id="decline", label="Decline politely")],
        character_id=pl.id, payload={"lead_id": lead.id, "problem_id": p.id},
    )


@register_resolver(COLLAB_INVITE)
def _resolve_invite(state: GameState, content: Content, d: Decision, option_id: str) -> None:
    from .awareness import learn
    from .research import set_current_problem

    pl = state.player
    lead = state.characters.get(d.payload["lead_id"])
    p = state.problems.get(d.payload["problem_id"])
    if option_id != "accept":
        if lead is not None:
            rel = state.relationship(pl.id, lead.id)
            rel.friendship = max(-100.0, rel.friendship - content.balance.collaboration.decline_friendship)
        return
    if lead is None or p is None or not lead.alive or p.closed or lead.current_problem_id != p.id or lead.joined_id:
        state.add_log("The invitation has lapsed: the work has moved on.", kind="collaboration", character_ids=[pl.id])
        return
    learn(state, pl, p, "invitation")
    try:
        set_current_problem(state, pl, p.id)
    except ValueError as e:  # e.g. your university's apparatus fell into disrepair meanwhile
        state.add_log(f"You can't join {lead.name}'s work after all: {e}.", kind="collaboration", character_ids=[pl.id])
        return
    join(state, pl, lead)
    state.add_log(f"{pl.name} joins {lead.name}'s work on “{p.name}”.", kind="collaboration", character_ids=[pl.id, lead.id])
