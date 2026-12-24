"""Targeted interactions, paid from the allocation pools (10, M9.2).

The allocation rows stay the single place where a life is divided. The player
queues interactions with particular people; at the start of each term, after
the budget is set, they are paid in order from their pool's months (first any
months an event has claimed). Whatever is left of a pool works passively, as
before. If a pool runs dry, the rest wait for the next term and say so.

A targeted month is more efficient at its aim than a passive one, but does
nothing for anyone else. Numbers live in content/interactions.yaml; the
mechanics of each interaction are here.
"""

from __future__ import annotations

import math

from .. import formulas as F
from ..calendar import Term
from ..content import Content, InteractionDef
from ..decisions import open_decision, register_resolver
from ..model import ActionType, Character, DecisionOption, GameState, Position, QueuedInteraction
from . import awareness, dyads, knowledge, stress
from .budget import TermBudget
from .relationships import change, friendship

POOLS = {"correspond": ActionType.CORRESPOND, "cultivate": ActionType.CULTIVATE, "advise": ActionType.ADVISE,
         "administration": ActionType.ADMINISTRATION}
ACADEMIC = (Position.PRIVATDOZENT, Position.EXTRAORDINARIUS, Position.ORDINARIUS, Position.EMERITUS)
NPC_REQUEST = "npc_request"
MAX_QUEUE = 12


def beaten_flag(cid: str) -> str:
    return f"beaten:{cid}"


# --- who and when ------------------------------------------------------------------------------


def known(state: GameState, c: Character) -> bool:
    p = state.player
    if c.id == p.id or not c.alive:
        return False
    return (c.position in ACADEMIC or c.position == Position.STUDENT or c.id in state.knowledge
            or state.relationships.get("|".join(sorted((p.id, c.id)))) is not None)


def cost(state: GameState, idef: InteractionDef, c: Character) -> float:
    p = state.player
    if idef.cost_same_university is not None and c.university_id is not None and c.university_id == p.university_id:
        return idef.cost_same_university
    return idef.cost


def away(state: GameState, c: Character) -> bool:
    return c.university_id is None or c.university_id != state.player.university_id


def status(state: GameState, content: Content, idef: InteractionDef, c: Character,
           params: dict[str, str] | None = None) -> str | None:
    """Why the player can't do this with ``c`` now (None: they can). ``params`` may be partial (asked later)."""
    params = params or {}
    p = state.player
    g = idef.gate
    if not p.alive:
        return "you are no longer living"
    if c.id == p.id or not c.alive:
        return "not possible"
    if stress.in_episode(state, p):
        return "you are unwell"
    if g.get("known") and not known(state, c):
        return "you don't know them"
    f = friendship(state, p.id, c.id)
    if "min_friendship" in g and f < g["min_friendship"]:
        return f"needs friendship {g['min_friendship']:+.0f} (yours: {f:+.0f})"
    if "max_friendship" in g and f > g["max_friendship"]:
        return "there is nothing to repair"
    if g.get("student") and not (c.position == Position.STUDENT and p.id in c.advisor_ids):
        return "only your own students"
    if g.get("other_student"):
        if c.position != Position.STUDENT or p.id in c.advisor_ids:
            return "only someone else's doctoral student"
        if c.university_id != p.university_id and f <= 0:
            return "they don't know you"
        from .students import can_take_student

        if not can_take_student(state, content, p):
            return "you have no room for another student"
    if g.get("beaten") and not state.has_flag(beaten_flag(c.id)):
        return "only after you have beaten or refuted them"
    if g.get("held_finding"):
        held = _held(state)
        if not held:
            return "you hold no finished result"
        if "finding_id" in params and params["finding_id"] not in {x.id for x in held}:
            return "you don't hold that result"
    if g.get("vacancy"):
        vacs = vacancies_for(state, idef, c)
        if not vacs:
            return ("no vacancy at your university lists them" if idef.id == "lobby_against"
                    else "no open vacancy to write about")
        if "vacancy_id" in params and params["vacancy_id"] not in {v.id for v in vacs}:
            return "that vacancy is closed"
    if "money" in g and p.money < g["money"]:
        return f"needs {g['money']:.0f} marks"
    if g.get("same_university") and (c.university_id is None or c.university_id != p.university_id):
        return "only someone at your own university"
    if g.get("doubted") and _doubted(state, content, c) is None:
        return "you have no doubts about their results"
    if idef.id == "ask_recommendation" and c.position not in (Position.ORDINARIUS, Position.EXTRAORDINARIUS,
                                                              Position.EMERITUS):
        return "only a professor's letter carries weight"
    return None


def _doubted(state: GameState, content: Content, c: Character):  # type: ignore[no-untyped-def]
    """The result of ``c``'s the player most doubts (D3), or None."""
    if content.doubt is None:
        return None
    from .doubt import doubt_of, lead_author, settings

    flag = settings(content).attack_flag_min
    best, top = None, flag
    for d in state.doubts.values():
        if d.character_id != state.player_character_id or d.acted:
            continue
        f = state.findings.get(d.finding_id)
        if f is None or f.refuted or not f.published or lead_author(state, f).id != c.id:
            continue
        mine = doubt_of(state, f, state.player)
        if mine is not None and mine.strength >= top:
            best, top = f, mine.strength
    return best


def _held(state: GameState) -> list:
    pid = state.player_character_id
    return [f for _, f in sorted(state.findings.items()) if f.held and any(a.character_id == pid for a in f.authors)]


def vacancies_for(state: GameState, idef: InteractionDef, c: Character) -> list:
    p = state.player
    if idef.id == "lobby_against":
        return [v for v in state.vacancies if v.university_id == p.university_id and c.id in v.candidate_ids]
    return [v for v in state.vacancies if v.candidate_ids]


def options_for(state: GameState, content: Content, c: Character) -> list[tuple[InteractionDef, float, str | None]]:
    """Every interaction, with its cost for ``c`` and why it's locked (None if open)."""
    out = []
    for idef in content.interactions.interactions.values():
        out.append((idef, cost(state, idef, c), status(state, content, idef, c)))
    return out


# --- queueing ----------------------------------------------------------------------------------


def queue(state: GameState, content: Content, interaction_id: str, target_id: str,
          params: dict[str, str] | None = None) -> QueuedInteraction:
    idef = content.interactions.interactions.get(interaction_id)
    c = state.characters.get(target_id)
    if idef is None or c is None:
        raise ValueError("no such interaction or person")
    params = dict(params or {})
    why = status(state, content, idef, c, params)
    if why is not None:
        raise ValueError(why)
    if idef.gate.get("held_finding") and "finding_id" not in params:
        params["finding_id"] = _held(state)[0].id
    if idef.gate.get("vacancy") and "vacancy_id" not in params:
        params["vacancy_id"] = vacancies_for(state, idef, c)[0].id
    if idef.id == "ask_recommendation":
        vac = next(v for v in state.vacancies if v.id == params["vacancy_id"])
        cand = params.get("candidate_id")
        if cand is None or cand not in vac.candidate_ids:
            raise ValueError("name a candidate on that vacancy's list")
    if len(state.interaction_queue) >= MAX_QUEUE:
        raise ValueError(f"at most {MAX_QUEUE} plans at a time")
    q = QueuedInteraction(id=state.new_id("q"), interaction_id=idef.id, target_id=c.id, params=params,
                          queued_term=state.date.index)
    state.interaction_queue.append(q)
    return q


def cancel(state: GameState, queue_id: str) -> None:
    q = next((x for x in state.interaction_queue if x.id == queue_id), None)
    if q is None:
        raise ValueError("no such plan")
    state.interaction_queue.remove(q)


# --- paying and doing ---------------------------------------------------------------------------


def resolve(state: GameState, content: Content, budget: TermBudget) -> None:
    """Pay the term's claims and queued interactions from the player's pools, in order."""
    p = state.player
    if not p.alive:
        state.interaction_queue.clear()
        return
    now = state.date.index
    for d in list(state.month_demands):
        if d.until_term < now:
            state.month_demands.remove(d)
            continue
        a = POOLS.get(d.pool)
        if a is not None:
            budget.months[a] = max(0.0, budget.months.get(a, 0.0) - d.months)
    vacation = state.date.term == Term.VACATION
    outcomes: list[str] = []
    for q in list(state.interaction_queue):
        idef = content.interactions.interactions.get(q.interaction_id)
        c = state.characters.get(q.target_id)
        if idef is None or c is None:
            state.interaction_queue.remove(q)
            continue
        why = status(state, content, idef, c, q.params)
        if why is not None:
            state.interaction_queue.remove(q)
            state.add_log(f"No longer possible: {idef.name.lower()} ({c.name}): {why}.", kind="interaction",
                          character_ids=[p.id, c.id])
            continue
        if idef.vacation_only and away(state, c) and not vacation:
            q.waiting = "waits for the vacation"
            continue
        a = POOLS[idef.pool]
        m = cost(state, idef, c)
        pay = min(budget.months.get(a, 0.0), m - q.paid)
        if pay > 0:
            budget.months[a] = round(budget.months[a] - pay, 6)
            q.paid = round(q.paid + pay, 6)
        if q.paid + 1e-9 < m:
            q.waiting = f"under way: {q.paid:.2f} of {m:.2f} months of {idef.pool} paid"
            continue
        state.interaction_queue.remove(q)
        before = (len(state.log), friendship(state, p.id, c.id), c.affinity_to_advisor, p.stress)
        k = dyads.contact_factor(state, content, c.id)  # D5.2: less from the same person again this term
        HANDLERS[idef.id](state, content, idef, c, q.params, m)
        if k < 1.0:
            gained = friendship(state, p.id, c.id) - before[1]
            if gained > 0:
                change(state, p.id, c.id, -gained * (1.0 - k))
            d_aff = c.affinity_to_advisor - before[2]
            if d_aff > 0:
                c.affinity_to_advisor = round(before[2] + d_aff * k, 3)
        dyads.record_contact(state, c.id)
        state.tier_counts[idef.tier_name] = state.tier_counts.get(idef.tier_name, 0) + 1
        outcomes.append(_outcome(state, c, before))
        fu = idef.follow_up
        if fu and fu.get("event") in content.events and state.rng.bernoulli(float(fu.get("chance", 0.0))):
            if idef.id != "visit" or stress.level(content, c) >= 1:  # a friend struggling only if they are
                from .events import try_fire

                try_fire(state, content, content.events[fu["event"]], {"other": c.id})
    if outcomes:  # what came of them, where the player will see it (not only in the chronicle)
        from .research import _notice

        _notice(state, "What came of this term's letters and visits:\n" + "\n".join(f"\u2022 {o}" for o in outcomes))


def _outcome(state: GameState, c: Character, before: tuple[int, float, float, float]) -> str:
    """One line for the player: what the interaction's handler logged, and how the friendship, the student's
    affinity and the player's own stress moved."""
    p = state.player
    n_log, fr, aff, st = before
    texts = [e.text for e in state.log[n_log:] if c.id in e.character_ids]
    line = " ".join(texts) or f"Nothing came of it with {c.name}."
    moved = []
    d_fr = friendship(state, p.id, c.id) - fr
    if abs(d_fr) >= 0.5:
        moved.append(f"friendship {d_fr:+.0f} (now {friendship(state, p.id, c.id):+.0f})")
    d_aff = c.affinity_to_advisor - aff
    if p.id in c.advisor_ids and abs(d_aff) >= 0.5:
        moved.append(f"{c.name.split()[0]}'s affinity to you {d_aff:+.0f}")
    d_st = p.stress - st
    if abs(d_st) >= 0.5:
        moved.append(f"your stress {d_st:+.0f}")
    return line + (f" ({'; '.join(moved)})" if moved else "")


def _charm(c: Character) -> float:
    return c.stats_true.charm / 10.0


def _log(state: GameState, text: str, c: Character) -> None:
    state.add_log(text, kind="interaction", character_ids=[state.player_character_id, c.id])


def _hear_work(state: GameState, c: Character, *, reliability: float, mislead: bool = False) -> str | None:
    """Learn what ``c`` is working on, and how far along (as they tell it)."""
    p = state.player
    pr = state.problems.get(c.current_problem_id or "")
    if pr is None or pr.closed:
        knowledge.learn(state, c.id, "work", "problem", "nothing in particular", "letter", reliability=reliability)
        return None
    awareness.learn(state, p, pr, f"{c.name} tells you of a question")
    frac = pr.progress_true.get(c.id, 0.0) / pr.difficulty if pr.difficulty else 0.0
    if mislead:
        frac *= 0.4
    pr.progress_rumor[c.id] = round(min(0.99, frac), 3)
    knowledge.learn(state, c.id, "work", "problem", pr.name, "letter", reliability=reliability)
    return pr.name


def _write_to(state, content, idef, c, params, m):  # type: ignore[no-untyped-def]
    p = state.player
    change(state, p.id, c.id, idef.n("friendship") * m * _charm(p))
    what = _hear_work(state, c, reliability=0.8)
    if state.rng.bernoulli(idef.n("trait_chance")):
        knowledge.observe_some_trait(state, c, "letter", evidence=f"from {c.name}'s letters, {state.date.year}")
    _log(state, f"{p.name} writes to {c.name}" + (f", who is working on “{what}”." if what else "."), c)


def _ask_work(state, content, idef, c, params, m):  # type: ignore[no-untyped-def]
    p = state.player
    change(state, p.id, c.id, idef.n("friendship") * m * _charm(p))
    guarded = knowledge.has(c, "possessive") or knowledge.has(c, "jealous")
    mislead = guarded and state.rng.bernoulli(idef.n("mislead_chance"))
    what = _hear_work(state, c, reliability=0.4 if mislead else 0.85, mislead=mislead)
    _log(state, f"{c.name} answers {p.name}'s letter: " + (f"at work on “{what}”." if what else "nothing much in hand."), c)


def _share_result(state, content, idef, c, params, m):  # type: ignore[no-untyped-def]
    p = state.player
    f = state.findings.get(params.get("finding_id", ""))
    if f is None or not f.held:
        return
    pr = state.problems[f.problem_id]
    change(state, p.id, c.id, idef.n("friendship") * m * _charm(p))
    awareness.learn(state, c, pr)
    stress.choice(state, content, p, "share_result")
    _log(state, f"{p.name} shows {c.name} the result on “{pr.name}” before publishing it.", c)
    if (knowledge.has(c, "possessive") or knowledge.has(c, "jealous")) and state.rng.bernoulli(idef.n("race_chance")):
        c.current_problem_id = pr.id
        pr.progress_true[c.id] = max(pr.progress_true.get(c.id, 0.0), idef.n("race_head_start") * pr.difficulty)
        knowledge.observe(state, c, "possessive" if knowledge.has(c, "possessive") else "jealous", "letter",
                          evidence=f"raced you to print “{pr.name}”, {state.date.year}")


def _ask_recommendation(state, content, idef, c, params, m):  # type: ignore[no-untyped-def]
    p = state.player
    vac = next((v for v in state.vacancies if v.id == params.get("vacancy_id")), None)
    cand = state.characters.get(params.get("candidate_id", ""))
    if vac is None or cand is None:
        return
    from .appointments import chair_title, faculty_of

    weight = sum(max(0.0, friendship(state, c.id, fm.id)) for fm in faculty_of(state, vac.university_id) if fm.id != c.id)
    bonus = min(idef.n("lobby_max"), idef.n("lobby_base") + idef.n("lobby_per_faculty_friendship") * weight)
    vac.lobby[cand.id] = round(vac.lobby.get(cand.id, 0.0) + bonus, 3)
    _log(state, f"At {p.name}'s request, {c.name} writes to the faculty for {cand.name} "
                f"({chair_title(content, state, vac)}).", c)


def _gracious_letter(state, content, idef, c, params, m):  # type: ignore[no-untyped-def]
    p = state.player
    state.clear_flag(beaten_flag(c.id))
    change(state, p.id, c.id, idef.n("friendship") * m * _charm(p))
    stress.choice(state, content, p, "gracious_letter")
    won = 0
    for s in state.students_index().get(c.id, []):
        if s.affinity_to_advisor < idef.n("wavering_affinity"):
            change(state, p.id, s.id, idef.n("win_over_friendship"))
            won += 1
    _log(state, f"{p.name} writes graciously to {c.name}." + (f" Some of {c.name}'s students take note." if won else ""), c)


def _visit(state, content, idef, c, params, m):  # type: ignore[no-untyped-def]
    p = state.player
    change(state, p.id, c.id, (idef.n("friendship") * m + idef.n("friendship_flat")) * _charm(p))
    for _ in range(max(1, int(idef.n("facts", 2)) - 1)):
        knowledge.observe_some_trait(state, c, "visit", evidence=f"a visit, {state.date.year}")
    _hear_work(state, c, reliability=0.9)
    friends = sorted(((rel.friendship, key) for key, rel in state.relationships.items()
                      if c.id in key.split("|") and p.id not in key.split("|")), reverse=True)
    if friends:
        fr, key = friends[0]
        other = next(x for x in key.split("|") if x != c.id)
        if fr >= content.balance.relationships.friend_threshold:
            knowledge.learn(state, c.id, "relationship", f"friend:{other}", True, "visit")
        fr, key = friends[-1]
        other = next(x for x in key.split("|") if x != c.id)
        if fr <= content.balance.relationships.rival_threshold:
            knowledge.learn(state, c.id, "relationship", f"rival:{other}", True, "visit")
    _sharpen(state, content, c, months=1.0)
    knowledge.learn(state, c.id, "stat", "estimate_source", "visit", "visit")
    where = "at their university" if away(state, c) else "at home"
    _log(state, f"{p.name} visits {c.name} {where}.", c)
    if away(state, c):
        _chain(state, content, idef, c)


def _sharpen(state: GameState, content: Content, c: Character, months: float) -> None:
    """A first-hand look at someone's gifts: like a month of advising, for the estimate only."""
    eb = content.balance.estimates
    obs_sd = eb.observation_sd / math.sqrt(max(0.25, months))
    for s in ("insight", "rigor"):
        est = c.stats_estimate.get(s)
        if est is None:
            continue
        obs = c.stats_true.get(s) + state.rng.normal(0.0, obs_sd)
        mean, sd = F.bayes_update(est.mean, est.sd, obs, obs_sd, eb.sd_floor)
        est.mean, est.sd = round(mean, 3), round(sd, 3)


def _reconcile(state, content, idef, c, params, m):  # type: ignore[no-untyped-def]
    p = state.player
    chance = idef.n("base_chance") + idef.n("charm_per_point") * (p.stats_true.charm - 10)
    for t, v in idef.n("trait_mods", {}).items():
        if knowledge.has(c, t):
            chance += v
    stress.choice(state, content, p, "reconcile")
    rel = state.relationship(p.id, c.id)
    if state.rng.bernoulli(max(0.02, min(0.95, chance))):
        change(state, p.id, c.id, idef.n("success_friendship"))
        rel.history.append(f"reconciled ({state.date.year})")
        _log(state, f"{p.name} and {c.name} are reconciled.", c)
    else:
        change(state, p.id, c.id, idef.n("refusal_friendship"))
        rel.history.append(f"refused a reconciliation ({state.date.year})")
        for t in ("vain", "combative", "stubborn"):
            knowledge.observe(state, c, t, "visit", evidence=f"refused to be reconciled, {state.date.year}")
        _log(state, f"{c.name} rebuffs {p.name}'s overture.", c)


def _talk_future(state, content, idef, c, params, m):  # type: ignore[no-untyped-def]
    p = state.player
    c.affinity_to_advisor = round(min(100.0, c.affinity_to_advisor + idef.n("affinity")), 3)
    hope = ("a chair, and soon" if knowledge.has(c, "ambitious") else "a quiet post and time to work"
            if knowledge.has(c, "contented") else "to finish, and then see")
    knowledge.learn(state, c.id, "mood", "hopes", hope, "advised")
    knowledge.learn(state, c.id, "mood", "doubts", stress.word(content, c), "advised")
    if state.rng.bernoulli(idef.n("hidden_trait_chance")):
        knowledge.observe_some_trait(state, c, "advised", evidence=f"a long talk, {state.date.year}", include_hidden=True)
    _log(state, f"{p.name} talks with {c.name} about the future.", c)


def _mentor_closely(state, content, idef, c, params, m):  # type: ignore[no-untyped-def]
    from .advising import advise_student

    advise_student(state, content, state.player, c, m * idef.n("efficiency", 1.0))
    _log(state, f"{state.player.name} gives {c.name} close attention this term.", c)
    _chain(state, content, idef, c)


def _chain(state: GameState, content: Content, idef: InteractionDef, c: Character) -> None:
    """D5.2: an Invest interaction may start an event chain for the pair."""
    ev = idef.n("chain_event", None)
    if ev and ev in content.events and state.rng.bernoulli(float(idef.n("chain_chance"))):
        dyads.schedule(state, ev, 1, {"other": c.id}, {})


def _ask_wants(state, content, idef, c, params, m):  # type: ignore[no-untyped-def]
    p = state.player
    c.affinity_to_advisor = round(min(100.0, c.affinity_to_advisor + idef.n("affinity")), 3)
    traits = set(c.traits) | set(c.hidden_traits)
    want = ("a chair, and soon" if "ambitious" in traits else "a quiet post and time to work" if "contented" in traits
            else "your good opinion" if "devoted" in traits else "to be left to work in peace" if "solitary" in traits
            else "to finish, and then see")
    knowledge.learn(state, c.id, "mood", "hopes", want, "advised")
    _log(state, f"{c.name} tells {p.name} what they want: {want}.", c)


def _gift(state, content, idef, c, params, m):  # type: ignore[no-untyped-def]
    p = state.player
    amount = float(idef.n("amount"))
    if p.money < amount:
        _log(state, f"{p.name} could not afford the gift to {c.name}.", c)
        return
    p.money = round(p.money - amount, 2)
    c.money = round(c.money + amount, 2)
    change(state, p.id, c.id, idef.n("friendship"))
    if c.position == Position.STUDENT and p.id in c.advisor_ids:
        c.affinity_to_advisor = round(min(100.0, c.affinity_to_advisor + idef.n("affinity")), 3)
        stress.add(state, content, c, -idef.n("stress_relief"), "a gift from their teacher")
    _log(state, f"{p.name} helps {c.name} with {amount:.0f} marks.", c)


def _host_evening(state, content, idef, c, params, m):  # type: ignore[no-untyped-def]
    p = state.player
    change(state, p.id, c.id, idef.n("friendship") * m * _charm(p))
    mx = content.balance.advising.affinity_max
    for s in state.students_index().get(p.id, []):
        if s.id != c.id:
            change(state, s.id, c.id, idef.n("students_friendship"))
        s.affinity_to_advisor = round(min(mx, s.affinity_to_advisor + idef.n("students_affinity")), 3)
    _log(state, f"{p.name} has {c.name} and the seminar to supper; the argument goes on past midnight.", c)
    _chain(state, content, idef, c)


def _write_author(state, content, idef, c, params, m):  # type: ignore[no-untyped-def]
    from .doubt import _author_choice, respond

    f = _doubted(state, content, c)
    if f is None:
        return
    p = state.player
    from .doubt import doubt_of

    mine = doubt_of(state, f, p)
    if mine is not None:
        mine.acted = True
    _log(state, f"{p.name} writes privately to {c.name} about “{state.problems[f.problem_id].name}”.", c)
    respond(state, content, c, f, p, _author_choice(state, content, c, f, public=False))


def _lure_student(state, content, idef, c, params, m):  # type: ignore[no-untyped-def]
    p = state.player
    old = state.characters.get(c.advisor_ids[0]) if c.advisor_ids else None
    chance = (idef.n("base_chance") + idef.n("disaffection_weight") * (50 - c.affinity_to_advisor)
              + idef.n("prestige_weight") * (p.prestige - (old.prestige if old else 0.0)))
    if state.rng.bernoulli(max(0.02, min(0.9, chance))):
        c.advisor_ids = [p.id]
        c.university_id = p.university_id
        c.affinity_to_advisor = 30.0
        c.chosen_by_player = True
        c.months_advised_by_player = 0.0
        if old is not None and old.alive:
            change(state, p.id, old.id, idef.n("advisor_friendship"))
            state.relationship(p.id, old.id).history.append(f"lured away {c.name} ({state.date.year})")
        _log(state, f"{c.name} leaves {old.name if old else 'their teacher'} to finish with {p.name}.", c)
        return
    if old is not None and old.alive and state.rng.bernoulli(idef.n("noticed_chance")):
        change(state, p.id, old.id, idef.n("failed_friendship"))
        state.relationship(p.id, old.id).history.append(f"tried to lure away {c.name} ({state.date.year})")
        _log(state, f"{c.name} stays with {old.name}, who hears that {p.name} tried to lure them away.", c)
    else:
        _log(state, f"{c.name} stays with {old.name if old else 'their teacher'}.", c)


def _lobby_against(state, content, idef, c, params, m):  # type: ignore[no-untyped-def]
    p = state.player
    vac = next((v for v in state.vacancies if v.id == params.get("vacancy_id")), None)
    if vac is None:
        return
    vac.lobby[c.id] = round(vac.lobby.get(c.id, 0.0) + idef.n("lobby") * (1.0 + p.influence / 10.0), 3)
    stress.choice(state, content, p, "lobby_against")
    noticed = idef.n("noticed_base") - idef.n("noticed_per_respectability") * p.stats_true.respectability
    if state.rng.bernoulli(max(0.02, noticed)):
        change(state, p.id, c.id, idef.n("noticed_friendship"))
        state.relationship(p.id, c.id).history.append(f"lobbied against them ({state.date.year})")
        _log(state, f"{c.name} learns that {p.name} lobbied against them.", c)
    else:
        _log(state, f"{p.name} quietly lobbies against {c.name}.", c)


HANDLERS = {
    "write_to": _write_to, "ask_work": _ask_work, "share_result": _share_result,
    "ask_recommendation": _ask_recommendation, "gracious_letter": _gracious_letter, "visit": _visit,
    "reconcile": _reconcile, "talk_future": _talk_future, "mentor_closely": _mentor_closely,
    "lure_student": _lure_student, "lobby_against": _lobby_against,
    "ask_wants": _ask_wants, "gift": _gift, "host_evening": _host_evening, "write_author": _write_author,  # D5.2
}


# --- the world comes to you ---------------------------------------------------------------------


def npc_year_end(state: GameState, content: Content) -> None:
    """Friends visit; friends who are candidates ask for a letter; a rival professor lures a disaffected student."""
    p = state.player
    if not p.alive or stress.in_episode(state, p):
        return
    n = content.interactions.npc
    rng = state.rng
    for key in sorted(state.relationships):
        a, b = key.split("|")
        if p.id not in (a, b):
            continue
        c = state.characters.get(b if a == p.id else a)
        if c is None or not c.alive or c.position not in ACADEMIC:
            continue
        if state.relationships[key].friendship >= n.get("visit_min_friendship", 30) and rng.bernoulli(n.get("visit_chance", 0)):
            change(state, p.id, c.id, n.get("visit_friendship", 5))
            knowledge.observe_some_trait(state, c, "visit", evidence=f"their visit, {state.date.year}")
            _log(state, f"{c.name} visits {p.name}.", c)
    # Requests for a letter.
    asked = 0
    for vac in sorted(state.vacancies, key=lambda v: v.id):
        if vac.university_id == p.university_id or asked:
            continue
        for cid in vac.candidate_ids:
            c = state.characters.get(cid)
            if (c is None or c.id == p.id or not c.alive
                    or friendship(state, p.id, c.id) < n.get("ask_min_friendship", 30)):
                continue
            if rng.bernoulli(n.get("ask_recommendation_chance", 0)):
                _npc_asks(state, content, c, vac)
                asked += 1
                break
    # Lures.
    for s in sorted(state.students_index().get(p.id, []), key=lambda x: x.id):
        if s.affinity_to_advisor >= n.get("lure_max_affinity", 25) or not rng.bernoulli(n.get("lure_chance", 0)):
            continue
        rivals = sorted(
            (c for c in state.living_characters()
             if c.position == Position.ORDINARIUS and c.id != p.id and c.discipline_id == s.discipline_id
             and knowledge.has(c, "ambitious")),
            key=lambda c: (-c.prestige, c.id))
        if not rivals:
            continue
        r = rivals[0]
        s.advisor_ids = [r.id]
        s.university_id = r.university_id
        s.affinity_to_advisor = 30.0
        s.chosen_by_player = False
        change(state, p.id, r.id, -20.0)
        state.relationship(p.id, r.id).history.append(f"lured away {s.name} ({state.date.year})")
        knowledge.observe(state, r, "ambitious", "public", evidence=f"lured away your student {s.name}, {state.date.year}")
        from .research import _notice

        state.add_log(f"{s.name} leaves {p.name} to finish with {r.name}.", kind="student", character_ids=[s.id, p.id, r.id])
        _notice(state, f"{r.name} has lured away your student {s.name}, who had grown distant from you.")


def _npc_asks(state: GameState, content: Content, c: Character, vac) -> None:  # type: ignore[no-untyped-def]
    from .appointments import chair_title

    idef = content.interactions.interactions["ask_recommendation"]
    open_decision(
        state, NPC_REQUEST,
        f"{c.name} is a candidate for {chair_title(content, state, vac)} and asks whether you would write to the "
        f"faculty on their behalf.",
        [DecisionOption(id="write", label=f"Write for {c.name} (half a month of correspondence next term)"),
         DecisionOption(id="decline", label="Decline, politely")],
        character_id=state.player_character_id,
        payload={"vacancy_id": vac.id, "candidate_id": c.id, "lobby": idef.n("lobby_base") + 10},
    )


@register_resolver(NPC_REQUEST)
def _resolve_npc_request(state: GameState, content: Content, d, option_id: str) -> None:  # type: ignore[no-untyped-def]
    from ..model import MonthDemand

    p = state.player
    c = state.characters.get(d.payload["candidate_id"])
    vac = next((v for v in state.vacancies if v.id == d.payload["vacancy_id"]), None)
    if c is None:
        return
    if option_id == "write":
        if vac is not None:
            vac.lobby[c.id] = round(vac.lobby.get(c.id, 0.0) + float(d.payload.get("lobby", 10)), 3)
        change(state, p.id, c.id, 8.0)
        state.month_demands.append(MonthDemand(pool="correspond", months=0.5, until_term=state.until(1),
                                               reason=f"a letter for {c.name}"))
        _log(state, f"{p.name} writes on {c.name}'s behalf.", c)
    else:
        change(state, p.id, c.id, -5.0)
