"""Fieldwork and archives (10, M11.3).

Some problems can only be worked on in the field (``fieldwork`` in programs.yaml): an archive trip in the
vacation, a year in Italy or Greece, an expedition of years. Setting out:

- costs money, and a professor needs leave: favor with the ministry, or it costs Respectability;
- takes the character away for the whole period: all research goes to that problem, no lectures, no offices,
  no advising, no lobbying, and letters count for less (budget.compute_budget, appointments._stake);
- students can go along as hands (large affinity gains, training, real risk);
- where the place has local scholars, one may join the work: a character with their own stats, research and
  credit; the split is the player's choice at publication, and posterity sees it.

The player stays as long as they like: until the work is done (or someone else answers the question), until
the money runs out (each term in the field costs the trip's cost spread over its usual length), or until they
choose to come home. Lecture fees stop while away; the salary goes on. NPCs go for the usual length.

Every term away brings Erudition, a chance of illness or worse, a chance of a new question found on the way,
and for the player and the lineage a chance of an event (events.yaml, hook ``fieldwork``, filtered by kind and
place). Explorers come home with Respectability. Officers and craftsmen have perks (fieldwork.yaml).
"""

from __future__ import annotations

from ..content import Content, FieldKind, UniversityDef
from ..model import Character, EventHook, GameState, Position, Problem, Trip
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
    else:
        year, term = divmod(c.fieldwork_until, 3)
        out += " Until " + ("the winter term", "the summer term", "the vacation")[term] + f" of {year}."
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
    need = term_cost(p) if c.id == state.player_character_id else float(fw.get("cost", 0.0))
    if c.money < need:
        return f"it costs {need:.0f} marks" + (" a term" if c.id == state.player_character_id else "")
    return None


def party_candidates(state: GameState, c: Character) -> list[Character]:
    """Students who could go along: their own doctoral students, at home."""
    now = state.date.index
    return [s for s in state.students_index().get(c.id, []) if s.alive and not in_field(s, now)]


def start(state: GameState, content: Content, c: Character, p: Problem, party: list[Character] | None = None) -> None:
    fw = p.fieldwork
    fd = content.fieldwork
    assert fw is not None and fd is not None
    now = state.work_index  # the first term away
    player = c.id == state.player_character_id
    terms = 1 if player else int(fw["terms"])  # the player pays a term at a time, and stays while they can
    cost = term_cost(p) if player else float(fw.get("cost", 0.0))
    cost *= 1.0 - _patron_share(state, content, c)  # D2.4: a patron pays part of it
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
    _set_away(c, p.id, now + terms - 1, c.id)
    members = []
    for s in party or []:
        if s.alive and not in_field(s, now):
            _set_away(s, p.id, now + terms - 1, c.id)
            collaboration.join(state, s, c)
            members.append(s.name)
    kind = kind_of(content, p)
    pl = content.fieldwork_places.get(fw["place"])
    local = None
    if pl is not None and pl.local_origin is not None and state.rng.bernoulli(kind.local_collaborator_chance):
        local = _local_scholar(state, content, c, p, pl)
        _set_away(local, p.id, now + terms - 1, c.id)
        collaboration.join(state, local, c)
    if p.fieldwork["kind"] in ROUGH:  # D5.4: a record of the trip
        state.trips.append(Trip(lead_id=c.id, kind=p.fieldwork["kind"], start=now, prestige_before=round(c.prestige, 2),
                                fit=round(fit(content, c), 3)))
    with_ = f", with {', '.join(members)}" if members else ""
    span = "" if player else " for the vacation" if terms == 1 else f" for {terms} terms"
    text = f"{c.name} sets out for {where}{span}{with_}, to work on {p.name}. {how}".strip()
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


def term_update(state: GameState, content: Content) -> None:
    """The term in the field: what it teaches, what it costs, what turns up; home when the time is up."""
    if content.fieldwork is None:
        return
    now = state.date.index
    away = [c for c in state.living_characters() if c.fieldwork_until is not None]
    if not away:
        return
    from .appointments import _lineage_ids
    from .problems import generate_minor_problem
    from . import lifecycle, stress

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
            if kind.find_chance and rng.bernoulli(min(0.95, kind.find_chance * perk(content, c, "find"))):
                prog = content.programs[p.program_id]
                q = generate_minor_problem(state, content, prog, p.discipline_id)
                awareness.learn(state, c, q, how=f"found in {place_name(content, p)}")
                if t is not None:
                    t.finds += 1
            if kind.windfall_chance and rng.bernoulli(min(0.9, kind.windfall_chance * perk(content, c, "windfall"))):
                add_progress(state, c, kind.windfall_share)  # D5.4: a stroke of luck
                c.prestige = round(c.prestige + kind.windfall_prestige, 2)
                c.stats_true.set("inspiration", min(20.0, c.stats_true.inspiration + 0.5))
                if t is not None:
                    t.windfalls += 1
                if c.id == state.player_character_id:
                    from .research import _notice

                    _notice(state, f"In {place_name(content, p)}, luck: the work on “{p.name}” leaps ahead, and the "
                                   f"letters home are read aloud in the faculty.")
            if (c.id == state.player_character_id or c.id in lineage) and rng.bernoulli(kind.event_chance):
                state.event_hooks.append(EventHook(
                    kind="fieldwork", roles={"traveller": c.id},
                    data={"kind": p.fieldwork["kind"], "place": p.fieldwork["place"],
                          "place_name": place_name(content, p), "problem": p.name},
                ))
            if p.closed:  # done, by them or by someone else
                done = p.finding_id is not None and any(
                    a.character_id == c.id for a in state.findings[p.finding_id].authors)
                end(state, content, c, "the work is done" if done else "someone else has answered the question")
            elif c.fieldwork_until is not None and now >= c.fieldwork_until:
                if c.id == state.player_character_id:
                    _another_term(state, content, c, p)
                else:
                    end(state, content, c, None)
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


def _another_term(state: GameState, content: Content, c: Character, p: Problem) -> None:
    """The player's party stays a term more if the money is there; otherwise home."""
    cost = term_cost(p) * (1.0 - _patron_share(state, content, c))
    if c.money < cost:
        end(state, content, c, "the money has run out")
        return
    c.money -= cost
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


def find(state: GameState, content: Content, c: Character, anomaly: bool = False) -> None:
    """Something on the way that raises a new question in the program."""
    from .problems import generate_minor_problem

    p = state.problems.get(c.fieldwork_problem_id or "")
    if p is None:
        return
    q = generate_minor_problem(state, content, content.programs[p.program_id], p.discipline_id)
    if anomaly:
        q.is_anomaly = True
        q.importance_true = round(q.importance_true * 3.0, 3)
        q.importance_estimate = round(q.importance_estimate * 3.0, 2)
    awareness.learn(state, c, q, how=f"found in {place_name(content, p)}")
