"""Campaigns: period pressure on groups over years (12, D7.1).

A campaign (content/campaigns.yaml) runs over a span of years in some states, in phases of different intensity,
heats the currents it touches, and targets groups: a confession, an origin, an ideology, a position on a current,
standing with a public camp, work in a program. Each year every academic in scope gets an **exposure** score,
and exposure turns into steps up a ladder: a warning, an investigation, then the phase's measure (an oath to take,
or dismissal; or nothing worse than a warning). Some leave for a refuge instead (Switzerland; Bavaria or Austria
for Catholics).

NPCs answer by temperament and conviction. The player is asked through events (hook ``campaign``) written in
events.yaml, so every choice is data and every verb institutional: sign, refuse, petition, testify, shelter,
resign, move, keep silent. Those not targeted are touched too: when a student, colleague, friend or member of the
player's school is investigated, dismissed or driven out, the player hears of it and is asked.

Marks are kept per campaign and character in ``state.campaign_marks`` ("<campaign>|<id>" -> stage): 1 warned,
2 investigated, 3 done with (complied, dismissed, left or spared). A character marked 3 is not pursued again by
that campaign. Exposure itself is never shown: the player learns only what happens.
"""

from __future__ import annotations

from ..content import CampaignDef, CampaignPhase, CampaignSettings, Content
from ..model import Character, EventHook, GameState, Position

POSTS = (Position.ORDINARIUS, Position.EXTRAORDINARIUS, Position.PRIVATDOZENT)
WARNED, INVESTIGATED, DONE = 1, 2, 3
HOOK = "campaign"


def settings(content: Content) -> CampaignSettings:
    return content.campaigns.settings


def get(content: Content, campaign_id: str) -> CampaignDef | None:
    return next((k for k in content.campaigns.campaigns if k.id == campaign_id), None)


def phase_of(k: CampaignDef, year: int) -> CampaignPhase | None:
    if not (k.years[0] <= year <= k.years[1]):
        return None
    return next((p for p in k.phases if p.years[0] <= year <= p.years[1]), None)


def active(state: GameState, content: Content, year: int | None = None) -> list[tuple[CampaignDef, CampaignPhase]]:
    y = state.date.year if year is None else year
    out = []
    for k in content.campaigns.campaigns:
        ph = phase_of(k, y)
        if ph is not None:
            out.append((k, ph))
    return out


def _polity(state: GameState, c: Character) -> str | None:
    u = state.universities.get(c.university_id or "")
    return u.state if u is not None else None


def reaches(state: GameState, k: CampaignDef, c: Character) -> bool:
    """Whether the campaign's writ runs where ``c`` is."""
    return k.polities is None or _polity(state, c) in k.polities


def in_scope(state: GameState, k: CampaignDef, ph: CampaignPhase, c: Character) -> bool:
    if not c.alive or c.position not in POSTS:
        return False
    if ph.positions is not None and c.position.value not in ph.positions:
        return False
    return reaches(state, k, c)


def exposure(state: GameState, content: Content, k: CampaignDef, c: Character) -> float:
    """How exposed ``c`` is: group, positions on the campaign's currents, public standing, traits, work."""
    from . import currents

    t = k.targets
    if t.religion and c.registered_religion not in t.religion:
        return 0.0  # a confessional campaign touches only its confession
    if t.origin and c.origin not in t.origin:
        return 0.0
    e = t.base + t.ideology.get(c.ideology, 0.0)
    for cur, w in t.lean.items():
        if cur in content.currents:
            e += max(0.0, currents.position(content, c, cur) * w)
    for faction, w in t.public.items():
        e += max(0.0, c.public_rep.get(faction, 0.0) / 100.0 * w)
    traits = set(c.traits) | set(c.hidden_traits)
    e += sum(w for tr, w in t.traits.items() if tr in traits)
    e += sum(w for m, w in t.marks.items() if m in c.marks)  # what they did in public
    if t.programs:
        mine = state.problems.get(c.current_problem_id or "")
        if mine is not None and mine.program_id in t.programs:
            e += t.program_weight
    e *= 1.0 + settings(content).stature_weight * min(1.0, c.prestige / 200.0)  # the prominent are watched
    return max(0.0, e)


def mark(state: GameState, campaign_id: str, c: Character) -> int:
    return state.campaign_marks.get(f"{campaign_id}|{c.id}", 0)


def set_mark(state: GameState, campaign_id: str, c: Character, stage: int) -> None:
    state.campaign_marks[f"{campaign_id}|{c.id}"] = stage


def _relation(state: GameState, c: Character) -> str | None:
    """How the player is tied to ``c``, if closely enough to be asked about them."""
    from .relationships import friendship

    p = state.player
    if not p.alive or c.id == p.id:
        return None
    if p.id in c.advisor_ids:
        return "student"
    if c.university_id is not None and c.university_id == p.university_id and p.position in POSTS:
        return "colleague"
    if friendship(state, p.id, c.id) >= 30:
        return "friend"
    if p.school_id is not None and c.school_id == p.school_id:
        return "school"
    return None


def count(state: GameState, key: str, n: int = 1) -> None:
    state.tier_counts[key] = state.tier_counts.get(key, 0) + n


def _hook(state: GameState, k: CampaignDef, ph: CampaignPhase, c: Character, stage: str, relation: str) -> None:
    exits = [uid for uid in k.exits if uid in state.universities]
    state.event_hooks.append(EventHook(kind=HOOK, roles={"subject": c.id}, data={
        "campaign": k.id, "campaign_name": k.name, "phase": ph.id, "stage": stage, "relation": relation,
        "refuge": exits[0] if exits else ""}))


def _news(state: GameState, content: Content, k: CampaignDef, ph: CampaignPhase) -> None:
    """A phase begins: everyone reads of it; the player, if it reaches their state, is told."""
    from . import research

    if not ph.text:
        return
    state.add_log(f"{k.name}: {ph.text}", kind="notable")
    p = state.player
    if p.alive and reaches(state, k, p):
        research._notice(state, f"{k.name}. {ph.text}")


def year_end(state: GameState, content: Content) -> None:
    from . import currents

    s = settings(content)
    rng = state.rng
    pid = state.player_character_id
    year = state.date.year
    asked = 0
    for k, ph in active(state, content):
        if year == ph.years[0]:
            _news(state, content, k, ph)
        for cur, h in k.currents.items():
            if cur in content.currents:
                currents.add_heat(state, cur, h * ph.intensity)
        scope = sorted((c for c in state.living_characters() if in_scope(state, k, ph, c)), key=lambda x: x.id)
        count(state, "campaign_inscope", len(scope))
        kk = k.id == "kulturkampf" and 1871 <= year <= 1878
        if kk:
            count(state, "kk_inscope", sum(1 for c in scope if _polity(state, c) == "prussia"
                                           and c.registered_religion == "catholic"))
        for c in scope:
            stage = mark(state, k.id, c)
            if stage >= DONE:
                continue
            e = exposure(state, content, k, c)
            rate = s.step_rate * (s.escalation if stage > 0 else 1.0)  # once in the file, the next steps come faster
            if e <= 0.0 or not rng.bernoulli(min(0.9, rate * ph.intensity * e)):
                continue
            count(state, "campaign_touched")
            if kk and _polity(state, c) == "prussia" and c.registered_religion == "catholic":
                count(state, "kk_touched")
            stage += 1
            mine = c.id == pid
            if stage < DONE and not mine and k.radicalize and rng.bernoulli(float(k.radicalize.get("chance", 0.0))):
                to = str(k.radicalize.get("to", ""))
                ide = content.ideologies.get(to)
                if ide is not None and (ide.religions is None or c.registered_religion in ide.religions):
                    c.ideology = to  # the pursued harden
            if stage == WARNED:
                set_mark(state, k.id, c, WARNED)
                count(state, "campaign_warnings")
                if mine:
                    _hook(state, k, ph, c, "warning", "self")
                continue
            if stage == INVESTIGATED:
                from . import stress

                set_mark(state, k.id, c, INVESTIGATED)
                count(state, "campaign_investigations")
                stress.add(state, content, c, s.investigation_stress, f"an investigation ({k.name})")
                if mine:
                    _hook(state, k, ph, c, "investigation", "self")
                else:
                    asked += _tell_player(state, content, k, ph, c, "investigation", asked)
                continue
            set_mark(state, k.id, c, DONE)
            if mine:  # the player meets the measure through an event: what happens is their choice
                _hook(state, k, ph, c, "spared" if ph.measure == "warning_only" else ph.measure, "self")
                continue
            outcome = npc_measure(state, content, k, ph, c)
            if outcome in ("dismissed", "left"):
                asked += _tell_player(state, content, k, ph, c, outcome, asked)


def _tell_player(state: GameState, content: Content, k: CampaignDef, ph: CampaignPhase, c: Character, what: str,
                 asked: int) -> int:
    """Everyone is touched: the player hears when someone close is pursued, and is asked what to do."""
    rel = _relation(state, c)
    if rel is None or asked >= settings(content).max_asks_per_year:
        return 0
    _hook(state, k, ph, c, what, rel)
    return 1


def npc_measure(state: GameState, content: Content, k: CampaignDef, ph: CampaignPhase, c: Character) -> str:
    """An NPC meets the phase's measure: takes the oath, is spared, leaves for a refuge, or is dismissed."""
    s = settings(content)
    rng = state.rng
    if ph.measure == "warning_only":
        return "spared"
    traits = set(c.traits) | set(c.hidden_traits)
    bend = 1.0
    if traits & {"courageous", "combative", "stubborn"}:
        bend *= 0.6
    if traits & {"cautious", "ambitious"}:
        bend *= 1.3
    bend *= max(0.3, 1.0 - c.conviction * 0.6)
    if ph.measure == "oath" and rng.bernoulli(min(0.95, s.npc_comply * bend)):
        count(state, "campaign_complied")
        state.add_log(f"{c.name} gives the undertaking the state requires ({k.name}).", kind="career",
                      character_ids=[c.id])
        return "complied"
    if ph.measure == "dismissal" and rng.bernoulli(s.spared):
        count(state, "campaign_spared")
        return "spared"
    refuge = refuge_for(state, content, k, c)
    if refuge is not None and rng.bernoulli(s.npc_leave):
        move_to(state, content, c, refuge, k)
        return "left"
    dismiss(state, content, c, k)
    return "dismissed"


def refuge_for(state: GameState, content: Content, k: CampaignDef | None, c: Character,
               choices: list[str] | None = None) -> str | None:
    """The first place on the list that exists and would take this character (language, rules)."""
    from . import places

    for uid in (choices if choices is not None else (k.exits if k is not None else [])):
        if places.may_go(state, content, c, uid):
            return uid
    return None


def dismiss(state: GameState, content: Content, c: Character, k: CampaignDef | None) -> None:
    from . import lifecycle, stress

    stress.circumstance(state, content, c, "dismissed", "dismissal")
    lifecycle.vacate_positions(state, c)
    c.position = Position.NONE
    c.university_id = None
    if c.career_id is None and c.id != state.player_character_id:
        from .careers import pick_occupation

        c.occupation = pick_occupation(state, content, c)
    if k is not None:
        set_mark(state, k.id, c, DONE)
        c.marks.append(f"dismissed:{k.id}")
    count(state, "campaign_dismissals")
    count(state, f"campaign_dismissals_{state.date.year // 10 * 10}s")
    what = f" ({k.name})" if k is not None else ""
    note = f" {k.dismissal_note}" if k is not None and k.dismissal_note else ""
    state.add_log(f"{c.name} is dismissed{what}.{note}", kind="career", character_ids=[c.id])


def move_to(state: GameState, content: Content, c: Character, university_id: str, k: CampaignDef | None = None) -> None:
    """A move to a refuge: a post there (often a lesser one), standing lost at home, stress, a new network."""
    from . import places, stress

    s = settings(content)
    rank = places.seat(state, content, c, university_id)
    c.prestige = round(c.prestige * (1.0 - s.refuge_prestige_loss), 3)
    stress.add(state, content, c, s.refuge_stress, "exile" if places.is_refuge(state, content, university_id)
               else "a move under pressure")
    if k is not None:
        set_mark(state, k.id, c, DONE)
        c.marks.append(f"left:{k.id}")
    count(state, "campaign_refuge")
    count(state, f"campaign_refuge_{state.date.year // 10 * 10}s")
    where = state.universities[university_id].name
    why = f" ({k.name})" if k is not None else ""
    post = "a chair" if rank == "ordinarius" else "an extraordinary professorship"
    state.add_log(f"{c.name} leaves for {where}, to {post} there{why}.", kind="career", character_ids=[c.id])
