"""Students: recruitment pools with noisy signals, enrollment, stipends, graduation, careers.

Recruitment (docs/08): each vacation term every university gets a pool of
candidates per discipline. Candidates show an exam signal and a colleague's
letter for Insight and Rigor; the letter is sometimes inflated by someone who
wants to be rid of the student. The player picks first at their own
university; NPC professors pick from what is left at the start of the next
term, and untaken candidates go elsewhere (they leave the game).
"""

from __future__ import annotations

from ..characters import generate_character
from ..content import Content
from ..decisions import open_decision, register_resolver
from ..model import ActionType, Character, DecisionOption, GameState, Position
from . import rules
from .lineage import current_students

RECRUIT = "recruit"
PETITION_PREFIX = "petition:"
DONE_OPTION = "__done__"


def pool_key(university_id: str, discipline_id: str) -> str:
    return f"{university_id}|{discipline_id}"


def capacity(c: Character, content: Content) -> int:
    from .careers import student_capacity

    return max(content.balance.students.capacity.get(c.position, 0), student_capacity(content, c))


def can_take_student(state: GameState, content: Content, c: Character) -> bool:
    if c.episode_until is not None and state.date.index <= c.episode_until:
        return False  # no new students in an episode (10, M9.3)
    u = content.universities.get(c.university_id or "")
    if u is not None and u.kind == "technische_hochschule" and state.date.year < content.fields.technical.doctorates_from:
        return False  # D6.5: no doctorates at a Technische Hochschule until 1899
    return c.alive and len(current_students(state, c.id)) < capacity(c, content)


# --- pools -----------------------------------------------------------------------


def _professors_at(state: GameState, uni_id: str) -> list[Character]:
    return state.living_at(uni_id, Position.ORDINARIUS, Position.EXTRAORDINARIUS)


def _make_candidate(state: GameState, content: Content, uni_id: str, disc_id: str,
                    writers: list[str] | None = None) -> Character:
    rng = state.rng
    sb = content.balance.students
    age = rng.randint(sb.age_min, sb.age_max)
    sex = "female" if rng.bernoulli(rules.female_candidate_chance(content, state.date.year)) else "male"
    c = generate_character(
        state, content,
        university=content.universities[uni_id],
        discipline_id=disc_id,
        position=Position.NONE,
        birth_year=state.date.year - age,
        sex=sex,
    )
    for stat, off in sorted(sb.stat_offsets.items()):
        c.stats_true.set(stat, c.stats_true.get(stat) + off)
    sig = content.balance.estimates.signal_sd
    c.exam = {s: round(c.stats_true.get(s) + rng.normal(0.0, sig), 1) for s in ("insight", "rigor")}
    inflated = rng.bernoulli(sb.letter_inflation_chance)
    c.letter = {
        s: round(c.stats_true.get(s) + rng.normal(0.0, sb.letter_sd) + (sb.letter_inflation if inflated else 0.0), 1)
        for s in ("insight", "rigor")
    }
    if writers is None:
        writers = [x.id for x in _professors_at(state, uni_id)]
    c.letter_writer_id = rng.choice(writers) if writers else None
    for s in ("insight", "rigor"):
        c.stats_estimate[s].mean = c.exam[s]
        c.stats_estimate[s].sd = sig
    c.self_funded = c.private_income >= sb.self_funded_income
    c.money = 0.0
    return c


def generate_pools(state: GameState, content: Content) -> None:
    sb = content.balance.students
    rng = state.rng
    profs: dict[str, list[str]] = {}
    for x in state.living_characters():
        if x.university_id is not None and x.position in (Position.ORDINARIUS, Position.EXTRAORDINARIUS):
            profs.setdefault(x.university_id, []).append(x.id)
    from .disciplines import active

    discs = active(state, content)  # no one recruits in a discipline that doesn't exist yet
    for uid in sorted(state.universities):
        uni = state.universities[uid]
        for disc in discs:
            prestige = uni.prestige_by_discipline.get(disc, 0.0)
            n = sb.pool_min + prestige / sb.pool_prestige_divisor + rng.normal(0.0, 1.0)
            n = int(max(sb.pool_min, min(sb.pool_max, round(n))))
            ids = []
            for _ in range(n):
                cand = _make_candidate(state, content, uid, disc, profs.get(uid, []))
                state.characters[cand.id] = cand
                ids.append(cand.id)
            state.recruitment_pools[pool_key(uid, disc)] = ids


def dispose_pools(state: GameState) -> None:
    """Candidates nobody took go elsewhere; they leave the game."""
    for key in sorted(state.recruitment_pools):
        for cid in state.recruitment_pools[key]:
            c = state.characters.get(cid)
            if c is not None and c.position == Position.NONE and not c.advisor_ids:
                del state.characters[cid]
    state.recruitment_pools = {}


def enroll(state: GameState, content: Content, student: Character, advisor: Character) -> None:
    sb = content.balance.students
    student.position = Position.STUDENT
    student.advisor_ids = [advisor.id]
    student.university_id = advisor.university_id
    student.enrolled_term = state.date.index
    student.affinity_to_advisor = round(state.rng.uniform(sb.initial_affinity_min, sb.initial_affinity_max), 1)
    student.allocation = dict(content.balance.student_allocation)
    for key in sorted(state.recruitment_pools):
        if student.id in state.recruitment_pools[key]:
            state.recruitment_pools[key].remove(student.id)
    state.add_log(
        f"{student.name} becomes a doctoral student of {advisor.name}.",
        kind="student",
        character_ids=[student.id, advisor.id],
    )


# --- player recruitment decision -------------------------------------------------------


def candidate_label(state: GameState, content: Content, c: Character) -> str:
    writer = state.characters.get(c.letter_writer_id or "")
    funding = "own means" if c.self_funded else f"needs a stipend ({content.economy.student_stipend:,.0f} ℳ/yr)"
    origin = c.origin.replace("_", " ")
    return (
        f"{c.name}, {c.age(state.date.year)} · {c.background.replace('_', ' ')}, {c.registered_religion}, {origin} · "
        f"exam: Insight {c.exam['insight']:.0f}, Rigor {c.exam['rigor']:.0f} · "
        f"letter{' from ' + writer.name if writer else ''}: Insight {c.letter['insight']:.0f}, Rigor {c.letter['rigor']:.0f} · "
        f"{funding}"
    )


def open_recruitment(state: GameState, content: Content) -> None:
    p = state.player
    if not p.alive or p.university_id is None or not can_take_student(state, content, p):
        return
    ids = [cid for cid in state.recruitment_pools.get(pool_key(p.university_id, p.discipline_id), [])
           if state.characters[cid].position == Position.NONE and state.characters[cid].alive]
    if not ids:
        return
    have, cap = len(current_students(state, p.id)), capacity(p, content)
    stipend = content.economy.student_stipend
    options = []
    for cid in ids:
        cand = state.characters[cid]
        affordable = cand.self_funded or p.money >= stipend
        rule = rules.blocking_rule(state, content, cand, "enrollment", p.university_id)
        if rule is not None and rule.petition is not None:
            pet = rule.petition
            ok = affordable and p.prestige >= pet.prestige
            options.append(DecisionOption(
                id=f"{PETITION_PREFIX}{cid}",
                label=f"{candidate_label(state, content, cand)} · {rule.description} "
                      f"{pet.label} ({pet.prestige:.0f} prestige; {pet.stat.capitalize()} check)",
                enabled=ok,
                locked_reason=None if ok else (
                    f"needs {pet.prestige:.0f} prestige" if affordable else f"you can't afford a stipend (need {stipend:,.0f} ℳ in hand)"
                ),
            ))
            continue
        options.append(DecisionOption(
            id=cid,
            label=candidate_label(state, content, cand),
            enabled=affordable,
            locked_reason=None if affordable else f"you can't afford a stipend (need {stipend:,.0f} ℳ in hand)",
        ))
    options.append(DecisionOption(id=DONE_OPTION, label="Take no (more) students this year"))
    uni = state.universities[p.university_id].name
    open_decision(
        state, RECRUIT,
        f"Candidates for doctoral work in {content.disciplines[p.discipline_id].name} at {uni} "
        f"(you have {have} of {cap} places filled). Exam and letter are both noisy; letters are sometimes inflated.",
        options, character_id=p.id, payload={"candidate_ids": ids},
    )


@register_resolver(RECRUIT)
def _resolve_recruit(state: GameState, content: Content, d, option_id: str) -> None:
    if option_id == DONE_OPTION:
        return
    petition = option_id.startswith(PETITION_PREFIX)
    cand = state.characters[option_id.removeprefix(PETITION_PREFIX)]
    if not cand.alive or cand.position != Position.NONE or cand.advisor_ids:
        return  # already taken
    p = state.player
    if petition:
        rule = rules.blocking_rule(state, content, cand, "enrollment", p.university_id)
        if rule is not None and rule.petition is not None:
            if not rules.petition_succeeds(state, p, rule.petition):
                state.add_log(f"{p.name}'s petition for {cand.name} to audit is refused.", kind="petition",
                              character_ids=[p.id, cand.id])
                pool = state.recruitment_pools.get(pool_key(p.university_id, p.discipline_id), [])
                if cand.id in pool:
                    pool.remove(cand.id)  # she goes elsewhere: Zurich admits women
                open_recruitment(state, content)
                return
            state.add_log(f"{p.name}'s petition succeeds: {cand.name} may attend lectures as an auditor.",
                          kind="petition", character_ids=[p.id, cand.id])
    enroll(state, content, cand, p)
    cand.chosen_by_player = True
    from . import knowledge

    for t in cand.traits:  # what the examination and the interview showed
        knowledge.learn(state, cand.id, "trait", t, True, "examination", evidence=f"at the examination, {state.date.year}")
    open_recruitment(state, content)  # take another?


# --- NPC recruitment -------------------------------------------------------------------


def npc_recruitment(state: GameState, content: Content) -> None:
    sb = content.balance.students
    rng = state.rng
    for prof in state.living_characters():
        if prof.id == state.player_character_id or prof.university_id is None:
            continue
        # NPC Privatdozenten don't recruit (it was rare, and it keeps the population sane);
        # the player's own Privatdozent can.
        if prof.position not in (Position.ORDINARIUS, Position.EXTRAORDINARIUS):
            continue
        from .careers import school_builder

        school = school_builder(state, content, prof)
        cap = sb.npc_school_max_students if school else sb.npc_max_students
        if not can_take_student(state, content, prof) or len(current_students(state, prof.id)) >= cap:
            continue
        chance = sb.npc_yearly_chance * (2.0 if school else 1.0)
        traits = set(prof.traits) | set(prof.hidden_traits)
        if "gregarious" in traits:
            chance += sb.npc_gregarious_bonus
        if "solitary" in traits:
            chance -= sb.npc_solitary_penalty
        if not rng.bernoulli(max(0.0, chance)):
            continue
        pool = [state.characters[c] for c in state.recruitment_pools.get(pool_key(prof.university_id, prof.discipline_id), [])]
        stipend = content.economy.student_stipend
        pool = [
            c for c in pool
            if c.position == Position.NONE and (c.self_funded or prof.money >= stipend)
            and rules.blocking_rule(state, content, c, "enrollment", prof.university_id) is None
        ]
        if not pool:
            continue
        # NPCs read the same noisy signals the player does (exam, and the letter at face value), through their prejudices.
        best = max(pool, key=lambda c: (
            c.exam["insight"] + c.exam["rigor"] + c.letter["insight"] + c.letter["rigor"]
            + 2 * rules.estimate_bias(content, prof, c), c.id))
        enroll(state, content, best, prof)


# --- stipends, graduation and careers ----------------------------------------------------


def pay_stipends(state: GameState, content: Content) -> None:
    per_term = content.economy.student_stipend / 3.0
    for s in state.living_characters():
        if s.position != Position.STUDENT or s.self_funded:
            continue
        payer = next((state.characters[a] for a in s.advisor_ids if state.characters[a].alive), None)
        if payer is not None:
            payer.money = round(payer.money - per_term, 2)


def _inherit_relationships(state: GameState, content: Content, graduate: Character) -> None:
    share = content.balance.careers.relationship_inheritance
    for aid in graduate.advisor_ids:
        for other, arel in state.relations_of(aid):
            if other == graduate.id:
                continue
            rel = state.relationship(graduate.id, other)
            rel.friendship = max(-100.0, min(100.0, rel.friendship + share * arel.friendship))


def graduation(state: GameState, content: Content) -> None:
    sb = content.balance.students
    now = state.date.index
    published_authors = {
        a.character_id for f in state.findings.values() if f.published for a in f.authors
    }
    for s in state.living_characters():
        if s.position != Position.STUDENT or s.enrolled_term is None:
            continue
        terms = now - s.enrolled_term
        if terms >= sb.min_terms and s.id in published_authors:
            s.doctorate_term = now
            if s.id != state.player_character_id:
                s.allocation = dict(content.balance.default_allocation)
            _inherit_relationships(state, content, s)
            adv = state.characters[s.advisor_ids[0]] if s.advisor_ids else None
            barred = rules.blocking_rule(state, content, s, "posts", s.university_id)
            under = f" under {adv.name}" if adv else ""
            from . import careers

            if careers.after_doctorate(state, content, s):  # most doctors leave the universities (10, M10.3)
                continue
            if barred is not None:
                s.position = Position.NONE  # outside the universities, still researching, still in the lineage
                state.add_log(
                    f"{s.name} takes the doctorate{under}, but may not habilitate ({barred.description.rstrip('.').lower()}); "
                    "the work goes on outside the universities.",
                    kind="graduation", character_ids=[s.id, *s.advisor_ids],
                )
            else:
                s.position = Position.PRIVATDOZENT
                state.add_log(f"{s.name} takes the doctorate{under} and becomes a Privatdozent.",
                              kind="graduation", character_ids=[s.id, *s.advisor_ids])
        elif terms >= sb.max_terms:
            leave_academia(state, s, "gives up the doctorate and leaves the university",
                           epigraph="student_leaves" if state.player_character_id in s.advisor_ids else None,
                           content=content)


def leave_academia(state: GameState, c: Character, how: str, epigraph: str | None = None,
                   content: Content | None = None) -> None:
    c.position = Position.NONE
    if content is not None and c.career_id is None and c.id != state.player_character_id:
        from .careers import pick_occupation

        c.occupation = pick_occupation(state, content, c)  # what they do instead, for the lineage screen
    c.left_academia_term = state.date.index
    c.current_problem_id = None
    for pr in state.problems.values():
        pr.progress_rumor.pop(c.id, None)
    for uid in sorted(state.universities):
        for chair in state.universities[uid].chairs:
            if chair.holder_id == c.id:
                chair.holder_id = None
    state.add_log(f"{c.name} {how}.", kind="career", character_ids=[c.id], epigraph=epigraph)


def privatdozent_attrition(state: GameState, content: Content) -> None:
    """At year end, long-waiting Privatdozenten drift out of academia (Gymnasium, industry, the church)."""
    from .equipment import assistant_ids

    cb = content.balance.careers
    assistants = {
        cid for uid in sorted(state.universities) for d in state.universities[uid].institutes
        for cid in assistant_ids(state, content, state.universities[uid], d)
    }
    for c in state.living_characters():
        if c.position != Position.PRIVATDOZENT or c.id == state.player_character_id or c.doctorate_term is None:
            continue
        if c.id in assistants:
            continue  # an institute's salaried assistant can afford to wait for a chair
        years = (state.date.index - c.doctorate_term) / 3
        if years >= cb.pd_attrition_after_years and state.rng.bernoulli(cb.pd_attrition_chance):
            from . import careers

            cd = careers.choose(state, content, c)
            if cd is not None:
                careers.take(state, content, c, cd, "gives up waiting for a chair and leaves the universities")
            else:
                leave_academia(state, c, "gives up waiting for a chair and leaves for a Gymnasium post", content=content)
                c.occupation = "Schoolmaster" if c.sex != "female" else c.occupation


def npc_student_allocation(content: Content) -> dict[ActionType, float]:
    total = sum(content.balance.student_allocation.values())
    return {a: content.balance.student_allocation.get(a, 0.0) / total for a in ActionType}
