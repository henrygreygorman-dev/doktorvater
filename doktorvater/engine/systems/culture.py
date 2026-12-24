"""Culture and patrons (12, D2).

Figures (``content/figures.yaml``) are real people as landmarks: fixed dates and places, no simulation. Circles
(``content/circles.yaml``) are where the player's Cultivate months go: a salon, the Musikverein, a learned society, a
Stammtisch, a student corporation, the academy. A circle trains Charm and Inspiration slowly, raises standing with
its camp of the public, makes friends of like taste, and now and then brings an encounter: an event from a
documented episode (``events.yaml``, hook ``encounter``), chosen among those whose figure is within reach.

A salon has a hostess, an NPC in each university town who decides who meets whom: the encounters come twice as
often with her as a friend. Salons were largely run by women; this is the historically grounded role the game
gives them (and a role for women outside the universities).

Patrons (D2.4): a patron figure (Alexander von Humboldt, ministers, princes) may take up a young scholar with promise,
for a reason (an important finding in the patron's fields, an encounter, a prize). The patronage lives on letters
(correspondence months each term); it brings a small grant, introductions (favor), weight in appointments within the
patron's fields, help with fieldwork costs and standing with the patron's camp, and the patron's views rub off. It
ends when the patron dies or falls from office, or drops a protégé their camp has come to distrust.
"""

from __future__ import annotations

from ..content import CircleDef, Content, FigureDef
from ..model import ActionType, Character, GameState, Patronage, Position
from . import currents
from .relationships import change as change_friendship
from .relationships import friendship

# --- figures ---------------------------------------------------------------------------------------------------------


def figure_active(content: Content, fid: str, year: int) -> bool:
    fg = content.figures.get(fid)
    return fg is not None and fg.place_in(year) is not None


def figure_near(content: Content, fid: str, year: int, university_id: str | None) -> bool:
    fg = content.figures.get(fid)
    if fg is None or university_id is None:
        return False
    pl = fg.place_in(year)
    return pl is not None and university_id in pl.near


def patron_active(fg: FigureDef, year: int) -> bool:
    pt = fg.patron
    if pt is None:
        return False
    end = pt.to if pt.to is not None else fg.years[1]
    return pt.from_ <= year <= min(end, fg.years[1])


# --- circles ---------------------------------------------------------------------------------------------------------


def circle_name(state: GameState, content: Content, cd: CircleDef, university_id: str | None) -> str:
    return cd.names.get(university_id or "", cd.name)


def available(state: GameState, content: Content, c: Character) -> list[tuple[CircleDef, str | None]]:
    """Circles open to someone: (circle, why not) — why not is None when they may join."""
    year = state.date.year
    out = []
    for cd in content.circles.values():
        why = None
        if cd.from_ is not None and year < cd.from_:
            continue
        if cd.disciplines and c.discipline_id not in cd.disciplines:
            continue
        if cd.max_age is not None and c.age(year) > cd.max_age:
            why = "for the young"
        elif cd.academicians and not any(c.id in a.member_ids for a in state.academies.values()):
            why = "for members of an academy"
        elif cd.kind in ("salon", "musikverein", "stammtisch", "corporation") and c.university_id is None:
            why = "needs a university town"
        out.append((cd, why))
    return out


def set_circle(state: GameState, content: Content, c: Character, circle_id: str | None) -> None:
    if circle_id is None:
        c.circle = None
        return
    for cd, why in available(state, content, c):
        if cd.id == circle_id:
            if why:
                raise ValueError(f"{cd.name} is {why}")
            c.circle = circle_id
            return
    raise ValueError(f"no circle {circle_id} open to {c.name}")


def host(state: GameState, content: Content, university_id: str) -> Character:
    """The salon's hostess in a university town (made the first time anyone asks)."""
    from ..characters import generate_character

    hid = state.salon_hosts.get(university_id)
    h = state.characters.get(hid or "")
    if h is not None and h.alive:
        return h
    uni = content.universities[university_id]
    disc = next(iter(content.disciplines))
    h = generate_character(state, content, university=uni, discipline_id="philology" if "philology" in content.disciplines else disc,
                           position=Position.NONE, birth_year=state.date.year - state.rng.randint(32, 55), sex="female")
    h.university_id = None
    h.occupation = "Salonnière"
    state.characters[h.id] = h
    state.salon_hosts[university_id] = h.id
    return h


def term_update(state: GameState, content: Content, budgets: dict) -> None:
    """The player's circle: what their cultivation months bring this term."""
    p = state.player
    if not p.alive or p.circle is None or p.id not in budgets or p.circle not in content.circles:
        return
    cd = content.circles[p.circle]
    if any(cd.id == x.id and why for x, why in available(state, content, p)) or not any(
            cd.id == x.id for x, _ in available(state, content, p)):
        p.circle = None  # no longer open (aged out, moved away, lost a post)
        return
    m = budgets[p.id].months.get(ActionType.CULTIVATE, 0.0)
    if m <= 0:
        return
    cs = content.culture
    from .events import set_stat

    for stat, w in sorted(cd.stats.items()):
        set_stat(state, content, p, stat, cs.stat_per_month * m * w)
    if cd.faction:
        currents.add_public(content, p, cd.faction, cs.rep_per_month * m)
    # friends of like taste: at your university, or (learned societies) in your field everywhere
    if cd.kind == "learned_society":
        pool = [x for x in state.living_in(Position.PRIVATDOZENT, Position.EXTRAORDINARIUS, Position.ORDINARIUS)
                if x.discipline_id in cd.disciplines and x.university_id != p.university_id and x.id != p.id]
    else:
        pool = [x for x in state.living_at(p.university_id, Position.PRIVATDOZENT, Position.EXTRAORDINARIUS,
                                           Position.ORDINARIUS, Position.EMERITUS) if x.id != p.id]
    pool = [x for x in pool if abs(x.romantic_axis - cd.taste) <= 0.7]
    for other in state.rng.sample(pool, min(2, len(pool))):
        change_friendship(state, p.id, other.id, cs.friendship_per_month * m * p.stats_true.charm / 10.0)
    chance = min(cs.encounter_max, cs.encounter_per_month * m)
    if cd.hosted and p.university_id is not None:
        h = host(state, content, p.university_id)
        change_friendship(state, p.id, h.id, cs.host_friendship_per_month * m * p.stats_true.charm / 10.0)
        if friendship(state, p.id, h.id) >= content.balance.relationships.friend_threshold:
            chance = min(1.0, chance * cs.host_friend_encounters)
    last = state.last_encounter_term
    if last is not None and state.date.index - last < cs.encounter_gap_terms:
        return
    if state.rng.bernoulli(chance):
        encounter(state, content, cd)


def encounter_candidates(state: GameState, content: Content, cd: CircleDef) -> list:
    from .events import Ctx, _conditions_hold, _eligible_now

    p = state.player
    out = []
    for eid in sorted(content.events):
        ev = content.events[eid]
        if ev.trigger.hook != "encounter":
            continue
        kinds = ev.trigger.data_in.get("circle")
        if kinds and cd.kind not in kinds and cd.id not in kinds:
            continue
        if not _eligible_now(state, ev):
            continue
        if ev.trigger.once_per_target and f"{ev.id}:{p.id}" in state.event_history:
            continue
        if not _conditions_hold(state, content, ev, Ctx(ev, {}, {"circle": cd.id}, p.id)):
            continue
        out.append(ev)
    return out


def encounter(state: GameState, content: Content, cd: CircleDef) -> bool:
    """One encounter, chosen among the documented episodes within reach (weighted by their chance)."""
    from .events import try_fire

    cands = encounter_candidates(state, content, cd)
    if not cands:
        return False
    ev = state.rng.weighted_choice(cands, [max(0.01, e.trigger.chance) for e in cands])
    if try_fire(state, content, ev, data={"circle": cd.id, "circle_name": circle_name(state, content, cd, state.player.university_id)},
                force=True):
        state.last_encounter_term = state.date.index
        return True
    return False


# --- research fodder and feedback -------------------------------------------------------------------------------------


def fodder(state: GameState, content: Content, c: Character, program_id: str, n: int = 2) -> int:
    """An encounter turns a scholar's mind to a program: they learn some of its open questions."""
    from . import awareness, problems

    found = 0
    # The questions worth hearing of first: named ones, by how important they look.
    for pr in sorted(problems.open_problems(state), key=lambda x: (x.minor, -x.importance_estimate, x.id)):
        if pr.program_id != program_id or awareness.knows(c, pr):
            continue
        if awareness.learn(state, c, pr, "The encounter turns your mind to a question", tell_minor=True):
            found += 1
            if found >= n:
                break
    return found


def on_publication(state: GameState, content: Content, author: Character, program_id: str) -> None:
    """Scholars' work feeds back into the culture (D2.3): an artist drawing on a program carries its authors."""
    year = state.date.year
    for fg in content.figures.values():
        fo = fg.feeds_on
        if fo is None or program_id not in fo.programs or not fo.years[0] <= year <= fo.years[1]:
            continue
        for fid, v in sorted(fo.factions.items()):
            currents.add_public(content, author, fid, v)


# --- patrons -----------------------------------------------------------------------------------------------------------


def patron_of(state: GameState, content: Content, c: Character) -> FigureDef | None:
    pg = state.patronage.get(c.id)
    return content.figures.get(pg.figure_id) if pg is not None else None


def take_up(state: GameState, content: Content, c: Character, figure_id: str, strength: float = 40.0) -> bool:
    """A patron takes notice (or, already a patron, warms)."""
    fg = content.figures.get(figure_id)
    if fg is None or not patron_active(fg, state.date.year) or not c.alive:
        return False
    pg = state.patronage.get(c.id)
    if pg is not None:
        if pg.figure_id == figure_id:
            pg.strength = min(100.0, pg.strength + strength / 2)
            return True
        if pg.strength >= strength:
            return False  # one patron at a time; a strong one is not given up for a passing interest
    state.patronage[c.id] = Patronage(figure_id=figure_id, strength=round(strength, 1), since_term=state.date.index)
    state.add_log(f"{fg.name} takes up {c.name}: letters, introductions and a word in the right ear.", kind="patron",
                  character_ids=[c.id])
    if c.id == state.player_character_id:
        from .research import _notice

        _notice(state, f"{fg.name} has taken notice of your work and offers patronage: a small grant, introductions, "
                       f"and a word in the right ear when chairs in {fg.name.split()[-1]}'s fields fall vacant. A patron "
                       f"expects letters: keep at least {content.culture.patron_letters:g} months of correspondence a "
                       f"term, or the patronage cools. Their views will rub off on you.")
    return True


def end_patronage(state: GameState, content: Content, cid: str, why: str) -> None:
    pg = state.patronage.pop(cid, None)
    c = state.characters.get(cid)
    if pg is None or c is None:
        return
    fg = content.figures.get(pg.figure_id)
    name = fg.name if fg else "Their patron"
    state.add_log(f"{c.name} loses the patronage of {name}: {why}.", kind="patron", character_ids=[cid])
    if c.alive and cid == state.player_character_id:
        from . import stress
        from .research import _notice

        stress.add(state, content, c, 8.0 * pg.strength / 50.0, f"losing {name}'s patronage")
        _notice(state, f"You have lost the patronage of {name}: {why}.")


def standing_bonus(state: GameState, content: Content, c: Character, discipline_id: str) -> float:
    """A patron's word in an appointment within their fields."""
    pg = state.patronage.get(c.id)
    if pg is None:
        return 0.0
    fg = content.figures.get(pg.figure_id)
    if fg is None or fg.patron is None or discipline_id not in fg.patron.disciplines:
        return 0.0
    return content.culture.patron_standing * pg.strength


def fieldwork_share(state: GameState, content: Content, c: Character) -> float:
    """The share of fieldwork costs a patron pays."""
    pg = state.patronage.get(c.id)
    return content.culture.patron_fieldwork * pg.strength / 100.0 if pg is not None else 0.0


def patron_term(state: GameState, content: Content) -> None:
    """Letters keep a patronage warm; without them it cools (the player's and NPCs' alike)."""
    cs = content.culture
    for cid in sorted(state.patronage):
        pg = state.patronage[cid]
        c = state.characters.get(cid)
        if c is None or not c.alive:
            del state.patronage[cid]
            continue
        letters = min(1.0, c.correspond_months / cs.patron_letters) if cs.patron_letters > 0 else 1.0
        pg.strength = round(max(0.0, min(100.0, pg.strength + cs.patron_gain * letters - cs.patron_decay)), 2)
        if pg.strength <= 0:
            end_patronage(state, content, cid, "the letters stopped")


def year_end(state: GameState, content: Content) -> None:
    """Patrons give, notice, die, and drop; NPC patronage too, sparsely."""
    cs = content.culture
    year = state.date.year
    for cid in sorted(state.patronage):
        pg = state.patronage[cid]
        c = state.characters.get(cid)
        fg = content.figures.get(pg.figure_id)
        if c is None or fg is None or fg.patron is None:
            state.patronage.pop(cid, None)
            continue
        if not patron_active(fg, year + 1):
            end_patronage(state, content, cid, f"{fg.name} has died" if year + 1 > fg.years[1] else f"{fg.name} has left office")
            continue
        if fg.patron.faction and c.public_rep.get(fg.patron.faction, 0.0) <= cs.patron_drop_rep:
            end_patronage(state, content, cid, "their camp has come to distrust you")
            continue
        w = pg.strength / 100.0
        c.money = round(c.money + fg.patron.grant * w, 2)
        c.favor = round(c.favor + cs.patron_favor * w, 2)
        if fg.patron.faction:
            currents.add_public(content, c, fg.patron.faction, cs.patron_rep * w)
        for cur, v in sorted(fg.patron.stance.items()):
            currents.drift(c, cur, v * cs.patron_drift * w)
    _notice_promise(state, content)


def _notice_promise(state: GameState, content: Content) -> None:
    """Each active patron may take up the most promising young scholar who published something important in their
    fields this past year (the player among them)."""
    cs = content.culture
    year = state.date.year
    since = state.date.index - 2
    recent: dict[str, list[tuple[str, float]]] = {}
    for f in reversed(state.findings.values()):  # newest first; held work older than ten years is not news
        if f.completed_term < since - 30:
            break
        if f.published_term is None or f.published_term < since or f.importance_estimate < cs.patron_notice_importance:
            continue
        disc = state.problems[f.problem_id].discipline_id
        for a in f.authors:
            recent.setdefault(disc, []).append((a.character_id, f.importance_estimate * a.credit_share))
    if not recent:
        return
    for fid in sorted(content.figures):
        fg = content.figures[fid]
        if not patron_active(fg, year) or fg.patron is None:
            continue
        best: list[tuple[float, str]] = []
        for d in fg.patron.disciplines:
            for cid, w in recent.get(d, []):
                c = state.characters.get(cid)
                if c is None or not c.alive or c.age(year) > cs.patron_notice_max_age or cid in state.patronage:
                    continue
                best.append((w, cid))
        best.sort(key=lambda x: (-x[0], x[1]))
        for _, cid in best[: cs.patron_npc_per_year]:
            if state.rng.bernoulli(cs.patron_notice_chance):
                take_up(state, content, state.characters[cid], fid)
