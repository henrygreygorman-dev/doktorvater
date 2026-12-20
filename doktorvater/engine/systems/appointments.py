"""Appointments: the faculty fills empty chairs; you can lobby, not appoint (05, 08).

When a chair is empty at the end of a term, a vacancy opens with a list of
candidates: Privatdozenten and Extraordinarii in the discipline, sitting
professors at clearly weaker universities (poaching), and an outside name.
If the vacancy touches the player (their own chair's field at their
university, themselves, someone close to them, a friend or a rival; 10,
Phase 0.1), they can lobby with favor, influence or their own prestige. The
others go into a one-line digest in the log each term. Next term the faculty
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
from ..model import AppointmentRecord, Character, DecisionOption, EventHook, GameState, Position, Vacancy
from . import awareness, places, rules, stress
from .careers import called_back
from .lineage import current_students, descendants
from .relationships import close_to_player, friendship, matters_to_player
from .research import _notice

APPOINTMENT = "appointment"
CALL = "call"
STAY_OUT = "__stay_out__"
ACCEPT = "accept"
DECLINE = "decline"

RANK_POSITION = {"ordinarius": Position.ORDINARIUS, "extraordinarius": Position.EXTRAORDINARIUS}


# --- who can be considered ------------------------------------------------------------


def barred(state: GameState, content: Content, c: Character, vac: Vacancy):
    """The rule barring this candidate from this post, unless the ministry has made an exception."""
    if c.id in vac.waivers:
        return None
    return rules.blocking_rule(state, content, c, "posts", vac.university_id)


def work_by_discipline(state: GameState) -> dict[str, dict[str, float]]:
    """Each author's credited published work, by the discipline of the problems it answered (read-only; cached)."""
    def build() -> dict[str, dict[str, float]]:
        out: dict[str, dict[str, float]] = {}
        for f in state.findings.values():
            if f.published and not f.refuted:
                d = state.problems[f.problem_id].discipline_id
                for a in f.authors:
                    w = out.setdefault(a.character_id, {})
                    w[d] = w.get(d, 0.0) + a.credit_share
        return out

    from ..model import EPOCH

    return state.term_cached(("work", len(state.findings), EPOCH["work"], id(state.findings)), build)  # type: ignore[no-any-return]


def fit(state: GameState, content: Content, c: Character, discipline_id: str,
        work: dict[str, dict[str, float]] | None = None) -> float:
    """How well a scholar fits a chair (04 "Disciplines are porous").

    1 in their own field; otherwise the larger of how close the fields are this
    year and how much of their published work lies in the chair's field: a
    mathematician whose dissertation was celestial mechanics can be called to physics.
    """
    if c.discipline_id == discipline_id:
        return 1.0
    adj = content.adjacency(c.discipline_id, discipline_id, state.date.year)
    if work is None:
        work = {c.id: work_by_discipline(state).get(c.id, {})}
    mine = work.get(c.id, {})
    total = sum(mine.values())
    return max(adj, mine.get(discipline_id, 0.0) / total if total > 0 else 0.0)


def _eligible(state: GameState, content: Content, c: Character, vac: Vacancy, *, check_rules: bool = True,
              work: dict[str, dict[str, float]] | None = None) -> bool:
    ab = content.balance.appointments
    if not c.alive or c.id in vac.declined_ids or c.position in (Position.STUDENT, Position.EMERITUS):
        return False
    if c.id in state.declined_posts and post_key(vac) in state.declined_posts[c.id]:
        return False  # they turned this department down for this post once: it won't ask again
    if c.age(state.date.year) > ab.max_candidate_age:  # (cheap tests first; all are pure)
        return False
    if c.discipline_id != vac.discipline_id and content.adjacency(c.discipline_id, vac.discipline_id, state.date.year) < ab.min_fit \
            and fit(state, content, c, vac.discipline_id, work) < ab.min_fit:  # (fit is the larger of adjacency and work)
        return False
    if check_rules and barred(state, content, c, vac) is not None:
        return False
    if not places.can_teach_at(state, content, c, vac.university_id):
        return False  # D7.4: they cannot lecture in its language
    if c.position == Position.PRIVATDOZENT:
        return True
    if c.position == Position.NONE:
        # Outside the universities: the player's character (a lost student who has come back), and doctors of
        # the lineage who were never let in (women who could not habilitate).
        if c.doctorate_term is None:
            return False
        return (c.id == state.player_character_id or called_back(state, content, c)
                or (c.left_academia_term is None and c.id in _lineage_ids(state)))
    if vac.rank == "extraordinarius":
        return False
    if c.position == Position.EXTRAORDINARIUS:
        return True  # a full chair is a promotion, wherever it is
    if c.position == Position.ORDINARIUS and c.university_id not in (None, vac.university_id):
        # A full professor leaves a chair only for a better one, or for a reason the game knows of.
        return better_post(state, content, c, vac) or reason_to_leave(state, content, c, vac) is not None
    return False


RANK_ORDER = {Position.EXTRAORDINARIUS: 1, Position.ORDINARIUS: 2}


def _with_rival_colleague(state: GameState, content: Content) -> set[str]:
    """Full professors with a rival among the full professors of their own university (cached for the term)."""
    def build() -> set[str]:
        rb = content.balance.relationships
        out: set[str] = set()
        for uid in sorted(state.universities):
            fac = faculty_of(state, uid)
            for i, a in enumerate(fac):
                for b in fac[i + 1:]:
                    if friendship(state, a.id, b.id) <= rb.rival_threshold:
                        out.update((a.id, b.id))
        return out

    return state.term_cached(("rival_colleague",), build)  # type: ignore[no-any-return]


def held_standing(state: GameState, c: Character) -> float:
    """The standing of the department ``c`` holds a post in: their own field, where they are."""
    u = state.universities.get(c.university_id or "")
    return u.prestige_by_discipline.get(c.discipline_id, 0.0) if u is not None else 0.0


def post_value(state: GameState, vac: Vacancy) -> tuple[int, float]:
    """How good a post is: its rank first, then the department's standing in its field."""
    u = state.universities[vac.university_id]
    return (2 if vac.rank == "ordinarius" else 1, u.prestige_by_discipline.get(vac.discipline_id, 0.0))


def better_post(state: GameState, content: Content, c: Character, vac: Vacancy) -> bool:
    """Whether the post is a step up from the one ``c`` holds: a higher rank, or the same rank in a clearly
    stronger department (``poach_prestige_ratio``). The post held is judged in their own field, so a physicist at
    the best physics department is not lured away by a weak chemistry chair at a place whose chemistry is weaker
    still."""
    now = RANK_ORDER.get(c.position, 0)
    rank, there = post_value(state, vac)
    if rank != now:
        return rank > now
    return there >= content.balance.appointments.poach_prestige_ratio * max(held_standing(state, c), 1.0)


def reason_to_leave(state: GameState, content: Content, c: Character, vac: Vacancy) -> str | None:
    """A reason the game models for taking a post that is no step up: a rival among one's colleagues, or a
    campaign that has one in its file where one is and doesn't reach the new place. (Money offered to move is not
    modelled, so it is no reason here.)"""
    if c.university_id is None:
        return None
    from . import campaigns

    ab = content.balance.appointments
    there = post_value(state, vac)[1]
    if c.id in _with_rival_colleague(state, content) and there >= ab.rival_move_floor * held_standing(state, c):
        return "rival"  # away from a rival, to a post not much worse
    new_state = state.universities[vac.university_id].state
    for k, _ in campaigns.active(state, content):
        if campaigns.reaches(state, k, c) and campaigns.mark(state, k.id, c) in (campaigns.WARNED, campaigns.INVESTIGATED) \
                and k.polities is not None and new_state not in k.polities:
            return "campaign"
    return None


def post_key(vac: Vacancy) -> str:
    return f"{vac.university_id}:{vac.discipline_id}:{vac.rank}"


def record_decline(state: GameState, c: Character, vac: Vacancy) -> None:
    """``c`` declined the call: not considered for this vacancy, nor for the same post at that department again."""
    vac.declined_ids.append(c.id)
    keys = state.declined_posts.setdefault(c.id, [])
    if post_key(vac) not in keys:
        keys.append(post_key(vac))


def lesser_call(state: GameState, c: Character, vac: Vacancy) -> bool:
    """A call to a department of less standing than the one ``c`` is in (no hardship for the ambitious to refuse)."""
    if c.university_id is None:
        return False
    there = state.universities[vac.university_id].prestige_by_discipline.get(vac.discipline_id, 0.0)
    here = state.universities[c.university_id].prestige_by_discipline.get(c.discipline_id, 0.0)
    return there < here


def _call_key(state: GameState, c: Character, vac: Vacancy, accept: bool) -> str:
    """The stress.yaml choice for answering a call: a lesser department costs the ambitious nothing to refuse."""
    base = "accept" if accept else "decline"
    return f"{base}_lesser_call" if lesser_call(state, c, vac) else f"{base}_call"


def _lineage_ids(state: GameState) -> set[str]:
    """The player's stake (D4.5): their school, direct students and teacher once schools exist; before that (old
    saves, the first months), everyone descended from the founder."""
    if state.school_units:
        from .schools import stake_ids

        return state.term_cached(("stake_ids", len(state.characters)), lambda: stake_ids(state))  # type: ignore[no-any-return]
    key = ("lineage", state.lineage_root_id, state.children_version())
    hit = state._term_cache.get(key)
    if hit is None:
        for k in [k for k in state._term_cache if isinstance(k, tuple) and k[:1] == ("lineage",)]:
            del state._term_cache[k]
        hit = {e.character_id for e in descendants(state, state.lineage_root_id)}
        state._term_cache[key] = hit
    return hit  # type: ignore[no-any-return]


def candidates_for(state: GameState, content: Content, vac: Vacancy) -> list[str]:
    ab = content.balance.appointments
    lineage = _lineage_ids(state)
    # The lineage is always listed, even when a rule bars them: the player may petition for an exception.
    work = work_by_discipline(state)

    plausible = sorted(  # the posts _eligible can accept at all, from the world index
        state.living_in(Position.PRIVATDOZENT, Position.EXTRAORDINARIUS, Position.ORDINARIUS)
        + [c for c in state.living_in(Position.NONE) if c.doctorate_term is not None], key=lambda c: c.id)
    pool = [c for c in plausible if _eligible(state, content, c, vac, check_rules=c.id not in lineage, work=work)]
    must = {c.id for c in pool if c.university_id == vac.university_id or c.id in lineage}
    others = sorted(
        (c for c in pool if c.id not in must),
        key=lambda c: (-(c.prestige + ab.respectability_weight * c.stats_true.respectability)
                       * fit(state, content, c, vac.discipline_id, work), c.id),
    )
    return sorted(must) + [c.id for c in others[: ab.max_outside_candidates]]


def faculty_of(state: GameState, university_id: str) -> list[Character]:
    """The full professors at a university, in id order."""
    return state.living_at(university_id, Position.ORDINARIUS)


def is_technical(content: Content, university_id: str | None) -> bool:
    u = content.universities.get(university_id or "")
    return u is not None and u.kind == "technische_hochschule"


def technical_call_factor(state: GameState, content: Content, c: Character, university_id: str) -> float:
    """D6.5: before TH doctorates, a professor of a Technische Hochschule counts for less in a university's call."""
    t = content.fields.technical
    if (state.date.year < t.doctorates_from and is_technical(content, c.university_id)
            and not is_technical(content, university_id)):
        return t.call_factor
    return 1.0


def visible_standing(state: GameState, content: Content, vac: Vacancy, c: Character, *, all_prejudice: bool = False,
                     work: dict[str, dict[str, float]] | None = None) -> float:
    """What a well-informed observer could estimate: everything but NPC lobbying, noise and hidden prejudice.

    The faculty itself (``all_prejudice``) also votes its hidden prejudices.
    """
    ab = content.balance.appointments
    faculty = [f for f in faculty_of(state, vac.university_id) if f.id != c.id]
    score = (c.prestige + ab.respectability_weight * c.stats_true.respectability) * fit(state, content, c, vac.discipline_id, work)
    score *= technical_call_factor(state, content, c, vac.university_id)  # D6.5: the status gap
    score -= rules.formal_penalty(state, content, c, vac.rank, vac.university_id)
    score -= places.standing_penalty(state, content, c, vac.university_id)  # D7.4: a foreigner, across the border
    score -= rules.vote_penalty(content, faculty, c, visible_only=not all_prejudice)
    score += ab.faculty_friendship_weight * sum(friendship(state, f.id, c.id) for f in faculty)
    if c.public_rep:  # D1.4: how the faculty's camps see the candidate in public
        from . import currents

        score += currents.faculty_standing(state, content, c, faculty)
    if c.id in state.patronage:  # D2.4: a patron's word
        from . import culture

        score += culture.standing_bonus(state, content, c, vac.discipline_id)
    if state.event_flags and state.has_flag(f"withheld:{c.id}"):  # D4.3: their old teacher no longer vouches for them
        score -= WITHHELD_SHARE * state.player.prestige
    for aid in c.advisor_ids:
        adv = state.characters.get(aid)
        if adv is not None and adv.alive:
            w = ab.recommendation_weight
            if aid == state.player_character_id:  # D5.1: the patron's word counts for more
                from .dyads import recommendation_factor

                w *= recommendation_factor(state, content, c)
            score += w * sum(friendship(state, f.id, aid) for f in faculty if f.id != aid)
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
            # A faculty may write to ask the player's frank opinion of a candidate they're connected to.
            # Not if asked to lobby already, and only in a field where the player's view counts for something.
            if state.player.alive and not vac.prompted and has_a_say(state, content, vac):
                asked = {h.roles.get("candidate") for h in state.event_hooks if h.kind == "vacancy_candidate"}
                for cid in vac.candidate_ids:
                    if cid in asked or cid == state.player_character_id or state.has_flag(letter_flag(cid, vac)):
                        continue  # asked about them this term, or once already for a post of this rank
                    how = letter_connection(state, content, state.characters[cid], vac)
                    if how is None:
                        continue
                    asked.add(cid)  # one letter about a candidate a term, however many lists they're on
                    uni_name = state.universities[uid].name
                    asker = ("Your colleagues on the appointment commission write" if how == "hiring"
                             else f"The faculty at {uni_name} writes")
                    state.event_hooks.append(EventHook(
                        kind="vacancy_candidate", roles={"candidate": cid},
                        data={"vacancy_id": vac.id, "university": uid, "chair": chair_title(content, state, vac),
                              "asker": asker, "connection": how, "asked_flag": letter_flag(cid, vac)},
                    ))


def contribution_in(state: GameState, discipline_id: str, character_id: str) -> float:
    """A character's published, unrefuted work in a field as the world sees it: importance estimate x credit."""
    total = 0.0
    for f in state.findings.values():
        if f.published and not f.refuted and state.problems[f.problem_id].discipline_id == discipline_id:
            for a in f.authors:
                if a.character_id == character_id:
                    total += f.importance_estimate * a.credit_share
    return total


def has_a_say(state: GameState, content: Content, vac: Vacancy) -> bool:
    """Whether anyone would care for the player's view on this vacancy's field.

    Their own field always. At their own university, a field close to theirs as well (a philologist on history,
    not on chemistry). Anywhere, a field they have done real work in, or one their journal covers.
    """
    p = state.player
    d = vac.discipline_id
    if d == p.discipline_id:
        return True
    ab = content.balance.appointments
    if p.university_id == vac.university_id and content.adjacency(p.discipline_id, d, state.date.year) >= ab.prompt_adjacency:
        return True
    if _edits_a_journal_in(state, content, d):
        return True
    return contribution_in(state, d, p.id) >= ab.prompt_contribution


def _stake(state: GameState, content: Content, vac: Vacancy) -> bool:
    """Whether this vacancy touches the player enough to ask them (10, Phase 0.1)."""
    p = state.player
    if not p.alive or (p.fieldwork_until is not None and state.date.index <= p.fieldwork_until):
        return False  # away in the field: no lobbying (10, M11.3)
    if p.id in vac.candidate_ids and _in_the_running(state, content, vac, [p.id]):
        return True  # their own candidacy
    if not has_a_say(state, content, vac):
        return False
    if p.university_id == vac.university_id and p.position in (Position.ORDINARIUS, Position.EXTRAORDINARIUS):
        return True
    # Those who matter, unless they already hold a full chair (a call would only move someone who is settled).
    close = [cid for cid in vac.candidate_ids
             if matters_to_player(state, content, state.characters[cid])
             and (cid == p.id or state.characters[cid].position != Position.ORDINARIUS)]
    return _in_the_running(state, content, vac, close)


def _in_the_running(state: GameState, content: Content, vac: Vacancy, close: list[str]) -> bool:
    """Whether any of ``close`` is among the best few by visible standing."""
    if not close:
        return False
    # Only if someone who matters has a real chance: among the best few by visible standing.
    work = work_by_discipline(state)
    ranked = sorted(vac.candidate_ids, key=lambda cid: (
        -visible_standing(state, content, vac, state.characters[cid], work=work), cid))
    top = set(ranked[: content.balance.appointments.prompt_top_candidates])
    return any(cid in top for cid in close)


def letter_flag(candidate_id: str, vac: Vacancy) -> str:
    """Set when a letter about the candidate is written: one per person for each rank of post."""
    return f"letter_asked:{candidate_id}:{vac.rank}"


def letter_connection(state: GameState, content: Content, c: Character, vac: Vacancy) -> str | None:
    """Why a faculty would ask the player about candidate ``c`` in confidence, or None: nobody would.

    Only someone with a real connection is asked: a member of the hiring department, a colleague in the candidate's
    own department, a friend or rival, their teacher, or someone who shared a teacher with them.
    """
    p = state.player
    if p.university_id is not None and p.position in _ACADEMIC_POSTS:
        if p.university_id == vac.university_id and p.discipline_id == vac.discipline_id:
            return "hiring"
        if p.university_id == c.university_id and p.discipline_id == c.discipline_id:
            return "department"
    if p.id in c.advisor_ids or c.months_advised_by_player > 0:
        return "teacher"
    ab = content.balance.appointments
    f = friendship(state, p.id, c.id)
    if f >= ab.prompt_friendship:
        return "friend"
    if f <= ab.prompt_rivalry:
        return "rival"
    if set(c.advisor_ids) & set(p.advisor_ids):
        return "fellow_student"
    return None


WITHHELD_SHARE = 0.2  # D4.3: the old teacher withholds recommendations: this share of their prestige, off the score

_ACADEMIC_POSTS = (Position.PRIVATDOZENT, Position.EXTRAORDINARIUS, Position.ORDINARIUS, Position.EMERITUS)


def _edits_a_journal_in(state: GameState, content: Content, discipline_id: str) -> bool:
    from .offices import journals_edited

    pid = state.player_character_id
    return any(discipline_id in content.journals[j].disciplines for j in journals_edited(state, pid) if j in content.journals)


def chair_title(content: Content, state: GameState, vac: Vacancy) -> str:
    rank = "chair" if vac.rank == "ordinarius" else "extraordinary professorship"
    return f"the {rank} of {content.disciplines[vac.discipline_id].name} at {state.universities[vac.university_id].name}"


def _upper_first(s: str) -> str:
    return s[:1].upper() + s[1:]


def _maybe_open_lobbying(state: GameState, content: Content, vac: Vacancy) -> None:
    if not vac.candidate_ids or not _stake(state, content, vac):
        return
    vac.prompted = True
    ab = content.balance.appointments
    p = state.player
    lineage = _lineage_ids(state)
    work = work_by_discipline(state)
    standing = {cid: visible_standing(state, content, vac, state.characters[cid], work=work) for cid in vac.candidate_ids}
    cands = sorted((state.characters[cid] for cid in vac.candidate_ids), key=lambda c: -standing[c.id])
    can_spend = p.favor + p.influence >= 0.5
    mana_bonus = p.favor * ab.lobby_favor_weight + p.influence * ab.lobby_influence_weight
    options: list[DecisionOption] = [DecisionOption(id=STAY_OUT, label="Stay out of it")]
    for c in cands:
        where = state.universities[c.university_id].name if c.university_id else "outside the universities"
        mark = " (you)" if c.id == p.id else " (your school)" if c.id in lineage else ""
        f = friendship(state, p.id, c.id)
        rule = barred(state, content, c, vac)
        if rule is not None:
            pet = rule.petition
            if pet is None:
                continue
            ok = p.prestige >= pet.prestige
            options.append(DecisionOption(
                id=f"petition:{c.id}",
                label=f"{c.name}{mark}, prestige {c.prestige:.0f}, is barred: {rule.description} "
                      f"{pet.label} ({pet.prestige:.0f} prestige; {pet.stat.capitalize()} check)",
                enabled=ok, locked_reason=None if ok else f"needs {pet.prestige:.0f} prestige",
            ))
            continue
        penalty = rules.formal_penalty(state, content, c, vac.rank, vac.university_id)
        desc = (f"{c.name}{mark}, {c.age(state.date.year)}, {c.position.value} at {where}, prestige {c.prestige:.0f}, "
                f"standing ≈ {standing[c.id]:.0f}"
                + (f" (the climate costs {c.name.split()[0]} {penalty:.0f})" if penalty else "")
                + (f", your friendship {f:+.0f}" if c.id != p.id and f else "")
                + (f", from {content.disciplines[c.discipline_id].name} (fit {fit(state, content, c, vac.discipline_id, work):.0%})"
                   if c.discipline_id != vac.discipline_id else ""))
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
    if how == "petition":
        c = state.characters[cid]
        rule = barred(state, content, c, vac)
        if rule is None or rule.petition is None:
            return
        if rules.petition_succeeds(state, p, rule.petition):
            vac.waivers.append(cid)
            state.add_log(f"The ministry grants an exception: {c.name} may be considered for "
                          f"{chair_title(content, state, vac)}.", kind="petition", character_ids=[p.id, cid])
        else:
            state.add_log(f"The ministry refuses {p.name}'s petition for {c.name}.", kind="petition",
                          character_ids=[p.id, cid])
        return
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


def resolve_vacancies(state: GameState, content: Content) -> list[tuple[str, str]]:
    """Fill the vacancies opened last term. Returns the digest: (character id, line) for appointments nobody asked
    the player about, to be logged together at the end of the institutions phase."""
    digest: list[tuple[str, str]] = []
    ab = content.balance.appointments
    rng = state.rng
    now = state.date.index
    plans: list[tuple[Vacancy, list[str], Character, list[Character]]] = []
    taken = {cid for cid, r in state.last_appointed.items() if r == state.work_index}  # one post a term
    for vac in list(state.vacancies):
        if vac.opened_term >= now or vac not in state.vacancies:
            continue
        if any(d.payload.get("vacancy_id") == vac.id or vac.id in d.payload.get("vacancy_ids", [])
               or d.payload.get("data", {}).get("vacancy_id") == vac.id for d in state.pending_decisions):
            continue  # waiting for the player's answer
        uni = state.universities[vac.university_id]
        if uni.chairs[vac.chair_index].holder_id is not None:
            state.vacancies.remove(vac)
            continue
        if vac.imposed_id is not None:
            # The ministry's candidate, once the player has had their say (or nobody asked them).
            imposed = state.characters.get(vac.imposed_id)
            if imposed is not None and imposed.alive and imposed.id not in taken:
                appoint(state, content, imposed, vac)
                taken.add(imposed.id)
                continue
            vac.imposed_id = None
        work = work_by_discipline(state)
        cands = [state.characters[c] for c in vac.candidate_ids if c in state.characters]
        cands = [c for c in cands if _eligible(state, content, c, vac, work=work)]
        outsider = _outsider(state, content, vac)
        cands.append(outsider)

        # NPC teachers spend favor on their students' behalf.
        lobby = dict(vac.lobby)
        for c in cands:
            for aid in sorted(c.advisor_ids):
                adv = state.characters.get(aid)
                if adv is None or not adv.alive or adv.id == state.player_character_id or adv.favor <= 0:
                    continue
                # Close students get everything their teacher has (10, M10.2).
                spent = adv.favor * (1.0 if c.affinity_to_advisor >= 50 else ab.npc_lobby_share)
                adv.favor -= spent
                lobby[c.id] = lobby.get(c.id, 0.0) + spent * ab.lobby_favor_weight

        scored = []
        for c in cands:
            s = (visible_standing(state, content, vac, c, all_prejudice=True, work=work)
                 - vac.lobby.get(c.id, 0.0) + lobby.get(c.id, 0.0))
            scored.append((s + rng.normal(0.0, ab.score_noise), c.id))
        scored.sort(key=lambda x: (-x[0], x[1]))

        faculty_choice = scored[0][1] if scored and scored[0][1] != outsider.id else None
        if _ministry_intervenes(state, content, vac, cands, faculty_choice):
            if outsider.id != vac.imposed_id:
                del state.characters[outsider.id]
            continue

        plans.append((vac, [cid for _, cid in scored], outsider, cands))

    # Each candidate takes at most one post a term, the one they like best: the vacancies offer their posts in
    # order of preference, a candidate holds the best offer so far, and a vacancy turned down offers to its next
    # candidate (deferred acceptance). The player's calls wait for the player, who sees them together.
    held: dict[str, Vacancy] = {}  # candidate -> the offer they hold
    holder: dict[str, str] = {}  # vacancy id -> candidate
    by_id = {vac.id: (vac, order) for vac, order, _, _ in plans}
    nxt = {vac.id: 0 for vac, _, _, _ in plans}
    queue = [vac.id for vac, _, _, _ in plans]
    player_calls: list[Vacancy] = []
    pid = state.player_character_id
    while queue:
        vid = queue.pop(0)
        vac, order = by_id[vid]
        i = nxt[vid]
        while i < len(order):
            cid = order[i]
            i += 1
            if cid in taken:
                continue
            c = state.characters[cid]
            moving = c.university_id is not None and c.university_id != vac.university_id
            holds_chair = c.position in (Position.ORDINARIUS, Position.EXTRAORDINARIUS)
            if cid == pid and moving and holds_chair:
                player_calls.append(vac)
                i = len(order)  # the post waits for the player's answer
                break
            if cid != pid and moving and holds_chair:
                accept = ab.npc_accept_call_chance if better_post(state, content, c, vac) else ab.reason_call_accept
                if places.crosses_border(state, content, c, vac.university_id):
                    accept *= content.campaigns.settings.cross_border_accept  # D7.4: the cost of moving abroad
                if not rng.bernoulli(accept):
                    stress.choice(state, content, c, _call_key(state, c, vac, accept=False))
                    record_decline(state, c, vac)
                    state.add_log(f"{c.name} declines a call to {chair_title(content, state, vac)}.",
                                  kind="appointment", character_ids=[c.id])
                    continue
            cur = held.get(cid)
            if cur is not None:
                if post_value(state, vac) <= post_value(state, cur):
                    _prefers(state, content, c, vac, cur)
                    continue  # they hold a better offer this term
                _prefers(state, content, c, cur, vac)
                del holder[cur.id]
                queue.append(cur.id)  # the post they let go offers to its next candidate
            held[cid] = vac
            holder[vid] = cid
            break
        nxt[vid] = i

    pl = state.player
    for vac, _, outsider, cands in plans:
        cid = holder.get(vac.id)
        appointed = state.characters[cid] if cid is not None else None
        if appointed is not None:
            if pl.alive and appointed.id != pl.id and any(c.id == pl.id for c in cands) \
                    and vac not in player_calls:
                stress.choice(state, content, pl, "passed_over")
            appoint(state, content, appointed, vac, digest=None if vac.prompted else digest)
        if outsider is not appointed:
            del state.characters[outsider.id]
    if player_calls:
        _offer_calls(state, content, sorted(player_calls, key=lambda v: (tuple(-x for x in post_value(state, v)), v.id)))
    return digest


def appointed_this_term(state: GameState, c: Character) -> bool:
    """Whether ``c`` has taken a post in this round of appointments (nobody takes two in a term)."""
    return state.last_appointed.get(c.id) == state.work_index


def _decline_other_offers(state: GameState, content: Content, taken: Vacancy) -> None:
    """The player has taken a post: any other offer still waiting for their answer this term is turned down."""
    from ..decisions import resolver_for

    for d in list(state.pending_decisions):
        if d.kind == CALL:
            vacs = [v for v in state.vacancies if v.id in (d.payload.get("vacancy_ids") or [d.payload.get("vacancy_id")])]
            state.pending_decisions.remove(d)
            for v in vacs:
                if v is not taken:
                    record_decline(state, state.player, v)
        elif d.kind == "event":
            vid = d.payload.get("data", {}).get("vacancy_id")
            ev = content.events.get(d.payload.get("event_id", ""))
            if vid is None or vid == taken.id or ev is None:
                continue
            takes = {o.id for o in ev.options if any(e.get("type") == "appoint" and "role" not in e for e in o.effects)}
            if not takes:
                continue  # not an offer to the player
            other = next((o.id for o in d.options if o.enabled and o.id not in takes), None)
            if other is not None:
                state.pending_decisions.remove(d)
                resolver_for("event")(state, content, d, other)


def _prefers(state: GameState, content: Content, c: Character, refused: Vacancy, taken: Vacancy) -> None:
    """``c`` had two offers in one term and turns one down for the other."""
    record_decline(state, c, refused)
    if c.university_id is not None and c.position in (Position.ORDINARIUS, Position.EXTRAORDINARIUS):
        state.add_log(f"{c.name} declines a call to {chair_title(content, state, refused)}, preferring "
                      f"{state.universities[taken.university_id].name}.", kind="appointment", character_ids=[c.id])


def log_digest(state: GameState, digest: list[tuple[str, str]]) -> None:
    """One line for the term's appointments the player wasn't asked about."""
    if digest:
        state.add_log("Appointments: " + "; ".join(line for _, line in digest) + ".", kind="appointment",
                      character_ids=[cid for cid, _ in digest])


def _ministry_intervenes(state: GameState, content: Content, vac: Vacancy, cands: list[Character],
                         faculty_choice: str | None) -> bool:
    """Sometimes the ministry imposes its own candidate (07 "Ministry tries to impose a candidate").

    Returns True if the vacancy is settled or waiting on the player this term.
    """
    eb = content.balance.exclusion
    uni = state.universities[vac.university_id]
    polity = content.polities.get(uni.state)
    if polity is None or faculty_choice is None:
        return False
    chance = eb.ministry_imposition_chance * polity.ministry_activism
    if uni.state == "prussia" and state.has_flag("althoff_era"):
        chance *= 2.0
    if not state.rng.bernoulli(chance):
        return False
    real = [c for c in cands if c.university_id is not None or c.id == state.player_character_id or c.doctorate_term]
    if not real:
        return False

    def ministry_score(c: Character) -> float:
        bonus = eb.ministry_favored_ideology_bonus if c.ideology in polity.favored_ideologies else 0.0
        if c.public_rep:  # D1.4: the ministry's camp and the candidate's public standing with it
            from . import currents

            bonus += content.current_settings.ministry_score_per_rep * currents.ministry_standing(
                state, content, c, vac.university_id)
        return c.influence * 3.0 + c.prestige * 0.2 + bonus

    imposed = max(real, key=lambda c: (ministry_score(c), c.id))
    if imposed.id == faculty_choice:
        return False
    displaced = state.characters[faculty_choice]
    vac.imposed_id, vac.displaced_id = imposed.id, displaced.id
    p = state.player
    lineage = _lineage_ids(state)
    involved = p.alive and (
        p.id in (imposed.id, displaced.id) or displaced.id in lineage
        or (p.university_id == vac.university_id and p.position == Position.ORDINARIUS)
    )
    if involved:
        state.event_hooks.append(EventHook(
            kind="ministry_imposes", roles={"imposed": imposed.id, "displaced": displaced.id},
            data={"vacancy_id": vac.id, "university": vac.university_id, "chair": chair_title(content, state, vac)},
        ))
        return True  # the events phase asks the player; the appointment waits a term
    state.add_log(f"The ministry overrides the faculty: {imposed.name}, not {displaced.name}, is to have "
                  f"{chair_title(content, state, vac)}.", kind="appointment", character_ids=[imposed.id, displaced.id])
    appoint(state, content, imposed, vac)
    return True


def _offer_call(state: GameState, content: Content, vac: Vacancy) -> None:
    _offer_calls(state, content, [vac])


def _offer_calls(state: GameState, content: Content, vacs: list[Vacancy]) -> None:
    """The player's calls this term, in one decision (best first): accept one, or decline them all."""
    p = state.player
    here = state.universities[p.university_id].name
    mine = held_standing(state, p)

    def standing(v: Vacancy) -> str:
        return f"{state.universities[v.university_id].prestige_by_discipline.get(v.discipline_id, 0):.0f}"

    if len(vacs) == 1:
        vac = vacs[0]
        head = (f"You are called to {chair_title(content, state, vac)} (its prestige in the field: {standing(vac)}; "
                f"{here}'s: {mine:.0f}). ")
    else:
        head = (f"{len(vacs)} universities call you this term, and you can take only one: "
                + "; ".join(f"{chair_title(content, state, v)} (prestige in the field {standing(v)})" for v in vacs)
                + f". {here}'s prestige in your field: {mine:.0f}. ")
    cross = [v for v in vacs if v.discipline_id != p.discipline_id]
    text = (head + "Your reputation travels with you; your equipment and library don't, and only students loyal to "
            "you will follow. "
            + ("A chair in another field would change yours. " if cross else "")
            + f"Declining lets {here} keep you, with something to show for it.")
    options = []
    for i, vac in enumerate(vacs):
        acc = _call_key(state, p, vac, accept=True)
        there = state.universities[vac.university_id]
        what = there.name if len(vacs) == 1 else f"{there.name} ({content.disciplines[vac.discipline_id].name.lower()}, {vac.rank})"
        options.append(DecisionOption(id=ACCEPT if i == 0 else f"{ACCEPT}:{vac.id}",
                                      label=f"Accept the call to {what}" + stress.price_label(content, p, acc),
                                      tip=stress.price_tip(content, p, acc)))
    dec = _call_key(state, p, vacs[0], accept=False)
    names = " or ".join(state.universities[v.university_id].name for v in vacs)
    options.append(DecisionOption(
        id=DECLINE, label=f"Decline{' both' if len(vacs) == 2 else ' them all' if len(vacs) > 2 else ''} and stay at {here}"
        + stress.price_label(content, p, dec),
        tip=stress.price_tip(content, p, dec, extra=f"{names} won't call you to this post again.")))
    open_decision(state, CALL, text, options, character_id=p.id,
                  payload={"vacancy_id": vacs[0].id, "vacancy_ids": [v.id for v in vacs],
                           "better": [better_post(state, content, p, v) for v in vacs]})


@register_resolver(CALL)
def _resolve_call(state: GameState, content: Content, d, option_id: str) -> None:
    ids = d.payload.get("vacancy_ids") or [d.payload["vacancy_id"]]
    vacs = [v for vid in ids for v in state.vacancies if v.id == vid]
    if not vacs:
        return
    p = state.player
    chosen = None
    if option_id == ACCEPT:
        chosen = next((v for v in vacs if v.id == ids[0]), None)
    elif option_id.startswith(f"{ACCEPT}:"):
        chosen = next((v for v in vacs if v.id == option_id.split(":", 1)[1]), None)
    if chosen is not None:
        stress.choice(state, content, p, _call_key(state, p, chosen, accept=True))
        for v in vacs:
            if v is not chosen:
                record_decline(state, p, v)  # one post a term: the others are turned down
        appoint(state, content, p, chosen)
        return
    stress.choice(state, content, p, _call_key(state, p, vacs[0], accept=False))
    ab = content.balance.appointments
    for v in vacs:
        record_decline(state, p, v)
    p.prestige += ab.decline_call_prestige
    p.influence += ab.decline_call_influence
    what = chair_title(content, state, vacs[0]) if len(vacs) == 1 else f"{len(vacs)} calls"
    state.add_log(f"{p.name} declines {'the call to ' if len(vacs) == 1 else ''}{what}; "
                  f"{state.universities[p.university_id].name} keeps them.", kind="appointment", character_ids=[p.id])


def appoint(state: GameState, content: Content, c: Character, vac: Vacancy,
            digest: list[tuple[str, str]] | None = None) -> None:
    """Appoint ``c``. With a ``digest`` list, the log line goes there (unless it's the player or someone close)."""
    ab = content.balance.appointments
    now = state.work_index
    state.last_appointed = {k: r for k, r in state.last_appointed.items() if r >= now}
    state.last_appointed[c.id] = now
    if c.id == state.player_character_id:
        _decline_other_offers(state, content, vac)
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
    if old_id is None and c.id != state.player_character_id and not c.known_problem_ids:
        awareness.seed(state, content, c)  # an outsider arrives knowing their field
    if c.discipline_id != vac.discipline_id:  # called across the border between fields
        called_from += f", turning from {content.disciplines[c.discipline_id].name} to {content.disciplines[vac.discipline_id].name}"
        cur = state.problems.get(c.current_problem_id or "")
        if cur is not None and cur.id not in c.known_problem_ids:
            c.known_problem_ids.append(cur.id)  # they still know what they were working on
        c.discipline_id = vac.discipline_id
    c.university_id = new.id
    if c.career_id is not None:
        called_from += f", leaving {content.careers.careers[c.career_id].name.lower()}" if c.career_id in content.careers.careers else ""
        c.career_id = None  # called back to a chair (10, M10.4)
    c.occupation = None
    c.position = RANK_POSITION[vac.rank]
    c.left_academia_term = None
    if not c.allocation:
        c.allocation = dict(content.balance.default_allocation)
    new.chairs[vac.chair_index].holder_id = c.id
    if vac in state.vacancies:
        state.vacancies.remove(vac)
    state.appointment_record.append(AppointmentRecord(
        term=state.date.index, character_id=c.id, university_id=new.id, discipline_id=vac.discipline_id, rank=vac.rank,
        from_university_id=old_id if old_id not in (None, new.id) else None,
        outside=old_id is None and c.id != state.player_character_id,
    ))
    is_player = c.id == state.player_character_id
    close = not is_player and state.player.alive and close_to_player(state, c)
    if digest is not None and not is_player and not close:
        mark = " (your school)" if c.id in _lineage_ids(state) else ""
        digest.append((c.id, f"{c.name}{mark} to {chair_title(content, state, vac)}{called_from}"))
    else:
        state.add_log(f"{c.name} is appointed to {chair_title(content, state, vac)}{called_from}.",
                      kind="appointment", character_ids=[c.id])
    if is_player:
        _notice(state, f"You are appointed to {chair_title(content, state, vac)}{called_from}.")
    elif close:
        _notice(state, f"{c.name}, of your school, is appointed to {chair_title(content, state, vac)}{called_from}.")
