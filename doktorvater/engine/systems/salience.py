"""The salience gate (12, D1.5): the root fix for prompt fatigue.

Every choice that would reach the player gets a salience score: how close the people in it are to them (their own
students, people they played, their line, friends and rivals, colleagues), whether it is at their university or in
their field, and how hot the currents it touches are and how strongly the player stands on them. At most
``state.prompt_cap`` such choices a term reach the player (2..5, "ask me less / more"); choices that are the player's
own doing (their work, their students, their heir, a shattering screen, a notice) are not gated, but take up room.

What doesn't get through is settled the way the character's temperament would settle it (an event), or by staying
out of it (a vacancy, a call, a request), and listed in one line of the chronicle. A few kinds can wait: they are
held over to the next term once, then settled. Phase 0.1's rule about vacancies (only those where someone who
matters has a real chance are put to the player at all) is the first test; this gate is the second.
"""

from __future__ import annotations

from ..content import Content
from ..decisions import resolver_for
from ..model import Decision, GameState, Position
from . import currents
from .relationships import friendship

# Not gated: the player's own doing, or a screen that is the event.
EXEMPT = frozenset({
    "notice", "shattering", "choose_problem", "publish_or_hold", "found_error", "recruit", "succession", "credit_split",
    "career_choice", "hinge_student", "editor_offer", "paradigm_stance", "discipline_move", "contract_offer",
    "prize_judge", "reading", "attacked", "letter_received",  # D3: your own work and readings
    "cadet_split",  # D4: your own school
})
CAN_WAIT = frozenset({"event", "collab_invite", "npc_request"})  # held over a term once
BASE = {"event": 2.0, "appointment": 1.0, "call": 3.5, "collab_invite": 1.5, "npc_request": 1.5,
        "editor_desk": 0.8, "academy_vote": 1.0, "nobel_nominate": 1.2}
DEFAULTS = {"appointment": "__stay_out__", "call": "decline", "collab_invite": "decline", "npc_request": "decline",
            "editor_desk": "accept", "academy_vote": "__abstain__", "nobel_nominate": "__abstain__"}
OWN_HOOKS = frozenset({"fieldwork", "interaction", "episode", "encounter", "dyad", "chain"})  # D5: your students, your chains  # events that follow from the player's own doing


def gated(content: Content, d: Decision) -> bool:
    if d.kind in EXEMPT:
        return False
    if d.kind == "event":
        ev = content.events.get(d.payload.get("event_id", ""))
        if ev is None:
            return False
        if ev.gate is not None:
            return ev.gate
        return ev.trigger.hook not in OWN_HOOKS
    return True


def _counts(d: Decision) -> bool:
    """A real choice (two or more options), for the cap."""
    return d.kind not in ("notice", "shattering") and sum(o.enabled for o in d.options) > 1


def _ids_in(state: GameState, x: object, out: set[str]) -> None:
    if isinstance(x, str):
        if x in state.characters:
            out.add(x)
    elif isinstance(x, dict):
        for v in x.values():
            _ids_in(state, v, out)
    elif isinstance(x, (list, tuple)):
        for v in x:
            _ids_in(state, v, out)


def involved(state: GameState, d: Decision) -> list[str]:
    """The people a choice is about (the player aside)."""
    ids: set[str] = set()
    _ids_in(state, d.payload, ids)
    vid = d.payload.get("vacancy_id") or d.payload.get("data", {}).get("vacancy_id")
    vac = next((v for v in state.vacancies if v.id == vid), None) if vid else None
    if vac is not None:
        ids.update(vac.candidate_ids)
    for o in d.options:  # e.g. name:<candidate>, an academy's candidates
        _ids_in(state, o.id.split(":", 1)[-1], ids)
    ids.discard(state.player_character_id)
    return sorted(ids)


def closeness(state: GameState, content: Content, cid: str) -> float:
    """How much someone matters to the player: 3 their own, 2 their line or a friend or rival, 1 a colleague."""
    p = state.player
    c = state.characters.get(cid)
    if c is None or not p.alive:
        return 0.0
    if p.id in c.advisor_ids or c.months_advised_by_player > 0 or cid in state.player_history:
        return 3.0
    rb = content.balance.relationships
    f = friendship(state, p.id, cid)
    if f >= rb.friend_threshold or f <= rb.rival_threshold:
        return 2.0
    if any(a in c.advisor_ids for a in [p.id, *[s.id for s in state.students_index().get(p.id, [])]]):
        return 2.0
    lineage = state.term_cached(("salience_lineage", len(state.characters)), lambda: _near_line(state))
    if cid in lineage:
        return 2.0
    if p.university_id is not None and c.university_id == p.university_id and c.position != Position.NONE:
        return 1.0
    if c.discipline_id == p.discipline_id:
        return 0.5
    return 0.0


def _near_line(state: GameState) -> set[str]:
    """D4.5: the player's school, students and teacher; before schools exist, students and grand-students and
    their teacher's other students (two steps)."""
    if state.school_units:
        from .schools import stake_ids

        return stake_ids(state) - {state.player_character_id}
    p = state.player
    kids = state.children_index()
    near = set(kids.get(p.id, []))
    for k in list(near):
        near.update(kids.get(k, []))
    for a in p.advisor_ids:
        near.update(kids.get(a, []))
        near.add(a)
    near.discard(p.id)
    return near


def salience(state: GameState, content: Content, d: Decision) -> float:
    p = state.player
    s = BASE.get(d.kind, 1.0)
    if d.kind == "call":
        from .appointments import lesser_call

        vac = next((v for v in state.vacancies if v.id == d.payload.get("vacancy_id")), None)
        if vac is not None and lesser_call(state, p, vac):
            s = 0.5
    near = sorted((closeness(state, content, i) for i in involved(state, d)), reverse=True)
    if near:
        s += near[0] + min(1.0, 0.25 * sum(near[1:]))
    vid = d.payload.get("vacancy_id") or d.payload.get("data", {}).get("vacancy_id")
    vac = next((v for v in state.vacancies if v.id == vid), None) if vid else None
    if vac is not None:
        s += (1.0 if vac.university_id == p.university_id else 0.0) + (1.0 if vac.discipline_id == p.discipline_id else 0.0)
    if d.kind == "event":
        ev = content.events.get(d.payload.get("event_id", ""))
        if ev is not None and ev.currents:
            s += min(2.0, 2.0 * sum(currents.heat(state, content, c) * abs(currents.position(content, p, c))
                                    for c in ev.currents))
    if d.payload.get("held_over"):
        s += 0.5
    return round(s, 3)


def default_option(d: Decision) -> str | None:
    enabled = [o.id for o in d.options if o.enabled]
    want = DEFAULTS.get(d.kind) or d.payload.get("npc_choice")
    if want in enabled:
        return want  # type: ignore[return-value]
    return enabled[0] if enabled else None


def _still_open(state: GameState, content: Content, d: Decision) -> bool:
    """A choice held over a term comes back only if it still makes sense (its people alive, its conditions met,
    the same player to answer it)."""
    if d.kind == "event":
        from .events import still_open

        return still_open(state, content, d)
    roles = d.payload.get("roles", {})
    return d.character_id in (None, state.player_character_id) and all(
        state.characters[x].alive for x in roles.values() if x in state.characters)


def settle(state: GameState, content: Content, d: Decision) -> str | None:
    """Settle a choice without the player. Returns a line for the digest (or None)."""
    if d.kind == "appointment":
        vac = next((v for v in state.vacancies if v.id == d.payload.get("vacancy_id")), None)
        if vac is not None:
            vac.prompted = False  # its outcome goes in the appointments digest
        return None
    oid = default_option(d)
    if oid is None:
        return None
    label = next(o.label for o in d.options if o.id == oid)
    resolver_for(d.kind)(state, content, d, oid)
    title = d.payload.get("title") or d.kind.replace("_", " ")
    return f"{title} ({label.split(' (')[0].rstrip('.')})"


def gate(state: GameState, content: Content) -> None:
    """Keep the most salient choices for the player; hold over or settle the rest (end of every term)."""
    p = state.player
    held, state.deferred_decisions = state.deferred_decisions, []
    if not p.alive:
        return
    pending = state.pending_decisions
    gated_now = [d for d in pending if gated(content, d)]
    back = [d for d in held if _still_open(state, content, d)]
    for d in back:
        d.payload["held_over"] = True
    candidates = gated_now + back
    if not candidates:
        return
    exempt = sum(1 for d in pending if not gated(content, d) and _counts(d))
    slots = max(1, max(2, min(5, state.prompt_cap)) - exempt)
    ranked = sorted(candidates, key=lambda d: (-salience(state, content, d), d.id))
    keep, drop = ranked[:slots], ranked[slots:]
    keep_ids = {d.id for d in keep}
    state.pending_decisions = [d for d in pending if d.id in keep_ids or not gated(content, d)]
    state.pending_decisions += [d for d in back if d.id in keep_ids]
    lines: list[str] = []
    for d in drop:
        if d.kind in CAN_WAIT and not d.payload.get("held_over") and _waitable(d):
            state.deferred_decisions.append(d)
            continue
        line = settle(state, content, d)
        if line:
            lines.append(line)
    if lines:
        state.add_log("Settled without you this term: " + "; ".join(lines) + ".", kind="digest",
                      character_ids=[p.id])


def _waitable(d: Decision) -> bool:
    data = d.payload.get("data", {})
    return not (data.get("vacancy_id") or d.payload.get("vacancy_id"))
