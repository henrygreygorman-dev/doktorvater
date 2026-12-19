"""Currents and public reputation (12, D1).

A current is a live debate with a temperature (``content/currents.yaml``): the keyframe curve, dated shocks that
fade, and heat that events and public acts add (``state.current_heat``, fading yearly). Everyone stands somewhere on
every current; a position is derived on demand from who someone is (ideology, confession, origin, background, field,
traits, the Romantic-Rationalist axis, scaled by conviction) plus a slow drift from what they've done, kept only for
the few whose acts are watched.

What currents do: tagged events fire more often when hot and reach the player by salience (``salience``); an event
choice is a public stand that moves public reputation with the factions and costs stress against one's position;
work on tagged programs counts for more when the debate is hot; and colleagues far apart on hot currents drift apart.

Public reputation is a third score beside prestige and contribution: how each faction of the educated public sees
someone (``Character.public_rep``, -100..100, kept only for people who have done something public). It moves lecture
audiences, ministry favor, and a little of a faculty's vote. It is not prestige, and not Respectability.
"""

from __future__ import annotations

import bisect

from ..content import Content, CurrentDef
from ..model import Character, GameState

# --- temperature --------------------------------------------------------------------------------------------------


def _keyframe(cd: CurrentDef, year: float) -> float:
    years = sorted(cd.keyframes)
    if year <= years[0]:
        return cd.keyframes[years[0]]
    if year >= years[-1]:
        return cd.keyframes[years[-1]]
    i = bisect.bisect_right(years, year)
    y0, y1 = years[i - 1], years[i]
    t = (year - y0) / (y1 - y0)
    return cd.keyframes[y0] + t * (cd.keyframes[y1] - cd.keyframes[y0])


def base_temperature(content: Content, current_id: str, year: int) -> float:
    """The curve and the shocks (no state): what the period itself brings."""
    cd = content.currents[current_id]
    decay = content.current_settings.shock_decay
    t = _keyframe(cd, year)
    for s in cd.shocks:
        if s.year <= year:
            t += s.size * decay ** (year - s.year)
    return t


def temperature(state: GameState, content: Content, current_id: str, year: int | None = None) -> float:
    """0 cold .. 100 boiling."""
    y = state.date.year if year is None else year
    t = base_temperature(content, current_id, y) + (state.current_heat.get(current_id, 0.0) if year is None else 0.0)
    return max(0.0, min(100.0, t))


def temperatures(state: GameState, content: Content) -> dict[str, float]:
    """Every current's temperature now (cached for the term)."""
    key = ("current_temps", tuple(sorted(state.current_heat.items())))
    return state.term_cached(key, lambda: {cid: temperature(state, content, cid) for cid in content.currents})  # type: ignore[no-any-return]


def heat(state: GameState, content: Content, current_id: str) -> float:
    """Temperature as 0..1."""
    return temperatures(state, content).get(current_id, 0.0) / 100.0


def hottest(state: GameState, content: Content, current_ids: list[str]) -> float:
    """The hottest of these currents, 0..1 (0 when there are none)."""
    temps = temperatures(state, content)
    return max((temps.get(c, 0.0) for c in current_ids), default=0.0) / 100.0


def add_heat(state: GameState, current_id: str, amount: float) -> None:
    state.current_heat[current_id] = round(state.current_heat.get(current_id, 0.0) + amount, 3)


def is_hot(state: GameState, content: Content, current_id: str) -> bool:
    return temperatures(state, content).get(current_id, 0.0) >= content.current_settings.hot


def word(t: float) -> str:
    """How a current feels, for the player."""
    if t >= 80:
        return "boiling"
    if t >= 60:
        return "hot"
    if t >= 40:
        return "warm"
    if t >= 20:
        return "cool"
    return "quiet"


def event_weight(state: GameState, content: Content, current_ids: list[str]) -> float:
    """Multiplier on a tagged random event's chance: cold currents halve it, hot ones raise it by half."""
    if not current_ids:
        return 1.0
    s = content.current_settings
    h = hottest(state, content, current_ids)
    return s.event_weight_cold + (s.event_weight_hot - s.event_weight_cold) * h


def importance_factor(state: GameState, content: Content, program_id: str) -> float:
    """What work on a program is worth (prestige) while the debates it speaks to run hot or cold."""
    prog = content.programs.get(program_id)
    if prog is None or not prog.currents:
        return 1.0
    s = content.current_settings
    h = hottest(state, content, prog.currents)
    return s.importance_cold + (s.importance_hot - s.importance_cold) * h


# --- positions ------------------------------------------------------------------------------------------------------


def derived_position(content: Content, c: Character, current_id: str) -> float:
    cd = content.currents[current_id]
    p = 0.0
    for key, ws in cd.position.items():
        if key == "romantic":
            p += float(ws) * c.romantic_axis
        elif key == "ideology":
            p += ws.get(c.ideology, 0.0)
        elif key == "religion":
            p += ws.get(c.registered_religion, 0.0)
        elif key == "origin":
            p += ws.get(c.origin, 0.0)
        elif key == "background":
            p += ws.get(c.background, 0.0)
        elif key == "discipline":
            p += ws.get(c.discipline_id, 0.0)
        elif key == "traits":
            p += sum(w for t, w in ws.items() if t in c.traits or t in c.hidden_traits)
    if "romantic" not in cd.position or len(cd.position) > 1:
        p *= 0.4 + 0.6 * c.conviction  # the lukewarm hold their views loosely
    return p


def position(content: Content, c: Character, current_id: str) -> float:
    """Where someone stands on a current, -1 (second pole) .. +1 (first pole)."""
    p = derived_position(content, c, current_id) + c.current_drift.get(current_id, 0.0)
    return max(-1.0, min(1.0, p))


def positions(content: Content, c: Character) -> dict[str, float]:
    return {cid: position(content, c, cid) for cid in content.currents}


def drift(c: Character, current_id: str, amount: float) -> None:
    v = round(c.current_drift.get(current_id, 0.0) + amount, 4)
    if abs(v) < 1e-4:
        c.current_drift.pop(current_id, None)
    else:
        c.current_drift[current_id] = max(-1.0, min(1.0, v))


def distance(state: GameState, content: Content, a: Character, b: Character) -> float:
    """How far apart two people are on the currents that are warm now, weighted by heat squared (0 .. ~2)."""
    s = content.current_settings
    temps = temperatures(state, content)
    d = 0.0
    for cid, t in temps.items():
        if t < s.friction_min_temperature:
            continue
        d += (t / 100.0) ** 2 * abs(position(content, a, cid) - position(content, b, cid))
    return d


def stance_words(content: Content, stance: dict[str, float]) -> str:
    """"for Constitution, press freedom ...": which way a stand goes, for tooltips."""
    out = []
    for cid, v in stance.items():
        cd = content.currents.get(cid)
        if cd is None or not v:
            continue
        out.append(cd.poles[0] if v > 0 else cd.poles[1])
    return "; ".join(out)


# --- public reputation --------------------------------------------------------------------------------------------


def faction_of_ideology(content: Content, ideology: str) -> str | None:
    for f in content.factions.values():
        if ideology in f.ideologies:
            return f.id
    return None


def add_public(content: Content, c: Character, faction: str, amount: float) -> None:
    if not amount or faction not in content.factions:
        return
    cap = content.current_settings.rep_cap
    v = round(max(-cap, min(cap, c.public_rep.get(faction, 0.0) + amount)), 2)
    if abs(v) < 0.05:
        c.public_rep.pop(faction, None)
    else:
        c.public_rep[faction] = v


def stature(c: Character) -> float:
    """How much a stand by this person is noticed: 0.6 for an unknown, 1 for the eminent."""
    return 0.6 + 0.4 * min(1.0, max(0.0, c.prestige) / 80.0)


def take_stand(state: GameState, content: Content, c: Character, stance: dict[str, float], scale: float = 1.0) -> None:
    """A public stand: reputation with the factions that care, and one's own position drifts toward it."""
    s = content.current_settings
    for cid, v in sorted(stance.items()):
        cd = content.currents.get(cid)
        if cd is None or not v:
            continue
        h = heat(state, content, cid)
        for fid, feel in sorted(cd.factions.items()):
            add_public(content, c, fid, v * feel * s.rep_per_stand * (0.5 + h) * stature(c) * scale)
        drift(c, cid, v * s.drift_per_stand * scale)


def stance_stress(state: GameState, content: Content, c: Character, stance: dict[str, float]) -> list[tuple[float, str]]:
    """Stress for a stand against one's own position: (amount, reason) parts."""
    s = content.current_settings
    out = []
    for cid, v in sorted(stance.items()):
        cd = content.currents.get(cid)
        if cd is None or not v:
            continue
        pos = position(content, c, cid)
        if abs(pos) < s.stance_stress_min_position or pos * v >= 0:
            continue
        amount = s.stance_stress * abs(pos) * min(1.0, abs(v)) * (0.5 + heat(state, content, cid))
        out.append((round(amount, 1), f"against where you stand on {cd.name.lower()}"))
    return out


def on_publication(state: GameState, content: Content, author: Character, program_id: str, importance: float,
                   share: float) -> None:
    """Work on a debated question puts its author before the public, on the side where they stand."""
    prog = content.programs.get(program_id)
    if prog is None or not prog.currents:
        return
    s = content.current_settings
    if author.id != state.player_character_id and author.prestige < s.rep_publication_min_prestige:
        return
    for cid in prog.currents:
        pos = position(content, author, cid)
        if abs(pos) < s.rep_publication_min_position:
            continue
        h = heat(state, content, cid)
        cd = content.currents[cid]
        for fid, feel in sorted(cd.factions.items()):
            add_public(content, author, fid, pos * feel * s.rep_per_publication * importance * share * h)


def standing_with(c: Character, faction: str | None) -> float:
    return c.public_rep.get(faction, 0.0) if faction else 0.0


def government_factions(state: GameState, content: Content, c: Character) -> list[str]:
    """The factions the ministry over this person's university favors."""
    if c.university_id is None:
        return []
    polity = content.polities.get(state.universities[c.university_id].state)
    if polity is None:
        return []
    out = []
    for i in polity.favored_ideologies:
        f = faction_of_ideology(content, i)
        if f is not None and f not in out:
            out.append(f)
    return out


def ministry_standing(state: GameState, content: Content, c: Character, university_id: str | None = None) -> float:
    """Standing with the factions a ministry favors (its own, or another university's ministry)."""
    if not c.public_rep:
        return 0.0
    if university_id is not None:
        polity = content.polities.get(state.universities[university_id].state)
        facs = [f for i in (polity.favored_ideologies if polity else []) if (f := faction_of_ideology(content, i))]
    else:
        facs = government_factions(state, content, c)
    if not facs:
        return 0.0
    return sum(standing_with(c, f) for f in facs) / len(facs)


def lecture_factor(content: Content, c: Character) -> float:
    """A public that likes someone fills their lecture hall."""
    if not c.public_rep:
        return 1.0
    s = content.current_settings
    net = sum(v if v > 0 else 0.5 * v for v in c.public_rep.values())  # a hostile camp stays away
    return 1.0 + max(-s.lecture_fee_max, min(s.lecture_fee_max, s.lecture_fee_per_rep * net))


def favor_factor(state: GameState, content: Content, c: Character) -> float:
    """The ministry's goodwill comes easier to those its camp likes, harder to those it distrusts."""
    if not c.public_rep:
        return 1.0
    s = content.current_settings
    return max(0.3, 1.0 + s.ministry_favor_per_rep * ministry_standing(state, content, c))


def faculty_standing(state: GameState, content: Content, c: Character, faculty: list[Character]) -> float:
    """A faculty's camps, and how they see the candidate in public: a small part of the vote."""
    if not c.public_rep or not faculty:
        return 0.0
    total = 0.0
    for m in faculty:
        f = faction_of_ideology(content, m.ideology)
        total += standing_with(c, f)
    return content.current_settings.faculty_vote_per_rep * total / len(faculty)


def rep_word(v: float) -> str:
    if v >= 50:
        return "admired"
    if v >= 20:
        return "well regarded"
    if v > -20:
        return "little known"
    if v > -50:
        return "distrusted"
    return "reviled"


def rep_band(v: float) -> str:
    """Roughly, as a character would know it: a band, not a number."""
    if abs(v) < 5:
        return "≈ 0"
    lo = int(v // 10) * 10
    return f"{lo:+d} to {lo + 10:+d}"


# --- the year -----------------------------------------------------------------------------------------------------


def _lower(s: str) -> str:
    return s[:1].lower() + s[1:] if s[:2] != s[:2].upper() else s


def _eminent_voices(state: GameState, content: Content, temps: dict[str, float]) -> None:
    """The eminent are known for their views: rectorial addresses, prefaces, the talk of their lecture halls. Each
    year a famous professor's standing moves with where they stand on the warm questions, by heat and conviction."""
    s = content.current_settings
    if s.rep_eminent <= 0:
        return
    warm = [cid for cid in sorted(content.currents) if temps[cid] >= s.rep_eminent_min_temperature]
    if not warm:
        return
    for c in state.living_characters():
        if c.prestige < s.rep_eminent_min_prestige or c.university_id is None:
            continue
        scale = s.rep_eminent * min(1.0, c.prestige / (2 * s.rep_eminent_min_prestige))
        for cid in warm:
            pos = position(content, c, cid)
            if abs(pos) < s.rep_publication_min_position:
                continue
            h = temps[cid] / 100.0
            for fid, feel in sorted(content.currents[cid].factions.items()):
                add_public(content, c, fid, pos * feel * scale * h)


def year_end(state: GameState, content: Content) -> None:
    """Heat fades; drift and public memory fade too (only those who have any carry them). Hot currents bring
    public declarations to sign (an event, hook ``hot_current``)."""
    from ..model import EventHook

    s = content.current_settings
    temps = temperatures(state, content)
    for cid in sorted(content.currents):
        if temps[cid] >= s.hot and state.rng.bernoulli(s.declaration_chance):
            cd = content.currents[cid]
            state.event_hooks.append(EventHook(kind="hot_current", data={
                "current": cid, "current_name": cd.name, "pole_a": _lower(cd.poles[0]), "pole_b": _lower(cd.poles[1])}))
    _eminent_voices(state, content, temps)
    for cid in sorted(state.current_heat):
        v = round(state.current_heat[cid] * s.heat_decay, 3)
        if abs(v) < 0.5:
            del state.current_heat[cid]
        else:
            state.current_heat[cid] = v
    for c in state.characters.values():
        if c.public_rep:
            for f in list(c.public_rep):
                v = round(c.public_rep[f] * s.rep_decay, 2)
                if abs(v) < 0.5 or not c.alive:
                    del c.public_rep[f]
                else:
                    c.public_rep[f] = v
        if c.current_drift:
            for k in list(c.current_drift):
                v = round(c.current_drift[k] * s.drift_decay, 4)
                if abs(v) < 0.005 or not c.alive:
                    del c.current_drift[k]
                else:
                    c.current_drift[k] = v
