"""Appointments: the faculty fills empty chairs; you can lobby, not appoint (05, 08).

When a chair is empty at the end of a term, a vacancy opens with a list of
candidates: Privatdozenten and Extraordinarii in the discipline, sitting
professors at clearly weaker universities (poaching), and an outside name.
If the player has a stake (their university, their lineage, themselves), they
can lobby with favor, influence or their own prestige. Next term the faculty
scores the candidates:

    score = prestige + 0.5 x Respectability
          + friendships with the faculty (the professors of that university)
          + recommendations (the faculty's friendships with the candidate's advisors)
          + lobbying (the player's, and NPC advisors spending their favor)
          + noise

The best candidate is called. A sitting professor may decline; the player is
asked. A move leaves a chair empty behind it, so calls can chain.
"""

from __future__ import annotations

from ..characters import generate_character
from ..content import Content
from ..decisions import open_decision, register_resolver
from ..model import Character, DecisionOption, GameState, Position, Vacancy
from .lineage import current_students, descendants
from .relationships import friendship
from .research import _notice

APPOINTMENT = "appointment"
CALL = "call"
STAY_OUT = "__stay_out__"
ACCEPT = "accept"
DECLINE = "decline"

RANK_POSITION = {"ordinarius": Position.ORDINARIUS, "extraordinarius": Position.EXTRAORDINARIUS}


# --- who can be considered ------------------------------------------------------------


def _eligible(state: GameState, content: Content, c: Character, vac: Vacancy) -> bool:
    ab = content.balance.appointments
    if not c.alive or c.discipline_id != vac.discipline_id or c.id in vac.declined_ids:
        return False
    if c.age(state.date.year) > ab.max_candidate_age:
        return False
    if c.position == Position.PRIVATDOZENT:
        return True
    if c.position == Position.NONE:
        # Outside the universities: only the player's character (a lost student who has come back).
        return c.id == state.player_character_id and c.doctorate_term is not None
    if vac.rank == "extraordinarius":
        return False
    if c.position == Position.EXTRAORDINARIUS:
        return True
    if c.position == Position.ORDINARIUS and c.university_id not in (None, vac.university_id):
        target = state.universities[vac.university_id].prestige_by_discipline.get(vac.discipline_id, 0.0)
        current = state.universities[c.university_id].prestige_by_discipline.get(vac.discipline_id, 0.0)
        return target >= ab.poach_prestige_ratio * max(current, 1.0)
    return False


def _lineage_ids(state: GameState) -> set[str]:
    return {e.character_id for e in descendants(state, state.lineage_root_id)}


def candidates_for(state: GameState, content: Content, vac: Vacancy) -> list[str]:
    ab = content.balance.appointments
    pool = [c for c in state.living_characters() if _eligible(state, content, c, vac)]
    lineage = _lineage_ids(state)
    must = {c.id for c in pool if c.university_id == vac.university_id or c.id in lineage}
    others = sorted(
        (c for c in pool if c.id not in must),
        key=lambda c: (-(c.prestige + ab.respectability_weight * c.stats_true.respectability), c.id),
    )
    return sorted(must) + [c.id for c in others[: ab.max_outside_candidates]]


def faculty_of(state: GameState, university_id: str) -> list[Character]:
    return [
        c for c in state.living_characters()
        if c.university_id == university_id and c.position == Position.ORDINARIUS
    ]


def visible_standing(state: GameState, content: Content, vac: Vacancy, c: Character) -> float:
    """What a well-informed observer could estimate: everything but NPC lobbying and noise."""
    ab = content.balance.appointments
    faculty = [f for f in faculty_of(state, vac.university_id) if f.id != c.id]
    score = c.prestige + ab.respectability_weight * c.stats_true.respectability
    score += ab.faculty_friendship_weight * sum(friendship(state, f.id, c.id) for f in faculty)
    for aid in c.advisor_ids:
        adv = state.characters.get(aid)
        if adv is not None and adv.alive:
            score += ab.recommendation_weight * sum(friendship(state, f.id, aid) for f in faculty if f.id != aid)
    return score + vac.lobby.get(c.id, 0.0)


# --- opening vacancies -----------------------------------------------------------------------


def open_vacancies(state: GameState, content: Content) -> None:
    open_keys = {(v.university_id, v.chair_index) for v in state.vacancies}
    for uid in sorted(state.universities):
        uni = state.universities[uid]
        for i, chair in enumerate(uni.chairs):
            if chair.holder_id is not None or (uid, i) in open_keys:
                continue
            vac = Vacancy(
                id=state.new_id("v"), university_id=uid, chair_index=i, discipline_id=chair.discipline_id,
                rank=chair.rank, opened_term=state.date.index, candidate_ids=[],
            )
            vac.candidate_ids = candidates_for(state, content, vac)
            state.vacancies.append(vac)
            _maybe_open_lobbying(state, content, vac)


def _stake(state: GameState, vac: Vacancy) -> bool:
    p = state.player
    if not p.alive:
        return False
    if p.university_id == vac.university_id and p.position in (Position.ORDINARIUS, Position.EXTRAORDINARIUS):
        return True
    lineage = _lineage_ids(state)
    return any(cid in lineage or cid == p.id for cid in vac.candidate_ids)


def chair_title(content: Content, state: GameState, vac: Vacancy) -> str:
    rank = "chair" if vac.rank == "ordinarius" else "extraordinary professorship"
    return f"the {rank} of {content.disciplines[vac.discipline_id].name} at {state.universities[vac.university_id].name}"


def _upper_first(s: str) -> str:
    return s[:1].upper() + s[1:]


def _maybe_open_lobbying(state: GameState, content: Content, vac: Vacancy) -> None:
    if not _stake(state, vac) or not vac.candidate_ids:
        return
    ab = content.balance.appointments
    p = state.player
    lineage = _lineage_ids(state)
    cands = sorted(
        (state.characters[cid] for cid in vac.candidate_ids),
        key=lambda c: -visible_standing(state, content, vac, c),
    )
    can_spend = p.favor + p.influence >= 0.5
    mana_bonus = p.favor * ab.lobby_favor_weight + p.influence * ab.lobby_influence_weight
    options: list[DecisionOption] = [DecisionOption(id=STAY_OUT, label="Stay out of it")]
    for c in cands:
        where = state.universities[c.university_id].name if c.university_id else "outside the universities"
        mark = " (you)" if c.id == p.id else " (your lineage)" if c.id in lineage else ""
        f = friendship(state, p.id, c.id)
        desc = (f"{c.name}{mark}, {c.age(state.date.year)}, {c.position.value} at {where}, prestige {c.prestige:.0f}, "
                f"standing ≈ {visible_standing(state, content, vac, c):.0f}"
                + (f", your friendship {f:+.0f}" if c.id != p.id and f else ""))
        options.append(DecisionOption(
            id=f"favor:{c.id}",
            label=f"Back {desc}: spend your favor ({p.favor:.1f}) and influence ({p.influence:.1f}), ≈ +{mana_bonus:.0f} standing",
            enabled=can_spend,
            locked_reason=None if can_spend else "you have no favor or influence to spend",
        ))
        if c.id in lineage or c.id == p.id:
            cost = p.prestige * ab.lobby_prestige_share
            options.append(DecisionOption(
                id=f"name:{c.id}",
                label=f"Put your name behind {c.name}: spend {cost:.0f} prestige as well, ≈ +{mana_bonus + cost * ab.lobby_prestige_weight:.0f} standing",
                enabled=p.prestige > 1,
                locked_reason=None if p.prestige > 1 else "you have no name to lend",
            ))
    faculty = faculty_of(state, vac.university_id)
    open_decision(
        state, APPOINTMENT,
        f"{_upper_first(chair_title(content, state, vac))} is vacant. Its {len(faculty)} professors will decide next term, "
        f"by reputation, Respectability, their friendships with the candidates and with the candidates' teachers, "
        f"and whatever lobbying they hear. Standing is your estimate, before others lobby.",
        options, character_id=p.id, payload={"vacancy_id": vac.id},
    )


@register_resolver(APPOINTMENT)
def _resolve_lobbying(state: GameState, content: Content, d, option_id: str) -> None:
    if option_id == STAY_OUT:
        return
    vac = next((v for v in state.vacancies if v.id == d.payload["vacancy_id"]), None)
    if vac is None:
        return
    ab = content.balance.appointments
    p = state.player
    how, cid = option_id.split(":", 1)
    bonus = p.favor * ab.lobby_favor_weight + p.influence * ab.lobby_influence_weight
    p.favor, p.influence = 0.0, 0.0
    if how == "name":
        spent = p.prestige * ab.lobby_prestige_share
        p.prestige -= spent
        bonus += spent * ab.lobby_prestige_weight
    vac.lobby[cid] = round(vac.lobby.get(cid, 0.0) + bonus, 3)
    state.add_log(f"{p.name} lobbies for {state.characters[cid].name} for {chair_title(content, state, vac)}.",
                  kind="lobbying", character_ids=[p.id, cid])


# --- deciding -----------------------------------------------------------------------------------


def _outsider(state: GameState, content: Content, vac: Vacancy) -> Character:
    """A name from outside the five universities: Vienna, Zurich, Dorpat, a Gymnasium in Pomerania."""
    nb = content.balance.npc
    rng = state.rng
    c = generate_character(
        state, content,
        university=content.universities[vac.university_id],
        discipline_id=vac.discipline_id,
        position=Position.NONE,
        birth_year=state.date.year - rng.randint(nb.replacement_age_min, nb.replacement_age_max),
    )
    c.prestige = round(rng.uniform(5.0, 40.0), 1)
    c.university_id = None
    state.characters[c.id] = c
    return c


def resolve_vacancies(state: GameState, content: Content) -> None:
    ab = content.balance.appointments
    rng = state.rng
    now = state.date.index
    for vac in list(state.vacancies):
        if vac.opened_term >= now or vac not in state.vacancies:
            continue
        if any(d.kind == CALL and d.payload.get("vacancy_id") == vac.id for d in state.pending_decisions):
            continue  # waiting for the player's answer
        uni = state.universities[vac.university_id]
        if uni.chairs[vac.chair_index].holder_id is not None:
            state.vacancies.remove(vac)
            continue
        cands = [state.characters[c] for c in vac.candidate_ids if c in state.characters]
        cands = [c for c in cands if _eligible(state, content, c, vac)]
        outsider = _outsider(state, content, vac)
        cands.append(outsider)

        # NPC teachers spend favor on their students' behalf.
        lobby = dict(vac.lobby)
        for c in cands:
            for aid in sorted(c.advisor_ids):
                adv = state.characters.get(aid)
                if adv is None or not adv.alive or adv.id == state.player_character_id or adv.favor <= 0:
                    continue
                spent = adv.favor * ab.npc_lobby_share
                adv.favor -= spent
                lobby[c.id] = lobby.get(c.id, 0.0) + spent * ab.lobby_favor_weight

        scored = []
        for c in cands:
            s = visible_standing(state, content, vac, c) - vac.lobby.get(c.id, 0.0) + lobby.get(c.id, 0.0)
            scored.append((s + rng.normal(0.0, ab.score_noise), c.id))
        scored.sort(key=lambda x: (-x[0], x[1]))

        appointed: Character | None = None
        for _, cid in scored:
            c = state.characters[cid]
            moving = c.university_id is not None and c.university_id != vac.university_id
            holds_chair = c.position in (Position.ORDINARIUS, Position.EXTRAORDINARIUS)
            if c.id == state.player_character_id and moving and holds_chair:
                _offer_call(state, content, vac)
                break
            if c.id != state.player_character_id and moving and holds_chair:
                if not rng.bernoulli(ab.npc_accept_call_chance):
                    vac.declined_ids.append(c.id)
                    state.add_log(f"{c.name} declines a call to {chair_title(content, state, vac)}.",
                                  kind="appointment", character_ids=[c.id])
                    continue
            appointed = c
            break
        if appointed is not None:
            appoint(state, content, appointed, vac)
        if outsider is not appointed:
            del state.characters[outsider.id]


def _offer_call(state: GameState, content: Content, vac: Vacancy) -> None:
    p = state.player
    here = state.universities[p.university_id].name
    there = state.universities[vac.university_id]
    open_decision(
        state, CALL,
        f"You are called to {chair_title(content, state, vac)} (its prestige in the field: "
        f"{there.prestige_by_discipline.get(vac.discipline_id, 0):.0f}; {here}'s: "
        f"{state.universities[p.university_id].prestige_by_discipline.get(p.discipline_id, 0):.0f}). "
        f"Your reputation travels with you; your equipment and library don't, and only students loyal to you will follow. "
        f"Declining lets {here} keep you, with something to show for it.",
        [DecisionOption(id=ACCEPT, label=f"Accept the call to {there.name}"),
         DecisionOption(id=DECLINE, label=f"Decline and stay at {here}")],
        character_id=p.id, payload={"vacancy_id": vac.id},
    )


@register_resolver(CALL)
def _resolve_call(state: GameState, content: Content, d, option_id: str) -> None:
    vac = next((v for v in state.vacancies if v.id == d.payload["vacancy_id"]), None)
    if vac is None:
        return
    p = state.player
    if option_id == ACCEPT:
        appoint(state, content, p, vac)
        return
    ab = content.balance.appointments
    vac.declined_ids.append(p.id)
    p.prestige += ab.decline_call_prestige
    p.influence += ab.decline_call_influence
    state.add_log(f"{p.name} declines the call to {chair_title(content, state, vac)}; "
                  f"{state.universities[p.university_id].name} keeps them.", kind="appointment", character_ids=[p.id])


def appoint(state: GameState, content: Content, c: Character, vac: Vacancy) -> None:
    ab = content.balance.appointments
    new = state.universities[vac.university_id]
    old_id = c.university_id
    called_from = ""
    for uid in sorted(state.universities):  # leave any chair held now; it becomes a vacancy at term end
        for chair in state.universities[uid].chairs:
            if chair.holder_id == c.id:
                chair.holder_id = None
    if old_id is None and c.id != state.player_character_id:
        called_from = " (from outside)"
    if old_id is not None and old_id != new.id:
        old = state.universities[old_id]
        called_from = f" (called from {old.name})"
        d = vac.discipline_id
        share = min(old.prestige_by_discipline.get(d, 0.0) * ab.move_prestige_share, c.prestige * ab.move_prestige_cap)
        old.prestige_by_discipline[d] = round(old.prestige_by_discipline.get(d, 0.0) - share, 3)
        new.prestige_by_discipline[d] = round(new.prestige_by_discipline.get(d, 0.0) + share, 3)
        for s in current_students(state, c.id):
            if s.affinity_to_advisor >= ab.students_follow_affinity:
                s.university_id = new.id
    c.university_id = new.id
    c.position = RANK_POSITION[vac.rank]
    c.left_academia_term = None
    if not c.allocation:
        c.allocation = dict(content.balance.default_allocation)
    new.chairs[vac.chair_index].holder_id = c.id
    if vac in state.vacancies:
        state.vacancies.remove(vac)
    state.add_log(f"{c.name} is appointed to {chair_title(content, state, vac)}{called_from}.",
                  kind="appointment", character_ids=[c.id])
    if c.id == state.player_character_id:
        _notice(state, f"You are appointed to {chair_title(content, state, vac)}{called_from}.")
    elif c.id in _lineage_ids(state) and state.player.alive:
        _notice(state, f"{c.name}, of your lineage, is appointed to {chair_title(content, state, vac)}{called_from}.")
