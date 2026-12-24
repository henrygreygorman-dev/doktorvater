"""The event system (07, 08 "Ledger and shattering events").

Events are data (``content/events.yaml``). Each one has:

- a **trigger**: a year window and terms, a chance per term, once or
  recurring, or a **hook** that a system fires (a near-tie, a death, a
  refutation, a ministry overriding a faculty);
- **roles**: characters (or findings) chosen by a selector and a filter,
  for instance a student the player has invested in, or the faculty's
  displaced candidate; any role that can't be filled cancels the event;
- **conditions** on roles and on the world;
- **effects** when it fires, and **options** with their own effects.

The player faces options through a decision. NPCs facing the same choice
decide by their temperament (``npc_weight`` and ``npc_mods``). Headless
policies are offered the choice the player character's own temperament
would make, in the decision's payload.

Shattering events have no options and stop everything: the screen is the
event. The UI reports whether the player looked away.

Effects are interpreted here; the list of known effect types lives in
``content.EFFECT_TYPES`` so content can be validated on load.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from ..calendar import Term
from ..content import Content, EventDef, EventOptionDef, RoleDef
from ..decisions import open_decision, register_resolver
from ..model import Character, DecisionOption, Finding, GameState, LedgerEntry, Position, StatModifier
from . import currents, lifecycle
from .lineage import current_students, descendants
from .relationships import change as change_friendship
from .relationships import friendship

EVENT = "event"
SHATTERING = "shattering"
SEEN = "seen"
LOOKED_AWAY = "looked_away"

ACADEMIC = (Position.PRIVATDOZENT, Position.EXTRAORDINARIUS, Position.ORDINARIUS, Position.EMERITUS)
TERM_NAMES = {Term.WINTER: "winter", Term.SUMMER: "summer", Term.VACATION: "vacation"}


@dataclass
class Ctx:
    event: EventDef
    roles: dict[str, str]
    data: dict[str, Any] = field(default_factory=dict)
    target_id: str | None = None

    def with_target(self, target_id: str) -> Ctx:
        return Ctx(self.event, self.roles, self.data, target_id)


# --- who is who --------------------------------------------------------------------------------------


def _lineage_ids(state: GameState) -> set[str]:
    return {e.character_id for e in descendants(state, state.lineage_root_id)}


def investment(state: GameState, content: Content, c: Character, lineage: set[str] | None = None) -> float:
    """How much the player has put into someone: the weight for choosing whom a shattering event takes."""
    eb = content.balance.events
    lineage = _lineage_ids(state) if lineage is None else lineage
    w = 0.0
    if c.id in lineage:
        w += eb.investment_lineage
    w += c.months_advised_by_player * eb.investment_per_month_advised
    if c.chosen_by_player:
        w += eb.investment_chosen
    if c.id in state.player_history:
        w += eb.investment_played
    if state.player.alive:
        w += max(0.0, friendship(state, state.player_character_id, c.id) / 40.0) * eb.investment_friend
    return w


def _polity(state: GameState, c: Character) -> str | None:
    return state.universities[c.university_id].state if c.university_id else None


def has_trait(c: Character, trait: str) -> bool:
    return trait in c.traits or trait in c.hidden_traits


def matches(state: GameState, content: Content, c: Character, where: dict[str, Any]) -> bool:
    """A character filter, as written in content."""
    year = state.date.year
    for key, want in where.items():
        if key == "sex" and c.sex not in want:
            return False
        if key == "religion" and c.registered_religion not in want:
            return False
        if key == "not_religion" and c.registered_religion in want:
            return False
        if key == "origin" and c.origin not in want:
            return False
        if key == "not_origin" and c.origin in want:
            return False
        if key == "background" and c.background not in want:
            return False
        if key == "position" and c.position.value not in want:
            return False
        if key == "university" and c.university_id not in want:
            return False
        if key == "polity" and _polity(state, c) not in want:
            return False
        if key == "discipline" and c.discipline_id not in want:
            return False
        if key == "ideology" and c.ideology not in want:
            return False
        if key == "min_age" and c.age(year) < want:
            return False
        if key == "max_age" and c.age(year) > want:
            return False
        if key == "trait" and not has_trait(c, want):
            return False
        if key == "not_trait" and has_trait(c, want):
            return False
        if key == "min_affinity" and c.affinity_to_advisor < want:
            return False
        if key == "max_affinity" and c.affinity_to_advisor > want:
            return False
        if key == "min_prestige" and c.prestige < want:
            return False
        if key == "min_friendship" and friendship(state, state.player_character_id, c.id) < want:
            return False
        if key == "max_friendship" and friendship(state, state.player_character_id, c.id) > want:
            return False
        if key == "max_terms_enrolled" and (c.enrolled_term is None or state.date.index - c.enrolled_term > want):
            return False
        if key == "player_student" and (state.player_character_id in c.advisor_ids) != want:
            return False
        if key == "is_player" and (c.id == state.player_character_id) != want:
            return False
        if key == "in_lineage" and (c.id in _lineage_ids(state)) != want:
            return False
        if key == "has_doctorate" and (c.doctorate_term is not None) != want:
            return False
        if key == "min_conviction" and c.conviction < want:
            return False
        if key == "mark" and want not in c.marks:
            return False
        if key == "not_mark" and want in c.marks:
            return False
        if key == "same_discipline_as_player" and (c.discipline_id == state.player.discipline_id) != want:
            return False
        if key == "in_field" and (c.fieldwork_until is not None) != want:  # D5.4
            return False
        if key == "min_romantic" and c.romantic_axis < want:
            return False
        if key == "max_romantic" and c.romantic_axis > want:
            return False
        if key == "same_university_as_player" and (
            (state.player.university_id is not None and c.university_id == state.player.university_id) != want
        ):
            return False
    return True


def _finding_matches(state: GameState, f: Finding, where: dict[str, Any]) -> bool:
    for key, want in where.items():
        if key == "min_years_published":
            if f.published_term is None or (state.date.index - f.published_term) / 3 < want:
                return False
        if key == "sound" and f.sound_true != want:
            return False
        if key == "not_refuted" and f.refuted == want:
            return False
        if key == "max_estimate_ratio" and f.importance_estimate > want * f.importance_true:
            return False
    return True


def _select(state: GameState, content: Content, rd: RoleDef, roles: dict[str, str]) -> list[Any]:
    """Candidates for a role, in a deterministic order."""
    p = state.player
    s = rd.select
    if s == "player":
        return [p] if p.alive else []
    if s == "player_student":
        return current_students(state, p.id) if p.alive else []
    if s == "lineage":
        ids = _lineage_ids(state)
        return [state.characters[i] for i in sorted(ids) if state.characters[i].alive and i != p.id]
    if s == "invested":
        ids = _lineage_ids(state) | {c.id for c in current_students(state, p.id)}
        ids |= {
            k2 for k in state.relationships
            for k2 in k.split("|") if p.id in k.split("|") and k2 != p.id
        }
        return [state.characters[i] for i in sorted(ids) if i in state.characters and state.characters[i].alive and i != p.id]
    if s == "academic":
        return [c for c in state.living_characters() if c.position in ACADEMIC]
    if s == "any":
        return state.living_characters()
    if s == "colleague":
        if p.university_id is None:
            return []
        return [c for c in state.living_characters()
                if c.university_id == p.university_id and c.position in ACADEMIC and c.id != p.id]
    if s == "faculty_member":
        if p.university_id is None:
            return []
        return [c for c in state.living_characters()
                if c.university_id == p.university_id and c.position == Position.ORDINARIUS and c.id != p.id]
    if s == "rival":
        th = content.balance.relationships.rival_threshold
        return [c for c in state.living_characters() if c.id != p.id and friendship(state, p.id, c.id) <= th]
    if s == "advisor_of":
        who = state.characters.get(roles.get(rd.of or "", ""))
        if who is None:
            return []
        return [state.characters[a] for a in who.advisor_ids if a in state.characters and state.characters[a].alive][:1]
    if s == "students_of":
        who = state.characters.get(roles.get(rd.of or "", ""))
        return current_students(state, who.id) if who is not None else []
    if s == "lineage_finding":
        ids = _lineage_ids(state)
        return [f for _, f in sorted(state.findings.items())
                if f.published and any(a.character_id in ids for a in f.authors)]
    raise ValueError(f"unknown selector {s!r}")


def _weight(state: GameState, content: Content, x: Any, how: str, lineage: set[str]) -> float:
    if how == "investment" and isinstance(x, Character):
        return investment(state, content, x, lineage)
    if how == "prestige" and isinstance(x, Character):
        return max(0.1, x.prestige)
    return 1.0


def _fill_role(state: GameState, content: Content, rd: RoleDef, roles: dict[str, str]) -> str | None:
    taken = set(roles.values())
    pool = [x for x in _select(state, content, rd, roles) if x.id not in taken]
    if rd.select == "lineage_finding":
        pool = [f for f in pool if _finding_matches(state, f, rd.where)]
    else:
        pool = [c for c in pool if matches(state, content, c, rd.where)]
    if not pool:
        return None
    lineage = _lineage_ids(state) if rd.weight == "investment" else set()
    weights = [_weight(state, content, x, rd.weight, lineage) for x in pool]
    if sum(weights) <= 0:
        return None
    return state.rng.weighted_choice(pool, weights).id


def _role_matches(state: GameState, content: Content, rd: RoleDef, xid: str) -> bool:
    if xid in state.findings:
        return _finding_matches(state, state.findings[xid], rd.where)
    c = state.characters.get(xid)
    return c is not None and matches(state, content, c, rd.where)


def _conditions_hold(state: GameState, content: Content, ev: EventDef, ctx: Ctx) -> bool:
    for cond in ev.conditions:
        cond = dict(cond)
        role = cond.pop("role", None)
        if role is not None:
            c = _char(state, ctx, role)
            if c is None or not matches(state, content, c, cond):
                return False
            continue
        for key, want in cond.items():
            if key == "flag" and not state.has_flag(want):
                return False
            if key == "not_flag" and state.has_flag(want):
                return False
            if key == "lineage_has_discipline":
                ids = _lineage_ids(state)
                if not any(state.characters[i].alive and state.characters[i].discipline_id in want for i in ids):
                    return False
            if key == "player_academic" and (state.player.position in ACADEMIC) != want:
                return False
            if key == "player_alive" and state.player.alive != want:
                return False
            if key == "figure_near":  # D2: a figure within reach of the player's university this year
                from .culture import figure_near

                if not figure_near(content, want, state.date.year, state.player.university_id):
                    return False
            if key == "figure_alive":
                from .culture import figure_active

                if not figure_active(content, want, state.date.year):
                    return False
            if key == "player_discipline" and state.player.discipline_id not in want:
                return False
            if key == "player_at_data_university" and (
                (state.player.alive and state.player.university_id == ctx.data.get("university")) != want
            ):
                return False
    return True


# --- text -------------------------------------------------------------------------------------------------


class _Fmt(dict):
    def __missing__(self, key: str) -> str:
        return "{" + key + "}"


def _pronouns(c: Character) -> dict[str, str]:
    f = c.sex == "female"
    return {"he": "she" if f else "he", "He": "She" if f else "He", "his": "her" if f else "his",
            "him": "her" if f else "him", "His": "Her" if f else "His"}


def fmt(state: GameState, content: Content, text: str, ctx: Ctx) -> str:
    vals = _Fmt(year=state.date.year)
    roles = dict(ctx.roles)
    if state.player_character_id in state.characters:
        roles.setdefault("player", state.player_character_id)
    if ctx.target_id:
        roles["target"] = ctx.target_id
    for name, xid in roles.items():
        if xid in state.findings:
            f = state.findings[xid]
            vals[name] = state.problems[f.problem_id].name
            names = [state.characters[a.character_id].name for a in f.authors if a.character_id in state.characters]
            vals[f"{name}_authors"] = " and ".join(names)
            continue
        c = state.characters.get(xid)
        if c is None:
            continue
        vals[name] = c.name
        vals[f"{name}_age"] = c.age(c.death_year if c.death_year is not None else state.date.year)
        vals[f"{name}_university"] = state.universities[c.university_id].name if c.university_id else "no university"
        vals[f"{name}_discipline"] = content.disciplines[c.discipline_id].name
        for k, v in _pronouns(c).items():
            vals[f"{name}_{k}"] = v
    for k, v in ctx.data.items():
        if isinstance(v, (str, int, float)):
            vals.setdefault(k, v)
            if isinstance(v, str) and v in state.universities:
                vals[f"{k}_name"] = state.universities[v].name
    return text.strip().format_map(vals)


# --- effects ------------------------------------------------------------------------------------------------


def _char(state: GameState, ctx: Ctx, role: str) -> Character | None:
    if role == "target":
        xid = ctx.target_id
    elif role == "player":
        xid = state.player_character_id
    else:
        xid = ctx.roles.get(role)
    return state.characters.get(xid or "")


def _amount(e: dict[str, Any], ctx: Ctx, c: Character | None) -> float:
    a = float(e.get("amount", 0.0))
    scale = e.get("scale")
    if scale == "conviction" and c is not None:
        a *= c.conviction
    elif scale == "low_conviction" and c is not None:
        a *= 1.0 - c.conviction
    elif scale:
        a *= float(ctx.data.get(scale, 1.0))
    return a


def _group(state: GameState, content: Content, spec: dict[str, Any], ctx: Ctx) -> list[Character]:
    rd = RoleDef(select=spec.get("select", "academic"), where=spec.get("where", {}), of=spec.get("of"))
    roles = {**ctx.roles, "target": ctx.target_id or ""}
    return [c for c in _select(state, content, rd, roles) if matches(state, content, c, rd.where)]


def set_stat(state: GameState, content: Content, c: Character, stat: str, amount: float,
             terms: int | None = None, reason: str = "") -> None:
    lo, hi = content.balance.stats.min, content.balance.stats.max
    before = c.stats_true.get(stat)
    after = min(hi, max(lo, before + amount))
    c.stats_true.set(stat, round(after, 2))
    if terms:
        c.modifiers.append(StatModifier(stat=stat, delta=round(after - before, 2),
                                        until_term=state.until(int(terms)), reason=reason))


def add_ledger(state: GameState, c: Character, kind: str, text: str, affected: list[str],
               magnitude: float | None = None, finding_ids: list[str] | None = None, revealed: bool = True,
               source: str | None = None) -> None:
    """``source``: the event or decision that produced the entry; the Reckoning groups omissions by it."""
    state.ledger.append(LedgerEntry(
        id=state.new_id("l"), term=state.date.index, character_id=c.id, kind=kind, text=text,  # type: ignore[arg-type]
        affected_ids=sorted(set(affected) - {c.id}), magnitude=magnitude,
        source_finding_ids=finding_ids or [], revealed=revealed, source_event_id=source,
    ))


def reveal_trait(state: GameState, content: Content, c: Character, trait: str) -> None:
    if trait in c.hidden_traits:
        c.hidden_traits.remove(trait)
        c.traits.append(trait)
        state.add_log(f"{c.name} turns out to be {content.traits[trait].name.lower()}.", kind="trait",
                      character_ids=[c.id])
        from . import knowledge

        knowledge.observe(state, c, trait, "public", evidence=f"shown in a crisis, {state.date.year}")


def apply_effects(state: GameState, content: Content, effects: list[dict[str, Any]], ctx: Ctx) -> None:
    for e in effects:
        _apply(state, content, e, ctx)


def _apply(state: GameState, content: Content, e: dict[str, Any], ctx: Ctx) -> None:  # noqa: C901
    from . import appointments, research, students  # these import this module's neighbours

    t = e["type"]
    rng = state.rng
    role = e.get("role", "target")
    if "where" in e and t not in ("students_affinity",):
        who = _char(state, ctx, role)
        if who is None or not matches(state, content, who, e["where"]):
            return

    # Branching first: they don't need a character.
    if t == "chance":
        branch = "then" if rng.bernoulli(float(e["p"])) else "else"
        apply_effects(state, content, e.get(branch, []), ctx)
        return
    if t == "check":
        c = _char(state, ctx, role)
        stat = e["stat"]
        if c is None:
            return
        if stat == "affinity":
            value = c.affinity_to_advisor
        elif stat == "prestige":
            value = c.prestige
        else:
            value = c.stats_true.get(stat)
        p = 1.0 / (1.0 + math.exp(-(value - float(e["difficulty"])) / float(e.get("scale", 2.0))))
        branch = "then" if rng.bernoulli(p) else "else"
        apply_effects(state, content, e.get(branch, []), ctx)
        return
    if t == "if_sound":
        f = state.findings.get(ctx.roles.get(e.get("finding", "finding"), ""))
        if f is not None:
            apply_effects(state, content, e.get("then" if f.sound_true else "else", []), ctx)
        return
    if t == "flag":
        if "set" in e:
            state.add_flag(e["set"])
        if "set_data" in e and ctx.data.get(e["set_data"]):  # a flag named by the hook, e.g. per candidate
            state.add_flag(str(ctx.data[e["set_data"]]))
        if "clear" in e:
            state.clear_flag(e["clear"])
        return
    if t == "set_polity":
        state.universities[e["university"]].state = e["polity"]
        return
    if t == "log":
        c = _char(state, ctx, role)
        state.add_log(fmt(state, content, e["text"], ctx), kind=e.get("kind", "event"),
                      character_ids=[c.id] if c else [])
        return
    if t == "notice":
        if state.player.alive:
            research._notice(state, fmt(state, content, e["text"], ctx))
        return
    if t == "vindicate":
        _vindicate(state, content, state.findings.get(ctx.roles.get(e.get("finding", "finding"), "")), e)
        return
    if t == "patron":  # D2.4: a patron figure takes notice of the target (or the player)
        from .culture import take_up

        who = _char(state, ctx, role)
        if who is not None:
            take_up(state, content, who, e["figure"], float(e.get("amount", 40.0)))
        return
    if t == "fodder":  # D2.3: an encounter turns a mind to a program
        from .culture import fodder

        who = _char(state, ctx, role)
        if who is not None:
            for prog in e.get("programs", [e.get("program")]):
                if prog in content.programs:
                    fodder(state, content, who, prog, int(e.get("n", 2)))
        return
    if t == "chain":  # D5.2: the next step, some terms later, for the same people
        from .dyads import schedule

        if rng.bernoulli(float(e.get("p", 1.0))):
            schedule(state, e["event"], int(e.get("terms", 1)), ctx.roles, ctx.data)
        return
    if t == "heat":  # D1: an event warms (or cools) a current
        cid = ctx.data.get("current") if e["current"] == "$current" else e["current"]
        if cid in content.currents:
            currents.add_heat(state, cid, float(e.get("amount", 10.0)))
        return

    c = _char(state, ctx, role)
    if c is None:
        return
    if t in ("prestige", "favor", "influence", "money"):
        cur = getattr(c, t)
        new = cur * float(e["multiply"]) if "multiply" in e else cur + _amount(e, ctx, c)
        if t in ("favor", "influence"):
            new = max(0.0, new)
        setattr(c, t, round(new, 2))
    elif t == "stat":
        set_stat(state, content, c, e["stat"], _amount(e, ctx, c), e.get("terms"), reason=ctx.event.id)
    elif t == "conviction":
        c.conviction = round(min(1.0, max(0.0, c.conviction + _amount(e, ctx, c))), 3)
    elif t == "romantic":
        c.romantic_axis = round(min(1.0, max(-1.0, c.romantic_axis + _amount(e, ctx, c))), 3)
    elif t == "ideology":
        ide = content.ideologies[e["to"]]
        if ide.religions is None or c.registered_religion in ide.religions:
            c.ideology = ide.id
    elif t == "affinity":
        mx = content.balance.advising.affinity_max
        c.affinity_to_advisor = round(min(mx, max(0.0, c.affinity_to_advisor + _amount(e, ctx, c))), 2)
    elif t == "students_affinity":
        mx = content.balance.advising.affinity_max
        by = e.get("by_ideology", {})
        for s in current_students(state, c.id):
            if not matches(state, content, s, e.get("where", {})):
                continue
            d = _amount(e, ctx, c) + float(by.get(s.ideology, 0.0))
            s.affinity_to_advisor = round(min(mx, max(0.0, s.affinity_to_advisor + d)), 2)
    elif t == "friendship":
        others: list[Character] = []
        if "with_role" in e:
            o = _char(state, ctx, e["with_role"])
            others = [o] if o is not None else []
        if "with" in e:
            others += _group(state, content, e["with"], ctx)
        for o in others:
            if o.id != c.id:
                change_friendship(state, c.id, o.id, _amount(e, ctx, c))
    elif t == "trait":
        if "reveal" in e:
            reveal_trait(state, content, c, e["reveal"])
        if "add" in e and not has_trait(c, e["add"]):
            opp = content.traits[e["add"]].opposite
            for lst in (c.traits, c.hidden_traits):
                if opp in lst:
                    lst.remove(opp)
            c.traits.append(e["add"])
        if "remove" in e:
            for lst in (c.traits, c.hidden_traits):
                if e["remove"] in lst:
                    lst.remove(e["remove"])
    elif t in ("move", "campaign"):  # D7: a move to a refuge; a campaign spares or dismisses someone
        from . import campaigns

        k = campaigns.get(content, str(ctx.data.get("campaign", "")))
        if t == "move":
            to = e.get("to", "exits")
            uid = campaigns.refuge_for(state, content, k, c, None if to == "exits" else list(to))
            if uid is not None:
                campaigns.move_to(state, content, c, uid, k)
            elif e.get("or_dismiss"):
                campaigns.dismiss(state, content, c, k)
            else:
                state.add_log(f"{c.name} finds no place abroad and stays.", kind="career", character_ids=[c.id])
        elif e.get("action") == "dismiss":
            campaigns.dismiss(state, content, c, k)
        elif k is not None:  # spare: the campaign is done with them
            campaigns.set_mark(state, k.id, c, campaigns.DONE)
    elif t == "dismiss":
        from . import stress

        stress.circumstance(state, content, c, "dismissed", "dismissal")
        lifecycle.vacate_positions(state, c)
        c.position = Position.NONE
        c.university_id = None
        if c.career_id is None and c.id != state.player_character_id:
            from .careers import pick_occupation

            c.occupation = pick_occupation(state, content, c)
        state.add_log(fmt(state, content, e.get("text", "{target} is dismissed."), ctx.with_target(c.id)),
                      kind="career", character_ids=[c.id])
    elif t == "die":
        if c.alive:
            lifecycle.die(state, content, c, cause=fmt(state, content, e.get("cause", "has died"), ctx))
    elif t == "leave_academia":
        students.leave_academia(state, c, fmt(state, content, e.get("how", "leaves academia"), ctx), content=content)
    elif t == "ledger":
        affected = [x.id for r in e.get("affected", []) if (x := _char(state, ctx, r)) is not None]
        if "affected_select" in e:
            affected += [x.id for x in _group(state, content, e["affected_select"], ctx)]
        finding_ids = [ctx.roles[r] for r in e.get("findings", []) if r in ctx.roles]
        add_ledger(state, c, e["kind"], fmt(state, content, e["text"], ctx.with_target(c.id)), affected,
                   e.get("magnitude"), finding_ids, e.get("revealed", True), source=ctx.event.id)
    elif t == "mark":
        if e["add"] not in c.marks:
            c.marks.append(e["add"])
    elif t == "convert":
        c.registered_religion = e.get("to", "protestant")
        ide = content.ideologies.get(c.ideology)
        if ide is not None and ide.religions is not None and c.registered_religion not in ide.religions:
            c.ideology = "conservative"
    elif t == "appoint":
        vac = next((v for v in state.vacancies if v.id == ctx.data.get("vacancy_id")), None)
        if vac is not None:
            target = state.characters.get(ctx.target_id or "")
            if target is not None and target.id != c.id and target.id not in vac.declined_ids:
                vac.declined_ids.append(target.id)  # they stood aside for someone else
            if c.alive and not appointments.appointed_this_term(state, c):
                appointments.appoint(state, content, c, vac)
            else:
                vac.imposed_id = None  # gone, or placed elsewhere this term: the faculty chooses again
    elif t == "lobby":
        vac = next((v for v in state.vacancies if v.id == ctx.data.get("vacancy_id")), None)
        if vac is not None:
            vac.lobby[c.id] = round(vac.lobby.get(c.id, 0.0) + _amount(e, ctx, c), 3)
    elif t == "stress":
        from . import stress

        stress.add(state, content, c, _amount(e, ctx, c), fmt(state, content, e.get("reason", ev_title(ctx)), ctx))
    elif t == "demand_months":
        # An event claims months from one of the player's pools for some terms (a colleague's lectures to cover).
        from ..model import MonthDemand

        state.month_demands.append(MonthDemand(
            pool=e["pool"], months=float(e["months"]), until_term=state.until(int(e.get("terms", 1))),
            reason=fmt(state, content, e.get("reason", ev_title(ctx)), ctx)))
    elif t == "reassign_students":
        # The target's doctoral students go to another role's care (quietly).
        to = _char(state, ctx, e["to"])
        if to is not None and to.alive:
            for s in sorted(state.students_index().get(c.id, []), key=lambda x: x.id):
                s.advisor_ids = [to.id]
                s.university_id = to.university_id
                s.affinity_to_advisor = float(e.get("affinity", 30.0))
                s.chosen_by_player = to.id == state.player_character_id
                state.add_log(f"{s.name} goes on with {to.name}.", kind="student", character_ids=[s.id, to.id])
    elif t in ("fieldwork_progress", "end_fieldwork", "fieldwork_find"):
        from . import fieldwork

        if c.fieldwork_until is None:
            return
        if t == "fieldwork_progress":
            fieldwork.add_progress(state, c, float(e["share"]))
        elif t == "fieldwork_find":
            fieldwork.find(state, content, c, anomaly=bool(e.get("anomaly", False)), told=bool(e.get("told", False)))
        else:
            lead = state.characters.get(c.fieldwork_leader_id or "") or c
            fieldwork.end(state, content, lead, fmt(state, content, e.get("why", ""), ctx) or None)
    elif t == "public":  # D1.4: the educated public's view of someone, by faction
        for fid, v in sorted(e.get("factions", {}).items()):
            currents.add_public(content, c, fid, float(v) * currents.stature(c))
    elif t == "change_advisor":
        to = _char(state, ctx, e["to"])
        if to is not None and to.alive:
            c.advisor_ids = [to.id]
            c.university_id = to.university_id
            c.affinity_to_advisor = float(e.get("affinity", 30.0))
            c.chosen_by_player = to.id == state.player_character_id
            c.months_advised_by_player = 0.0
    else:
        raise ValueError(f"unknown effect type {t!r}")


def ev_title(ctx: Ctx) -> str:
    return ctx.event.title


def _vindicate(state: GameState, content: Content, f: Finding | None, e: dict[str, Any]) -> None:
    """Posterity catches up with a neglected finding all at once."""
    if f is None:
        return
    from . import testing

    before = f.importance_estimate
    f.importance_estimate = round(before + float(e.get("share", 0.8)) * (f.importance_true - before), 4)
    testing.adjust_confidence(state, content, f, float(e.get("confidence", 2.0)))
    gain = (f.importance_estimate - before) * content.balance.prestige.publish_author_multiplier
    for a in f.authors:
        c = state.characters.get(a.character_id)
        if c is not None and c.alive:
            c.prestige += gain * a.credit_share


# --- options and temperament ----------------------------------------------------------------------------


def _option_state(state: GameState, content: Content, o: EventOptionDef, c: Character) -> tuple[bool, bool, str | None]:
    """(shown, enabled, locked_reason) for this character."""
    req = o.requires
    if "trait" in req and not has_trait(c, req["trait"]):
        return False, False, None
    if "where" in req and not matches(state, content, c, req["where"]):
        return False, False, None
    for stat, need in req.get("stats", {}).items():
        if c.stats_true.get(stat) < need:
            return True, False, f"needs {stat.capitalize()} {need}"
    for res in ("prestige", "money", "favor", "influence"):
        if res in req and getattr(c, res) < req[res]:
            return True, False, f"needs {req[res]:.0f} {res}"
    return True, True, None


def temperament_weight(state: GameState, content: Content, o: EventOptionDef, c: Character,
                       ctx: Ctx | None = None) -> float:
    w = o.npc_weight
    if o.stance:  # D1: people take the side they stand on
        agree = sum(v * currents.position(content, c, cid) for cid, v in stance_of(o, ctx).items() if cid in content.currents)
        w *= math.exp(1.5 * max(-2.0, min(2.0, agree)))
    for key, v in o.npc_mods.items():
        if key == "conviction":
            w *= 1.0 + v * c.conviction
        elif key == "low_conviction":
            w *= 1.0 + v * (1.0 - c.conviction)
        elif key == "romantic":
            w *= 1.0 + v * max(0.0, c.romantic_axis)
        elif key == "rationalist":
            w *= 1.0 + v * max(0.0, -c.romantic_axis)
        else:
            kind, _, val = key.partition(":")
            hit = (
                (kind == "ideology" and c.ideology == val)
                or (kind == "trait" and has_trait(c, val))
                or (kind == "religion" and c.registered_religion == val)
                or (kind == "origin" and c.origin == val)
                or (kind == "background" and c.background == val)
                or (kind == "position" and c.position.value == val)
            )
            if hit:
                w *= v
    if content.stress is not None and c.stress > 0:  # a mild aversion to stressful options, when already stressed
        price = option_price(content, o, c)
        if price > 0:
            w *= max(0.1, 1.0 - content.stress.npc_aversion_per_stress * c.stress * price / 30.0)
    return max(0.0, w)


def _available(state: GameState, content: Content, ev: EventDef, c: Character) -> list[EventOptionDef]:
    out = []
    for o in ev.options:
        shown, enabled, _ = _option_state(state, content, o, c)
        if shown and enabled:
            out.append(o)
    return out


def stance_of(o: EventOptionDef, ctx: Ctx | None) -> dict[str, float]:
    """An option's stance, with "$current" read from the event's data (a stand on whichever current set it off)."""
    if not o.stance:
        return {}
    out: dict[str, float] = {}
    for k, v in o.stance.items():
        cid = (ctx.data.get("current") if ctx is not None else None) if k == "$current" else k
        if cid:
            out[str(cid)] = out.get(str(cid), 0.0) + float(v)
    return out


def _option_stress(state: GameState, content: Content, o: EventOptionDef, c: Character, ctx: Ctx | None = None) -> None:
    """The felt price of an event choice (10, M9.3)."""
    from . import stress

    stance = stance_of(o, ctx)

    if o.stress_choice:
        stress.choice(state, content, c, o.stress_choice)
        if o.defining and content.stress is not None:
            stress.maybe_flip(state, content, c, o.stress_choice, content.stress.defining_flip_chance)
    if o.against_ideologies:
        stress.against_conviction(state, content, c, o.against_ideologies)
    elif stance:  # D1: against one's position on a current (where no conviction is named already)
        for amount, why in currents.stance_stress(state, content, c, stance):
            stress.add(state, content, c, amount, why)
    if stance:
        currents.take_stand(state, content, c, stance)


def option_parts(state: GameState, content: Content, o: EventOptionDef, c: Character,
                 ctx: Ctx | None = None) -> list[tuple[float, str]]:
    """An option's felt price for ``c``: (amount, reason) parts (traits, convictions, positions on currents)."""
    from . import stress

    parts = stress.price_parts(content, c, o.stress_choice, o.against_ideologies)
    stance = stance_of(o, ctx)
    if stance and not o.against_ideologies:
        parts += currents.stance_stress(state, content, c, stance)
    return parts


def price_label(parts: list[tuple[float, str]]) -> str:
    from . import stress

    total = sum(v for v, _ in parts)
    return f" ({stress._signed(total)} stress)" if parts and round(total) != 0 else ""


_STAT_WORDS = {"prestige": "prestige", "favor": "favor", "influence": "influence", "money": "money",
               "conviction": "conviction"}


def _arrow(amount: float, big: float) -> str:
    a = "\u2191" if amount > 0 else "\u2193"
    return a * 2 if abs(amount) >= big else a


def _stress_tip(state: GameState, content: Content, o: EventOptionDef, target: Character, ctx: Ctx) -> str | None:
    """The hover text for an event option: its felt price, the stress its effects bring to anyone, and which way
    it moves stats, standing, friendships and students (directions only: the numbers are the game's to know)."""
    from . import stress

    parts = option_parts(state, content, o, target, ctx)
    others: list[str] = []
    sure: list[str] = []
    maybe: list[str] = []

    def whose(c: Character | None) -> str:
        return "your" if c is None or c.id == target.id else f"{c.name}\u2019s"

    def walk(effects: list[dict[str, Any]], chance: bool) -> None:
        for e in effects:
            t = e.get("type")
            who = _char(state, ctx, e["role"]) if "role" in e else target
            out = maybe if chance else sure
            if "where" in e and t != "students_affinity" and (who is None or not matches(state, content, who, e["where"])):
                continue  # (the effect wouldn't apply to them)
            if t in ("chance", "check", "if_sound"):
                walk(e.get("then", []), True)
                walk(e.get("else", []), True)
            elif t == "stress":
                amount = _amount(e, ctx, who)
                if who is None or round(amount) == 0:
                    continue
                why = fmt(state, content, e.get("reason", ""), ctx) or "this"
                if who.id == target.id and not chance:
                    parts.append((amount, why))
                else:
                    name = "Your" if who.id == target.id else f"{who.name}\u2019s"
                    others.append(f"{name} stress {stress._signed(amount)}{' perhaps' if chance else ''}: {why}.")
            elif t == "stat" and who is not None:
                amount = _amount(e, ctx, who)
                if amount:
                    out.append(f"{whose(who)} {e['stat'].capitalize()} {_arrow(amount, 3)}")
            elif t in _STAT_WORDS and who is not None:
                amount = _amount(e, ctx, who)
                if amount:
                    big = {"money": 500, "prestige": 10}.get(t, 1e9)
                    out.append(f"{whose(who)} {_STAT_WORDS[t]} {_arrow(amount, big)}")
            elif t == "romantic":
                amount = _amount(e, ctx, who)
                if amount:
                    out.append(f"{whose(who)} leaning {'Romantic' if amount > 0 else 'Rationalist'}")
            elif t == "friendship":
                amount = _amount(e, ctx, who)
                if not amount:
                    continue
                with_ = []
                if "with_role" in e and (x := _char(state, ctx, e["with_role"])) is not None:
                    with_.append(x.name if x.id != state.player_character_id else "you")
                if "with" in e:
                    with_.append(_group_words(content, e["with"]))
                between = (f"{whose(who)} friendship with {' and '.join(with_)}" if who is not None and who.id != target.id
                           else f"friendship with {' and '.join(with_) or 'others'}")
                out.append(f"{between} {_arrow(amount, 20)}")
            elif t == "affinity" and who is not None:
                amount = _amount(e, ctx, who)
                if amount and who.id != target.id:
                    to = "you" if target.id in who.advisor_ids else "their teacher"
                    out.append(f"{who.name}\u2019s affinity to {to} {_arrow(amount, 20)}")
            elif t == "students_affinity":
                amount = _amount(e, ctx, who)
                if amount:
                    out.append(f"{whose(who)} students\u2019 affinity {_arrow(amount, 20)}")
            elif t == "trait" and who is not None:
                if "add" in e and e["add"] in content.traits:
                    out.append(f"{'you' if who.id == target.id else who.name} may become {content.traits[e['add']].name}"
                               if chance else f"{'you become' if who.id == target.id else who.name + ' becomes'} "
                               f"{content.traits[e['add']].name}")
            elif t == "lobby" and who is not None:
                amount = _amount(e, ctx, who)
                if amount:
                    out.append(f"{who.name}\u2019s chances for the post {_arrow(amount, 20)}")
            elif t in ("dismiss", "leave_academia"):
                out.append(f"{'you leave' if who is None or who.id == target.id else who.name + ' leaves'} the university")
            elif t == "campaign":  # D7
                you = who is None or who.id == target.id
                if e.get("action") == "dismiss":
                    out.append("you lose your post" if you else f"{who.name} loses {_pronouns(who)['his']} post")
                else:
                    out.append("the authorities leave you be" if you else f"the authorities leave {who.name} be")
            elif t == "move":
                to = e.get("to", "exits")
                uid = str(ctx.data.get("refuge", "")) if to == "exits" else (to[0] if to else "")
                where = state.universities[uid].name if uid in state.universities else "abroad"
                you = who is None or who.id == target.id
                out.append(f"{'you take' if you else who.name + ' takes'} a post at {where}, at a cost in standing")
            elif t == "public" and who is not None:
                for fid, v in sorted(e.get("factions", {}).items()):
                    if v and fid in content.factions:
                        out.append(f"{whose(who)} standing with {content.factions[fid].name.lower()} {_arrow(float(v), 15)}")

    walk(o.effects, False)
    if o.stance:
        sure += _stand_words(state, content, stance_of(o, ctx))
    lines = [fmt(state, content, o.tip, ctx)] if o.tip else []
    lines += [stress.describe_parts(parts)] if parts else []
    lines += others
    if sure:
        lines.append(_sentence(sure))
    if maybe:
        s = _sentence(maybe)
        lines.append("Perhaps: " + (s[0].lower() + s[1:] if s.split()[0] in ("Your", "You", "Friendship") else s))
    return " ".join(lines) if lines else "No effect on your stress."


def _stand_words(state: GameState, content: Content, stance: dict[str, float]) -> list[str]:
    """A public stand, for the tooltip: which way it goes, and the factions it pleases or offends."""
    out = []
    feel: dict[str, float] = {}
    for cid, v in stance.items():
        cd = content.currents.get(cid)
        if cd is None or not v:
            continue
        out.append(f"a public stand for {(cd.poles[0] if v > 0 else cd.poles[1]).lower()}")
        for fid, f in cd.factions.items():
            feel[fid] = feel.get(fid, 0.0) + v * f
    for fid, f in sorted(feel.items(), key=lambda kv: -abs(kv[1])):
        if abs(f) >= 0.3 and fid in content.factions:
            out.append(f"{content.factions[fid].name.lower()} {_arrow(f, 0.9)}")
    return out


def _group_words(content: Content, spec: dict[str, Any]) -> str:
    """"liberal scholars", "conservative colleagues": a group named by its filter, for a tooltip."""
    where = spec.get("where", {})
    adj: list[str] = []
    for i in where.get("ideology", []):
        adj.append((content.ideologies[i].name.lower() if i in content.ideologies else i.replace("_", " "))
                   .replace("catholic", "Catholic"))
    for r in where.get("religion", []):
        adj.append(r.capitalize())
    for o in where.get("origin", []):
        adj.append({"german_jewish": "Jewish"}.get(o, o.replace("_", " ").title()))
    if "trait" in where:
        tr = where["trait"]
        adj.append((content.traits[tr].name if tr in content.traits else tr).lower())
    noun = "colleagues" if spec.get("select") == "colleague" else "scholars"
    return " ".join(adj + [noun])


def _sentence(items: list[str]) -> str:
    s = "; ".join(dict.fromkeys(items))
    return s[:1].upper() + s[1:] + "."


def option_price(content: Content, o: EventOptionDef, c: Character) -> float:
    """What an option would cost ``c`` in stress (for labels and NPC aversion)."""
    from . import stress

    total = sum(v for _, v in stress.choice_price(content, c, o.stress_choice)) if o.stress_choice else 0.0
    if o.against_ideologies and c.ideology in o.against_ideologies and content.stress is not None:
        total += content.stress.against_conviction * c.conviction
    return total


def npc_choose(state: GameState, content: Content, ev: EventDef, c: Character,
               ctx: Ctx | None = None) -> EventOptionDef | None:
    opts = _available(state, content, ev, c)
    if not opts:
        return None
    weights = [temperament_weight(state, content, o, c, ctx) for o in opts]
    if sum(weights) <= 0:
        return opts[-1]
    return state.rng.weighted_choice(opts, weights)


def _choose_and_apply(state: GameState, content: Content, ev: EventDef, ctx: Ctx, c: Character) -> None:
    o = npc_choose(state, content, ev, c, ctx)
    if o is None:
        return
    for opt in ev.options:  # choosing an option that rests on a hidden trait reveals it
        if opt.id == o.id and "trait" in opt.requires:
            reveal_trait(state, content, c, opt.requires["trait"])
    # The choice is seen (10, M9.1): on the record, and evidence for the traits that favour it.
    from . import knowledge

    _option_stress(state, content, o, c, ctx)
    favoured = [k.split(":", 1)[1] for k, v in o.npc_mods.items() if k.startswith("trait:") and v >= 1.5]
    knowledge.public_act(state, c, f"{ev.title}, {state.date.year}: {fmt(state, content, o.label, ctx.with_target(c.id))}",
                         favoured)
    apply_effects(state, content, o.effects, ctx.with_target(c.id))


# --- firing ----------------------------------------------------------------------------------------------------


def _history_key(ev: EventDef, target_id: str | None) -> str:
    return f"{ev.id}:{target_id}" if ev.trigger.once_per_target else ev.id


def _eligible_now(state: GameState, ev: EventDef) -> bool:
    tr = ev.trigger
    year = state.date.year
    if tr.years is not None and not (tr.years[0] <= year <= tr.years[1]):
        return False
    if tr.terms is not None and TERM_NAMES[state.date.term] not in tr.terms:
        return False
    if not tr.once_per_target:
        last = state.event_history.get(ev.id)
        if last is not None and (tr.once or state.date.index - last < tr.cooldown_years * 3):
            return False
    return True


def try_fire(state: GameState, content: Content, ev: EventDef, preset: dict[str, str] | None = None,
             data: dict[str, Any] | None = None, force: bool = False) -> bool:
    """Fire the event if its chance, roles and conditions allow. Returns whether it fired. ``force``: no chance roll
    (the caller has chosen it already, e.g. an encounter)."""
    chance = 1.0 if force else ev.trigger.chance
    if chance < 1.0 and ev.currents:  # D1.3: hot currents bring their events on
        chance = min(1.0, chance * currents.event_weight(state, content, ev.currents))
    if not state.rng.bernoulli(chance):
        return False
    roles = dict(preset or {})
    for name, rd in ev.roles.items():
        if name in roles:
            if not _role_matches(state, content, rd, roles[name]):
                return False
            continue
        xid = _fill_role(state, content, rd, roles)
        if xid is None:
            return False
        roles[name] = xid
    if ev.target == "none":
        target_id = None
    else:
        target_id = state.player_character_id if ev.target == "player" else roles.get(ev.target)
        if target_id is None or target_id not in state.characters or not state.characters[target_id].alive:
            return False
    ctx = Ctx(ev, roles, dict(data or {}), target_id)
    if not _conditions_hold(state, content, ev, ctx):
        return False
    key = _history_key(ev, target_id)
    if ev.trigger.once_per_target and key in state.event_history:
        return False
    if ev.trigger.once_per_target:
        last = state.event_history.get(ev.id)
        if last is not None and state.date.index - last < ev.trigger.cooldown_years * 3:
            return False
        state.event_history[ev.id] = state.date.index
    state.event_history[key] = state.date.index
    if ev.trigger.hook in ("dyad", "bond", "chain"):  # D5: counted for the balance reads
        state.tier_counts[ev.trigger.hook] = state.tier_counts.get(ev.trigger.hook, 0) + 1
    fire(state, content, ev, ctx)
    return True


def fire(state: GameState, content: Content, ev: EventDef, ctx: Ctx) -> None:
    p = state.player
    text = fmt(state, content, ev.text, ctx)
    apply_effects(state, content, ev.effects, ctx)

    if ev.npcs is not None:
        for c in _select(state, content, ev.npcs, ctx.roles):
            if c.id == p.id or not matches(state, content, c, ev.npcs.where):
                continue
            if ev.options:
                _choose_and_apply(state, content, ev, ctx, c)
            apply_effects(state, content, ev.npc_effects, ctx.with_target(c.id))

    target = state.characters[ctx.target_id] if ctx.target_id else None
    if ev.shattering:
        if p.alive:
            from . import stress

            stress.circumstance(state, content, p, "shattering", ev.title.lower())
            # One choice in substance. The UI shows a single "Continue"; dismissing it faster than one could
            # read it sends LOOKED_AWAY instead, which the log records and nothing else (08).
            options = [DecisionOption(id=SEEN, label="Continue"), DecisionOption(id=LOOKED_AWAY, label="Continue")]
            open_decision(state, SHATTERING, text, options, character_id=p.id,
                          payload={"event_id": ev.id, "title": ev.title, "roles": dict(ctx.roles),
                                   "looked_away_seconds": content.balance.events.looked_away_seconds})
        return
    if target is not None and target.id == p.id and ev.options:
        options = []
        suggested = npc_choose_deterministic(state, content, ev, target, ctx)
        for o in ev.options:
            shown, enabled, why = _option_state(state, content, o, target)
            if not shown:
                continue
            label = fmt(state, content, o.label, ctx)
            if "trait" in o.requires and o.requires["trait"] in target.hidden_traits:
                label += " (you didn't know you had it in you)"
            label += price_label(option_parts(state, content, o, target, ctx))
            options.append(DecisionOption(id=o.id, label=label, enabled=enabled, locked_reason=why,
                                          tip=_stress_tip(state, content, o, target, ctx)))
        if any(o.enabled for o in options):
            open_decision(state, EVENT, text, options, character_id=p.id, payload={
                "event_id": ev.id, "title": ev.title, "roles": dict(ctx.roles), "data": dict(ctx.data),
                "npc_choice": suggested.id if suggested else None,
            })
            return
    if target is not None and target.id != p.id and ev.options:
        _choose_and_apply(state, content, ev, ctx, target)
        return  # the chosen option's own effects say what happened
    if ev.trigger.hook == "fieldwork" and target is not None and target.id != p.id:
        # Someone of the lineage is out there, not the player: news in the chronicle, with their name to it.
        state.add_log(f"News of {target.name}, in the field. {ev.title}: {text}", kind="event", character_ids=[target.id])
        return
    if ev.notice and p.alive:
        research_notice(state, f"{ev.title}. {text}")
    elif text:
        state.add_log(f"{ev.title}: {text}" if len(text) < 300 else ev.title, kind="event",
                      character_ids=[ctx.target_id] if ctx.target_id else [])


def research_notice(state: GameState, text: str) -> None:
    from .research import _notice

    _notice(state, text)


def npc_choose_deterministic(state: GameState, content: Content, ev: EventDef, c: Character,
                             ctx: Ctx | None = None) -> EventOptionDef | None:
    """The option this character's temperament favours most (offered to headless policies)."""
    opts = _available(state, content, ev, c)
    if not opts:
        return None
    return max(opts, key=lambda o: temperament_weight(state, content, o, c, ctx))


@register_resolver(EVENT)
def _resolve_event(state: GameState, content: Content, d, option_id: str) -> None:
    ev = content.events[d.payload["event_id"]]
    ctx = Ctx(ev, dict(d.payload.get("roles", {})), dict(d.payload.get("data", {})), d.character_id)
    o = next(o for o in ev.options if o.id == option_id)
    c = state.characters.get(d.character_id or "")
    if c is not None and "trait" in o.requires:
        reveal_trait(state, content, c, o.requires["trait"])
    state.add_log(f"{ev.title}: {fmt(state, content, o.label, ctx)}.", kind="event",
                  character_ids=[d.character_id] if d.character_id else [])
    if c is not None:
        _option_stress(state, content, o, c, ctx)
    apply_effects(state, content, o.effects, ctx)


def still_open(state: GameState, content: Content, d) -> bool:  # type: ignore[no-untyped-def]
    """Whether an event's choice, held over a term, still makes sense: asked of the present player, about people
    still alive, and its conditions still hold. Its options are brought up to date (what can be afforded now)."""
    ev = content.events.get(d.payload.get("event_id", ""))
    if ev is None or d.character_id != state.player_character_id:
        return False
    target = state.characters.get(d.character_id or "")
    if target is None or not target.alive:
        return False
    roles = dict(d.payload.get("roles", {}))
    if any(x in state.characters and not state.characters[x].alive for r, x in roles.items() if r != "deceased"):
        return False
    ctx = Ctx(ev, roles, dict(d.payload.get("data", {})), d.character_id)
    if not _conditions_hold(state, content, ev, ctx):
        return False
    for opt in d.options:
        o = next((o for o in ev.options if o.id == opt.id), None)
        if o is not None:
            _, opt.enabled, opt.locked_reason = _option_state(state, content, o, target)
    return any(o.enabled for o in d.options)


@register_resolver(SHATTERING)
def _resolve_shattering(state: GameState, content: Content, d, option_id: str) -> None:
    if option_id == LOOKED_AWAY:
        state.add_log("You looked away.", kind="looked_away", character_ids=[d.character_id] if d.character_id else [])


# --- the phase ------------------------------------------------------------------------------------------------


def _in_the_field(state: GameState, cid: str | None) -> bool:
    c = state.characters.get(cid or "")
    return c is not None and c.fieldwork_until is not None


ONE_PER_HOOK = frozenset({"dyad", "bond"})  # D5: an occasion fires at most one event


def run_events(state: GameState, content: Content) -> None:
    hooks, state.event_hooks = state.event_hooks, []
    by_hook: dict[str, list[EventDef]] = {}
    scheduled: list[EventDef] = []
    for eid in sorted(content.events):
        ev = content.events[eid]
        (by_hook.setdefault(ev.trigger.hook, []) if ev.trigger.hook else scheduled).append(ev)

    by_hook.pop("encounter", None)  # D2: chosen and fired by the circles (culture.encounter)
    by_hook.pop("chain", None)  # D5.2: fired when due, below
    from .dyads import due_chains

    for step in due_chains(state):
        ev = content.events.get(step.event_id)
        if ev is not None and all(r in state.characters and state.characters[r].alive
                                  for r in step.roles.values() if r.startswith("c")):
            try_fire(state, content, ev, step.roles, step.data, force=True)
    for h in hooks:
        if any(x in state.characters and not state.characters[x].alive for r, x in h.roles.items() if r != "deceased"):
            continue  # raised earlier in the term, about someone who has died since
        evs = by_hook.get(h.kind, [])
        one = h.kind in ONE_PER_HOOK
        if one:  # D5: the occasion brings one event, whichever fits (in random order)
            evs = state.rng.shuffled(list(evs))
        for ev in evs:
            if h.kind == "fieldwork" and not _in_the_field(state, h.roles.get("traveller")):
                break  # home since (perhaps through the event before this one)
            if any(str(h.data.get(k)) not in want for k, want in ev.trigger.data_in.items()):
                continue  # e.g. a fieldwork event for another kind of trip or another place
            if _eligible_now(state, ev) and try_fire(state, content, ev, h.roles, h.data):
                if h.kind == "campaign":  # D7: counted for the balance read
                    state.tier_counts["campaign_events"] = state.tier_counts.get("campaign_events", 0) + 1
                if one:
                    break

    random_left = content.balance.events.max_random_per_term
    for ev in scheduled:
        if not _eligible_now(state, ev):
            continue
        is_random = ev.trigger.chance < 1.0 and ev.target == "player" and bool(ev.options)
        if is_random and random_left <= 0:
            continue
        before = len(state.pending_decisions)
        if try_fire(state, content, ev) and is_random and len(state.pending_decisions) > before:
            random_left -= 1
