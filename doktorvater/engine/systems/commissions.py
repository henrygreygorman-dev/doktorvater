"""Policy influence: ministerial commissions and advisory posts (12, D6.4).

Political economists are asked onto the commissions of the day (fields.yaml): the customs union, the statistical
bureau, the inquiries into the condition of the workers. A seat pays and brings prestige every year, takes a
share of research months off the top, and is a public stand on the currents the commission touches. The player is
asked; NPCs mostly accept. Seats last a few years or until the commission ends.
"""

from __future__ import annotations

from ..content import CommissionDef, Content
from ..decisions import open_decision, register_resolver
from ..model import Character, DecisionOption, GameState, Position

OFFER = "commission_offer"


def settings(content: Content):  # type: ignore[no-untyped-def]
    return content.fields.commissions


def current(content: Content, c: Character) -> CommissionDef | None:
    if c.commission_id is None:
        return None
    return next((k for k in settings(content).commissions if k.id == c.commission_id), None)


def research_factor(content: Content, c: Character) -> float:
    return 1.0 - settings(content).share if c.commission_id is not None else 1.0


def income(content: Content, c: Character) -> float:
    k = current(content, c)
    return k.money if k is not None else 0.0


def _polity(state: GameState, c: Character) -> str | None:
    u = state.universities.get(c.university_id or "")
    return u.state if u is not None else None


def _eligible(state: GameState, content: Content, k: CommissionDef) -> list[Character]:
    s = settings(content)
    out = []
    for c in state.living_characters():
        if (c.commission_id is None and c.discipline_id in k.disciplines and c.prestige >= s.min_prestige
                and c.position in (Position.ORDINARIUS, Position.EXTRAORDINARIUS)
                and (k.polities is None or _polity(state, c) in k.polities)):
            out.append(c)
    return sorted(out, key=lambda c: (-c.prestige, c.id))


def seat(state: GameState, content: Content, c: Character, k: CommissionDef) -> None:
    c.commission_id = k.id
    c.commission_until = min(k.years[1], state.date.year + k.term_years)
    state.tier_counts["commission_seats"] = state.tier_counts.get("commission_seats", 0) + 1
    state.add_log(f"{c.name} takes a seat on {k.name}.", kind="career", character_ids=[c.id])
    if k.currents:
        from . import currents

        currents.take_stand(state, content, c, {cur: v for cur, v in k.currents.items() if cur in content.currents}, 0.5)


def year_end(state: GameState, content: Content) -> None:
    s = settings(content)
    if not s.commissions:
        return
    year = state.date.year
    rng = state.rng
    sitting: dict[str, int] = {}
    for c in state.living_characters():
        if c.commission_id is None:
            continue
        k = current(content, c)
        if k is None or c.commission_until is None or c.commission_until < year or year > k.years[1]:
            if c.id == state.player_character_id and k is not None:
                state.add_log(f"{c.name}'s seat on {k.name} ends.", kind="career", character_ids=[c.id])
            c.commission_id = c.commission_until = None
            continue
        c.money += k.money
        c.prestige += k.prestige
        sitting[k.id] = sitting.get(k.id, 0) + 1
    if any(d.kind == OFFER for d in state.pending_decisions):
        return
    for k in s.commissions:
        if not (k.years[0] <= year <= k.years[1]):
            continue
        for _ in range(max(0, k.seats - sitting.get(k.id, 0))):
            if not rng.bernoulli(s.offer_chance):
                continue
            cands = _eligible(state, content, k)[:3]
            if not cands:
                break
            c = rng.choice(cands)
            if c.id == state.player_character_id:
                _offer(state, content, c, k)
                return
            if rng.bernoulli(s.npc_accept):
                seat(state, content, c, k)
                sitting[k.id] = sitting.get(k.id, 0) + 1


def _offer(state: GameState, content: Content, c: Character, k: CommissionDef) -> None:
    s = settings(content)
    yrs = min(k.years[1], state.date.year + k.term_years) - state.date.year
    stand = ""
    if k.currents:
        stand = " It is a public stand: " + ", ".join(
            f"{content.currents[cur].name}" for cur in k.currents if cur in content.currents) + "."
    open_decision(
        state, OFFER,
        f"The ministry asks {c.name} to sit on {k.name}: {k.money:,.0f} ℳ and some standing a year for about {yrs} "
        f"years, for {s.share:.0%} of your research months.{stand}",
        [DecisionOption(id="accept", label="Accept the seat"), DecisionOption(id="decline", label="Decline")],
        character_id=c.id, payload={"commission_id": k.id},
    )


@register_resolver(OFFER)
def _resolve(state: GameState, content: Content, d, option_id: str) -> None:  # type: ignore[no-untyped-def]
    c = state.player
    k = next((x for x in settings(content).commissions if x.id == d.payload.get("commission_id")), None)
    if option_id == "accept" and k is not None and c.alive and c.commission_id is None:
        seat(state, content, c, k)
