"""Fieldwork and archives (10, M11.3).

Some problems can only be worked on in the field (``fieldwork`` in programs.yaml): an archive trip in the
vacation, a year in Italy or Greece, an expedition of years. Setting out:

- costs money, and a professor needs leave: favor with the ministry, or it costs Respectability;
- takes the character away for the whole period: all research goes to that problem, no lectures, no offices,
  no advising, no lobbying, and letters count for less (budget.compute_budget, appointments._stake);
- students can go along as hands (large affinity gains, training, real risk);
- where the place has local scholars, one may join the work: a character with their own stats, research and
  credit; the split is the player's choice at publication, and posterity sees it.

Everyone stays until the work is done (or someone else answers the question) or until the money runs out: each term
in the field costs the trip's cost spread over its usual length. The player may also choose to come home. Lecture
fees stop while away; the salary goes on. NPCs set out only once they have saved enough to expect to finish
(``npc_plan``), and one who has to come home first goes back when they have saved enough again (``npc_resume``).

Every term away brings Erudition, a chance of illness or worse, a chance of a new question met on the way (``find``:
often in another field than the one they went for, and never just another minor problem),
and for the player and the lineage a chance of an event (events.yaml, hook ``fieldwork``, filtered by kind and
place). Explorers come home with Respectability. Officers and craftsmen have perks (fieldwork.yaml).
"""

from __future__ import annotations

import math

from ..content import Content, FieldKind, UniversityDef
from ..model import Character, Decision, EventHook, GameState, Position, Problem, Trip
from . import awareness, collaboration

_PROFESSORS = (Position.ORDINARIUS, Position.EXTRAORDINARIUS, Position.PRIVATDOZENT)


def spec(p: Problem | None) -> dict | None:
    return p.fieldwork if p is not None else None


def in_field(c: Character, now: int) -> bool:
    return c.fieldwork_until is not None and now <= c.fieldwork_until


def blocks(state: GameState, c: Character, p: Problem) -> bool:
    """Whether ``c`` can't make progress on ``p`` because it needs the field and they aren't there for it."""
    return p.fieldwork is not None and not (in_field(c, state.date.index) and c.fieldwork_problem_id == p.id)


def kind_of(content: Content, p: Problem) -> FieldKind:
    assert p.fieldwork is not None and content.fieldwork is not None
    return content.fieldwork.kinds[p.fieldwork["kind"]]


def place_name(content: Content, p: Problem) -> str:
    assert p.fieldwork is not None
    pl = content.fieldwork_places.get(p.fieldwork["place"])
    return pl.name if pl is not None else p.fieldwork["place"]


_KIND_WORDS = {"archive": "an archive trip", "dig": "an excavation", "expedition": "an expedition",
               "observation": "an observing station"}


def _patron_share(state: GameState, content: Content, c: Character) -> float:
    if c.id not in state.patronage:
        return 0.0
    from .culture import fieldwork_share

    return fieldwork_share(state, content, c)


def term_cost(p: Problem) -> float:
    """What a term in the field costs: the trip's cost spread over its usual length."""
    fw = p.fieldwork
    assert fw is not None
    return float(fw.get("cost", 0.0)) / max(1, int(fw.get("terms", 1)))


def describe(content: Content, p: Problem) -> str:
    """For the player: "an archive trip: the Royal Library in Paris, usually 1 term, 200 marks a term"."""
    fw = p.fieldwork
    assert fw is not None
    terms = int(fw.get("terms", 1))
    return (f"{_KIND_WORDS.get(fw['kind'], fw['kind'])}: {place_name(content, p)}, usually {terms} term{'' if terms == 1 else 's'}, "
            f"{term_cost(p):,.0f} marks a term")


def away_label(state: GameState, content: Content, c: Character) -> str | None:
    """Where the character is, while in the field."""
    if not in_field(c, state.date.index) or c.fieldwork_until is None:
        return None
    p = state.problems.get(c.fieldwork_problem_id or "")
    where = place_name(content, p) if p is not None and p.fieldwork is not None else "the field"
    lead = state.characters.get(c.fieldwork_leader_id or "")
    with_ = f", with {lead.name}" if lead is not None and lead.id != c.id else ""
    out = f"Away in {where}{with_}" + (f", for {p.name}" if p is not None else "") + "."
    if c.id == state.player_character_id and (lead is None or lead.id == c.id) and p is not None and p.fieldwork:
        out += (f" You stay until the work is done or the money runs out ({term_cost(p):,.0f} marks a term),"
                " or until you come home.")
    return out


def perk(content: Content, c: Character, what: str) -> float:
    """Background (officers, craftsmen) and, D5.4, traits: how a kind of trip suits someone."""
    if content.fieldwork is None:
        return 1.0
    x = float(content.fieldwork.perks.get(c.background, {}).get(what, 1.0))
    tp = content.fieldwork.trait_perks
    if tp:
        for t in (*c.traits, *c.hidden_traits):
            if t in tp:
                x *= float(tp[t].get(what, 1.0))
    return x


def fit(content: Content, c: Character) -> float:
    """One number for how well someone suits the rougher trips: finds and windfalls up, risk and illness down."""
    return perk(content, c, "find") * perk(content, c, "windfall") / (perk(content, c, "risk") * perk(content, c, "illness")) ** 0.5


ROUGH = ("dig", "expedition")


def leads_party(c: Character, p: Problem) -> bool:
    """Whether ``c`` is in the field for ``p``, and not in someone else's party."""
    return c.fieldwork_until is not None and c.fieldwork_problem_id == p.id and c.fieldwork_leader_id == c.id


def _trip(state: GameState, lead: Character) -> Trip | None:
    for t in reversed(state.trips):
        if t.lead_id == lead.id and t.end is None:
            return t
    return None


def why_not(state: GameState, content: Content, c: Character, p: Problem) -> str | None:
    """Why ``c`` can't set out to work on ``p`` now (None: they can)."""
    from .problems import is_open

    fw = p.fieldwork
    if fw is None or content.fieldwork is None:
        return "it needs no fieldwork"
    if not c.alive:
        return "dead"
    if in_field(c, state.date.index):
        return "already away"
    if c.position in (Position.STUDENT, Position.EMERITUS):
        return "students go along with someone; they don't lead"
    if not is_open(state, p):
        return "the problem isn't open"
    if not awareness.knows(c, p):
        return "unknown to them"
    need = term_cost(p)
    if c.money < need:
        return f"it costs {need:.0f} marks a term"
    if c.id != state.player_character_id:
        if (c.fieldwork_resume_id == p.id and c.fieldwork_home_term is not None
                and state.date.index - c.fieldwork_home_term < content.fieldwork.npc_rest_terms):
            return "only just home from it"
        terms, need = npc_plan(state, content, c, p)
        if terms > max(2.0, content.fieldwork.npc_max_stretch * int(fw.get("terms", 1))):
            return "it would take them too long"
        if c.money < need:
            return "they are still saving for it"
    return None


def npc_plan(state: GameState, content: Content, c: Character, p: Problem) -> tuple[float, float]:
    """(terms in the field an NPC expects to need for what is left of ``p``, the money they want in hand first)."""
    from .. import formulas as F
    from ..model import ActionType
    from .budget import TermBudget
    from .economy import term_income_and_need
    from .research import expected_progress_per_month
    from .stress import work_multiplier

    fd = content.fieldwork
    assert fd is not None
    letters = (c.allocation or content.balance.default_allocation).get(ActionType.CORRESPOND, 0.0)
    months = F.work_months_per_term(c.stats_true.sitzfleisch, content.balance.budget) * (1.0 - letters)
    months *= work_multiplier(content, c, state.date.index)
    rate = expected_progress_per_month(state, content, c, p, planning=True) * months
    if rate <= 0:
        return float("inf"), float("inf")
    terms = max(1.0, (p.difficulty - p.progress_true.get(c.id, 0.0)) / rate)
    away = TermBudget(total_months=0.0, teaching_months=0.0, scutwork_multiplier=1.0, slipped_months=0.0)
    income, household = term_income_and_need(state, content, c, away)  # no lecture fees while away
    a_term = term_cost(p) * (1.0 - _patron_share(state, content, c)) + max(0.0, household - income)
    return terms, math.ceil(terms * fd.npc_margin) * a_term + kind_of(content, p).npc_reserve


def npc_term_start(state: GameState, content: Content, c: Character) -> None:
    """An NPC at home doesn't sit over a problem that only moves in the field; they go back to it when they can."""
    if c.fieldwork_until is not None or content.fieldwork is None:
        return
    cur = state.problems.get(c.current_problem_id or "")
    if cur is not None and cur.fieldwork is not None and c.joined_id is None:
        c.current_problem_id = None
        if c.fieldwork_resume_id is None and cur.progress_true.get(c.id, 0.0) > 0:
            c.fieldwork_resume_id, c.fieldwork_home_term = cur.id, state.date.index
    if c.fieldwork_resume_id is not None:
        npc_resume(state, content, c)


def npc_resume(state: GameState, content: Content, c: Character) -> bool:
    """An NPC who came home with work in the field unfinished sets out again once they have saved enough for it."""
    from .problems import holds_finding_on, is_open

    p = state.problems.get(c.fieldwork_resume_id or "")
    if p is None or p.closed or c.position == Position.EMERITUS or holds_finding_on(state, c.id, p.id):
        c.fieldwork_resume_id = c.fieldwork_home_term = None
        return False
    if not is_open(state, p) or c.joined_id is not None or c.team_ids:
        return False
    cur = state.problems.get(c.current_problem_id or "")
    if cur is not None and cur.progress_true.get(c.id, 0.0) > 0.5 * cur.difficulty:
        return False  # they finish what they have in hand first
    if why_not(state, content, c, p) is not None:
        return False
    start(state, content, c, p)
    return True


def party_candidates(state: GameState, c: Character) -> list[Character]:
    """Students who could go along: their own doctoral students, at home."""
    now = state.date.index
    return [s for s in state.students_index().get(c.id, []) if s.alive and not in_field(s, now)]


def start(state: GameState, content: Content, c: Character, p: Problem, party: list[Character] | None = None) -> None:
    fw = p.fieldwork
    fd = content.fieldwork
    assert fw is not None and fd is not None
    now = state.work_index  # the first term away
    again = c.fieldwork_resume_id == p.id
    c.fieldwork_resume_id = c.fieldwork_home_term = None
    cost = term_cost(p) * (1.0 - _patron_share(state, content, c))  # a term at a time; D2.4: a patron pays part of it
    where = place_name(content, p)
    c.money -= cost
    if c.position in _PROFESSORS:  # leave from teaching
        if c.favor >= fd.leave_favor:
            c.favor = round(c.favor - fd.leave_favor, 3)
            how = "The ministry grants leave."
        else:
            c.stats_true.set("respectability", c.stats_true.respectability - fd.leave_respectability)
            how = "Without the ministry's leave, the faculty grumbles about the lectures left unread."
    else:
        how = ""
    collaboration.leave(state, c)
    c.current_problem_id = p.id
    _set_away(c, p.id, now, c.id)
    members = []
    for s in party or []:
        if s.alive and not in_field(s, now):
            _set_away(s, p.id, now, c.id)
            collaboration.join(state, s, c)
            members.append(s.name)
    kind = kind_of(content, p)
    pl = content.fieldwork_places.get(fw["place"])
    local = None
    if pl is not None and pl.local_origin is not None and state.rng.bernoulli(kind.local_collaborator_chance):
        local = _local_scholar(state, content, c, p, pl)
        _set_away(local, p.id, now, c.id)
        collaboration.join(state, local, c)
    if p.fieldwork["kind"] in ROUGH:  # D5.4: a record of the trip
        state.trips.append(Trip(lead_id=c.id, kind=p.fieldwork["kind"], start=now, prestige_before=round(c.prestige, 2),
                                fit=round(fit(content, c), 3)))
    with_ = f", with {', '.join(members)}" if members else ""
    text = f"{c.name} sets out {'again ' if again else ''}for {where}{with_}, to work on {p.name}. {how}".strip()
    if local is not None:
        text += f" There {local.name}, who knows the place better than any visitor, joins the work."
    state.add_log(text, kind="fieldwork", character_ids=[c.id] + ([local.id] if local else []))


def _set_away(c: Character, problem_id: str, until: int, leader_id: str) -> None:
    c.fieldwork_problem_id = problem_id
    c.fieldwork_until = until
    c.fieldwork_leader_id = leader_id
    c.current_problem_id = problem_id


def _local_scholar(state: GameState, content: Content, lead: Character, p: Problem, pl) -> Character:  # type: ignore[no-untyped-def]
    """A scholar of the place: their own stats and research, met in the field."""
    from ..characters import generate_character

    religion = pl.local_religion or content.name_groups[pl.local_origin].religions[0]
    place = UniversityDef(
        id=pl.id, name=pl.name, state="", prestige_by_discipline={}, funding=0.0, chairs=[],
        catchment_religion={religion: 1.0}, catchment_origin={pl.local_origin: 1.0},
    )
    age = state.rng.randint(28, 55)
    c = generate_character(state, content, university=place, discipline_id=p.discipline_id, position=Position.NONE,
                           birth_year=state.date.year - age)
    c.university_id = None
    c.allocation = dict(content.balance.default_allocation)
    c.stats_true.set("erudition", c.stats_true.erudition + 3.0)  # they know the place and its sources
    c.known_problem_ids.append(p.id)
    state.characters[c.id] = c
    return c


def end(state: GameState, content: Content, lead: Character, why: str | None = None) -> None:
    """Everyone in ``lead``'s party comes home (or, for a local scholar, stays home and goes their own way)."""
    p = state.problems.get(lead.fieldwork_problem_id or "")
    t = _trip(state, lead)
    if t is not None:
        t.end = state.date.index
        t.died = t.died or not lead.alive
        if lead.alive:
            from . import collections

            collections.on_trip_end(state, content, lead, t.finds, t.windfalls)  # D6.2: specimens shipped home
    party = [x for x in state.living_characters() if x.fieldwork_leader_id == lead.id and x.id != lead.id]
    for x in [lead, *party]:
        if x.fieldwork_problem_id is None:
            continue
        x.fieldwork_problem_id = None
        x.fieldwork_until = None
        x.fieldwork_leader_id = None
        if x is not lead:
            collaboration.leave(state, x)
            if x.position == Position.STUDENT:
                x.current_problem_id = None
            elif x.university_id is None:
                x.current_problem_id = None  # a local scholar goes back to their own work
    if p is not None and lead.alive and content.fieldwork is not None and p.fieldwork is not None:
        resp = kind_of(content, p).respectability_on_return
        if resp:
            lead.stats_true.set("respectability", lead.stats_true.respectability + resp)
        state.add_log(f"{lead.name} comes home from {place_name(content, p)}" + (f": {why}" if why else ".")
                      , kind="fieldwork", character_ids=[lead.id])
    if lead.id == state.player_character_id:  # what happened out there and wasn't answered is over
        state.pending_decisions = [d for d in state.pending_decisions if not _from_the_field(content, d)]
        state.deferred_decisions = [d for d in state.deferred_decisions if not _from_the_field(content, d)]
    elif lead.alive and p is not None and lead.current_problem_id == p.id:
        # Nothing can be done on it at home: they take up something else, and go back when they can afford to.
        lead.current_problem_id = None
        if not p.closed:
            lead.fieldwork_resume_id, lead.fieldwork_home_term = p.id, state.date.index


def _from_the_field(content: Content, d: Decision) -> bool:
    """A choice put to the player by something that happened in the field."""
    ev = content.events.get(d.payload.get("event_id", "")) if d.kind == "event" else None
    return ev is not None and ev.trigger.hook == "fieldwork"


def unanswered(state: GameState, content: Content) -> bool:
    """Whether something that happened in the field is waiting for the player's answer."""
    return any(_from_the_field(content, d) for d in state.pending_decisions)


def _over(state: GameState, c: Character, p: Problem) -> str | None:
    """Why the lead's stay has served its purpose and they go home (None: there is work to do yet)."""
    from .problems import is_open

    if p.closed:
        mine = p.finding_id is not None and any(a.character_id == c.id for a in state.findings[p.finding_id].authors)
        return "the work is done" if mine else "someone else has answered the question"
    if c.current_problem_id == p.id:
        return None
    if any(f.problem_id == p.id and (f.held or f.in_press) and any(a.character_id == c.id for a in f.authors)
           for f in state.findings.values()):
        return "the work is done"  # held, or at a journal: it can be written up at home
    return "the work is set aside" if is_open(state, p) else "the question the work served is in doubt"


def go_home_if_over(state: GameState, content: Content, c: Character) -> None:
    """The lead comes home at once if there is nothing left to do in the field."""
    p = state.problems.get(c.fieldwork_problem_id or "")
    if c.alive and p is not None and c.fieldwork_leader_id == c.id and (why := _over(state, c, p)) is not None:
        end(state, content, c, why)


def term_update(state: GameState, content: Content) -> None:
    """The term in the field: what it teaches, what it costs, what turns up; home when the time is up."""
    if content.fieldwork is None:
        return
    now = state.date.index
    away = [c for c in state.living_characters() if c.fieldwork_until is not None]
    if not away:
        return
    from .appointments import _lineage_ids
    from . import lifecycle, stress
    from .research import error_pending

    lineage = _lineage_ids(state)
    rng = state.rng
    for c in away:
        if not c.alive or c.fieldwork_until is None:
            continue
        lead = state.characters.get(c.fieldwork_leader_id or "")
        p = state.problems.get(c.fieldwork_problem_id or "")
        if p is None or p.fieldwork is None or lead is None:
            c.fieldwork_problem_id = c.fieldwork_until = c.fieldwork_leader_id = None
            continue
        if not lead.alive and c is not lead:
            continue  # handled when the lead's death is noticed below
        kind = kind_of(content, p)
        c.fieldwork_terms += 1
        student = c is not lead and c.position == Position.STUDENT
        c.stats_true.set("erudition", c.stats_true.erudition + kind.erudition_per_term
                         + (kind.student_training if student else 0.0))
        if student:
            c.affinity_to_advisor = min(100.0, c.affinity_to_advisor + kind.student_affinity_per_term)
        risk = kind.risk * perk(content, c, "risk")
        if risk and rng.bernoulli(risk):
            lifecycle.die(state, content, c, cause=f"dies in {place_name(content, p)}")
            if c is lead:
                t = _trip(state, lead)
                if t is not None:
                    t.died = True
                end(state, content, lead, None)
            elif student and lead.id == state.player_character_id:
                student_died(state, content, lead, c, place_name(content, p))
            continue
        ill = kind.illness * perk(content, c, "illness")
        if ill and rng.bernoulli(ill):
            stress.add(state, content, c, 1.5, f"fever in {place_name(content, p)}")
        if c is lead:
            t = _trip(state, lead)
            over = _over(state, c, p)
            asked = c.id == state.player_character_id and error_pending(state)  # done, but for the error they found
            if kind.find_chance and rng.bernoulli(min(0.95, kind.find_chance * perk(content, c, "find"))):
                if find(state, content, c, always=False) is not None and t is not None:
                    t.finds += 1
            lucky = min(0.9, kind.windfall_chance * perk(content, c, "windfall"))
            if lucky and over is None and not asked and rng.bernoulli(lucky):
                # D5.4: a stroke of luck; with the work nearly done, it opens another question instead
                ahead = p.difficulty - p.progress_true.get(c.id, 0.0) > kind.windfall_share * p.difficulty
                if ahead:
                    add_progress(state, c, kind.windfall_share)
                else:
                    find(state, content, c)
                c.prestige = round(c.prestige + kind.windfall_prestige, 2)
                c.stats_true.set("inspiration", min(20.0, c.stats_true.inspiration + 0.5))
                if t is not None:
                    t.windfalls += 1
                if c.id == state.player_character_id:
                    from .research import _notice

                    what = f"the work on “{p.name}” leaps ahead" if ahead else "a find beyond what you came for"
                    _notice(state, f"In {place_name(content, p)}, luck: {what}, and the letters home are read aloud in the "
                                   "faculty.")
            if over is not None:
                end(state, content, c, over)
            elif asked:
                _stay_on(state, c)  # until they decide what to do about it (research.FOUND_ERROR)
            elif now >= c.fieldwork_until:
                another_term(state, content, c, p)
            # Something happens on the way: only to someone who is still out there.
            if (c.fieldwork_until is not None and not asked and (c.id == state.player_character_id or c.id in lineage)
                    and rng.bernoulli(kind.event_chance)):
                state.event_hooks.append(EventHook(
                    kind="fieldwork", roles={"traveller": c.id},
                    data={"kind": p.fieldwork["kind"], "place": p.fieldwork["place"],
                          "place_name": place_name(content, p), "problem": p.name},
                ))
    for c in away:  # parties whose lead died
        lead = state.characters.get(c.fieldwork_leader_id or "")
        if c.fieldwork_until is not None and lead is not None and not lead.alive and c is not lead:
            c.fieldwork_problem_id = c.fieldwork_until = c.fieldwork_leader_id = None
            collaboration.leave(state, c)
            c.current_problem_id = None


def student_died(state: GameState, content: Content, lead: Character, s: Character, where: str) -> None:
    """D5.4: a student who went along dies in the field: a ledger entry and grief for the one who took them."""
    from . import events, stress

    events.add_ledger(state, lead, "act", f"Took {s.name} to {where}, where they died, {state.date.year}.", [s.id],
                      magnitude=1.0, source="student_died_in_field")
    stress.add(state, content, lead, 4.0, f"{s.name}'s death in {where}")


def year_end(state: GameState, content: Content) -> None:
    """D5.4: three years after a trip, what it brought (for the balance reads)."""
    now = state.date.index
    for t in state.trips:
        if t.end is not None and t.prestige_after is None and now - t.end >= 9:
            c = state.characters.get(t.lead_id)
            t.prestige_after = round(c.prestige, 2) if c is not None and c.alive else 0.0


def next_term_cost(state: GameState, content: Content, c: Character, p: Problem) -> float:
    return term_cost(p) * (1.0 - _patron_share(state, content, c))


def another_term(state: GameState, content: Content, c: Character, p: Problem) -> None:
    """The party stays a term more if the money is there; otherwise home."""
    cost = next_term_cost(state, content, c, p)
    if c.money < cost:
        end(state, content, c, "the money has run out")
        return
    c.money -= cost
    _stay_on(state, c)


def _stay_on(state: GameState, c: Character) -> None:
    until = state.until(1)
    for x in state.living_characters():
        if x.fieldwork_leader_id == c.id and x.fieldwork_until is not None:
            x.fieldwork_until = until


def come_home(state: GameState, content: Content, c: Character) -> None:
    """The player ends the stay early: home for the next term."""
    end(state, content, c, "by choice, before the work was done")


# --- effects for events (events.yaml, hook fieldwork) ---------------------------------------------------------


def add_progress(state: GameState, c: Character, share: float) -> None:
    """A find (or a loss) on the way: progress on the problem, as a share of its difficulty."""
    lead = state.characters.get(c.fieldwork_leader_id or "") or c
    p = state.problems.get(lead.fieldwork_problem_id or "")
    if p is None:
        return
    cur = p.progress_true.get(lead.id, 0.0)
    p.progress_true[lead.id] = max(0.0, min(p.difficulty * 0.999, cur + share * p.difficulty))


def _new_question(state: GameState, content: Content, name: str, program_id: str, discipline_id: str,
                  kind: str = "result") -> Problem:
    fd = content.fieldwork
    assert fd is not None
    rng = state.rng
    pb = content.balance.problems
    importance = fd.find_importance * rng.lognormal_noise(pb.minor_importance_sd)
    q = Problem(
        id=state.new_id("p"), program_id=program_id, discipline_id=discipline_id, name=name, type=kind,  # type: ignore[arg-type]
        difficulty=round(rng.uniform(*fd.find_difficulty) * content.balance.research.difficulty_scale, 2),
        importance_true=round(importance, 3),
        importance_estimate=round(importance * rng.lognormal_noise(pb.estimate_noise_sd), 2),
    )
    state.problems[q.id] = q
    return q


def find(state: GameState, content: Content, c: Character, anomaly: bool = False, told: bool = False,
         always: bool = True) -> Problem | None:
    """Travel opens questions beyond the one the traveller went for. The whole party learns of it.

    Either something the place holds (``finds`` in fieldwork.yaml, once a game each), or an open question the
    traveller hadn't met, of the program they came for or to be worked on at that place. When there is nothing left:
    something new in the program (``always``), or nothing. Fields near their own weigh more. ``told``: someone there
    told them. ``anomaly``: new, and at odds with the settled views.
    """
    from .problems import open_problems, program_active

    lead = state.characters.get(c.fieldwork_leader_id or "") or c
    p = state.problems.get(lead.fieldwork_problem_id or "")
    fd = content.fieldwork
    if p is None or p.fieldwork is None or fd is None:
        return None
    year = state.date.year
    place = p.fieldwork["place"]
    where = place_name(content, p)

    def near(discipline_id: str) -> float:
        if discipline_id in state.pending_disciplines:
            return 0.0
        a = max(content.adjacency(d, discipline_id, year) for d in {c.discipline_id, p.discipline_id})
        return a if a >= fd.find_adjacency else 0.0

    known = set(state.problems)
    pool: list[tuple[float, object]] = []
    taken = {q.name for q in state.problems.values()}
    pl = content.fieldwork_places.get(place)
    for x in pl.finds if pl is not None else []:
        d = x.discipline or content.programs[x.program].discipline_ids[0]
        if x.name not in taken and x.years[0] <= year <= x.years[1] and program_active(state, content, x.program) and near(d):
            pool.append((near(d), x))
    if not anomaly:
        for q in open_problems(state):
            here = q.program_id == p.program_id or (q.fieldwork is not None and q.fieldwork["place"] == place)
            if here and not q.minor and not awareness.knows(c, q) and near(q.discipline_id):
                pool.append((near(q.discipline_id), q))
    if pool:
        x = state.rng.weighted_choice([x for _, x in pool], [w for w, _ in pool])
        q = x if isinstance(x, Problem) else _new_question(
            state, content, x.name, x.program, x.discipline or content.programs[x.program].discipline_ids[0], x.type)
    elif not always:
        return None
    else:
        prog = content.programs[p.program_id]
        base = state.rng.choice(fd.find_names).format(place=where)
        name, n = base, 2
        while name in taken:
            name, n = f"{base}, series {n}", n + 1
        q = _new_question(state, content, name, prog.id, p.discipline_id)
    if anomaly:
        q.is_anomaly = True
        q.importance_true = round(q.importance_true * fd.find_anomaly, 3)
        q.importance_estimate = round(q.importance_estimate * fd.find_anomaly, 2)
    how = (f"In {where}, someone who knows the place tells you of a question" if told
           else f"In {where}, something turns up that the settled views don't explain" if anomaly
           else f"In {where}, the work brings to mind a question you hadn't thought of" if q.id in known
           else f"In {where}, you come on a question you hadn't gone looking for")
    for x in [lead, *(m for m in state.living_characters() if m.fieldwork_leader_id == lead.id and m.id != lead.id)]:
        awareness.learn(state, x, q, how)
    return q
