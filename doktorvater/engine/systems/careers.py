"""Lives outside the chair (10, M10.3–10.5), and contracts with industry.

Historically most doctors never held a chair. After the doctorate each new
doctor habilitates or takes a post outside the universities (content/careers.yaml);
Privatdozenten who wait too long go the same way. A career has its own
obligation (instead of teaching), income (instead of a salary), research and
prestige multipliers, and sometimes a student. People in careers go on
researching and publishing, stay in the lineage, can be heirs, and a strong
enough record brings a call back to a chair.

Women who complete the doctorate take the careers open to them while the
universities are closed to them.

From the 1860s, dyestuff firms offer professors of chemistry contracts: money
for a share of their research months, later publication of what they find
under contract, and the risk that students are hired away.
"""

from __future__ import annotations

from ..content import CareerDef, Content
from ..decisions import open_decision, register_resolver
from ..model import Character, DecisionOption, GameState, Position
from . import rules

CONTRACT_OFFER = "contract_offer"
CAREER_CHOICE = "career_choice"


def career(content: Content, c: Character) -> CareerDef | None:
    return content.careers.careers.get(c.career_id or "") if c.career_id else None


def in_career(c: Character) -> bool:
    return c.career_id is not None and c.position == Position.NONE


def _barred_from_posts(state: GameState, content: Content, c: Character) -> bool:
    return rules.blocking_rule(state, content, c, "posts", c.university_id) is not None


def options(state: GameState, content: Content, c: Character) -> list[CareerDef]:
    """The careers open to ``c`` now."""
    year = state.date.year
    barred = _barred_from_posts(state, content, c)
    out = []
    for cd in content.careers.careers.values():
        if not cd.years[0] <= year <= cd.years[1]:
            continue
        if cd.disciplines is not None and c.discipline_id not in cd.disciplines:
            continue
        if cd.confession is not None and c.registered_religion not in cd.confession:
            continue
        if cd.needs_means and c.private_income < cd.needs_means:
            continue
        if cd.women_only and c.sex != "female":
            continue
        if c.sex == "female" and barred and not cd.women:
            continue
        out.append(cd)
    return out


def choose(state: GameState, content: Content, c: Character) -> CareerDef | None:
    opts = sorted(options(state, content, c), key=lambda x: x.id)
    if not opts:
        return None
    return state.rng.weighted_choice(opts, [cd.weight for cd in opts])


def take(state: GameState, content: Content, c: Character, cd: CareerDef, why: str) -> None:
    """``c`` leaves (or never enters) the universities for ``cd``. The work goes on."""
    for uid in sorted(state.universities):
        for chair in state.universities[uid].chairs:
            if chair.holder_id == c.id:
                chair.holder_id = None
    c.position = Position.NONE
    c.career_id = cd.id
    c.occupation = None
    c.career_term = state.date.index
    if c.left_academia_term is None and not _barred_from_posts(state, content, c):
        c.left_academia_term = state.date.index  # (the barred stay listed for chairs: a petition may open one)
    state.add_log(f"{c.name} {why}: {cd.name.lower()}.", kind="career", character_ids=[c.id])


def pick_occupation(state: GameState, content: Content, c: Character, year: int | None = None) -> str | None:
    """A living outside the universities for someone leaving without a research career (careers.yaml).

    Picked from the character's id, not the game's random numbers: naming a life changes nothing else.
    """
    import zlib

    year = state.date.year if year is None else year
    opts = [o for o in content.careers.occupations
            if o.years[0] <= year <= o.years[1]
            and (o.disciplines is None or c.discipline_id in o.disciplines)
            and (o.women or c.sex != "female")
            and (not o.doctors or c.doctorate_term is not None)]
    if not opts:
        return None
    total = sum(o.weight for o in opts)
    x = (zlib.crc32(c.id.encode()) % 10_000) / 10_000 * total
    for o in opts:
        x -= o.weight
        if x < 0:
            return o.name
    return opts[-1].name


def leave_chance(state: GameState, content: Content, s: Character) -> float:
    """The chance a new doctor takes a post outside the universities instead of habilitating."""
    lv = content.careers.leaving
    if not lv:
        return 0.0
    chance = lv.get("base", 0.5)
    if s.private_income <= 0:
        chance += lv.get("no_means", 0.0)
    if _barred_from_posts(state, content, s):
        chance += lv.get("barred", 1.0)
    adv = state.characters.get(s.advisor_ids[0]) if s.advisor_ids else None
    if adv is not None and eminent(state, content, adv):
        chance += lv.get("eminent_teacher", 0.0)
    chance += lv.get("affinity", 0.0) * max(0.0, s.affinity_to_advisor - 50.0)
    return max(lv.get("min", 0.0), min(lv.get("max", 1.0), chance))


def eminent(state: GameState, content: Content, c: Character) -> bool:
    """In the top share of the field's professors by prestige (10, M10.2)."""
    share = content.balance.students.npc_school_top_share

    def build() -> dict[str, float]:
        by: dict[str, list[float]] = {}
        for x in state.living_characters():
            if x.position in (Position.ORDINARIUS, Position.EXTRAORDINARIUS):
                by.setdefault(x.discipline_id, []).append(x.prestige)
        return {d: sorted(v, reverse=True)[max(0, int(len(v) * share) - 1)] for d, v in by.items()}

    cut = state.term_cached(("eminent",), build).get(c.discipline_id)
    return cut is not None and c.prestige >= cut


def after_doctorate(state: GameState, content: Content, s: Character) -> bool:
    """A new doctor decides. Returns True if they took a career outside the universities."""
    if s.id == state.player_character_id:
        _offer_careers(state, content, s)  # the player chooses; they go on as a doctor meanwhile
        return False
    if not state.rng.bernoulli(leave_chance(state, content, s)):
        return False
    cd = choose(state, content, s)
    if cd is None:
        return False
    adv = state.characters.get(s.advisor_ids[0]) if s.advisor_ids else None
    under = f" under {adv.name}" if adv else ""
    take(state, content, s, cd, f"takes the doctorate{under} and leaves the universities")
    return True


def _offer_careers(state: GameState, content: Content, s: Character) -> None:
    opts = sorted(options(state, content, s), key=lambda cd: (-cd.weight, cd.id))[:4]
    if not opts:
        return
    barred = _barred_from_posts(state, content, s)
    choices = [] if barred else [DecisionOption(id="habilitate", label="Habilitate and wait for a chair")]
    choices += [DecisionOption(id=cd.id, label=f"{cd.name}: {cd.income:,.0f} ℳ a year, {cd.obligation:g} months a term "
                                                   f"of duties, research ×{cd.research_factor(s.discipline_id):g}")
                for cd in opts]
    text = (f"{s.name} has the doctorate. Most doctors never hold a chair: a post outside the universities pays now, "
            f"and the work can go on.")
    if barred:
        text = f"{s.name} has the doctorate, but the universities are closed to her. What will she do?"
    open_decision(state, CAREER_CHOICE, text, choices, character_id=s.id)


@register_resolver(CAREER_CHOICE)
def _resolve_career(state: GameState, content: Content, d, option_id: str) -> None:  # type: ignore[no-untyped-def]
    c = state.characters.get(d.character_id or "")
    cd = content.careers.careers.get(option_id)
    if c is not None and c.alive and cd is not None and c.position in (Position.PRIVATDOZENT, Position.NONE):
        take(state, content, c, cd, "leaves the universities")


def obligation(content: Content, c: Character) -> float:
    cd = career(content, c)
    return cd.obligation if cd is not None and c.position == Position.NONE else 0.0


def income(content: Content, c: Character) -> float | None:
    """Yearly income of a career (instead of a salary), or None."""
    cd = career(content, c)
    return cd.income if cd is not None and c.position == Position.NONE else None


def research_factor(content: Content, c: Character, discipline_id: str) -> float:
    cd = career(content, c)
    f = cd.research_factor(discipline_id) if cd is not None and c.position == Position.NONE else 1.0
    if c.contract_until is not None:
        f *= 1.0 - float(content.careers.contracts.get("share", 0.0))
    if c.commission_id is not None:  # D6.4: a seat on a ministerial commission
        f *= 1.0 - content.fields.commissions.share
    return f


def prestige_factor(content: Content, c: Character, year: int | None = None) -> float:
    cd = career(content, c)
    f = cd.prestige if cd is not None and c.position == Position.NONE else 1.0
    u = content.universities.get(c.university_id or "")
    t = content.fields.technical
    if u is not None and u.kind == "technische_hochschule" and (year is None or year < t.doctorates_from):
        f *= t.prestige_factor  # D6.5: the status gap
    return f


def student_capacity(content: Content, c: Character) -> int:
    cd = career(content, c)
    if cd is None or c.position != Position.NONE or cd.students <= 0 or c.prestige < cd.students_min_prestige:
        return 0
    return cd.students


def school_builder(state: GameState, content: Content, c: Character) -> bool:
    """An NPC professor who builds a school (10, M10.2): eminent, or with an institute, or Gregarious and Ambitious."""
    if c.position not in (Position.ORDINARIUS, Position.EXTRAORDINARIUS) or c.university_id is None:
        return False
    traits = set(c.traits) | set(c.hidden_traits)
    if {"gregarious", "ambitious"} <= traits:
        return True
    if c.discipline_id in state.universities[c.university_id].institutes:
        return True
    return eminent(state, content, c)


def name_schools(state: GameState, content: Content) -> None:
    """NPC schools with enough members get a name in the log, so rivals show as dynasties (10, M10.2)."""
    from .appointments import _lineage_ids as lineage_ids

    need = content.balance.students.school_name_members
    children: dict[str, list[str]] = {}  # doctors only: a school is its doctors
    for c in state.characters.values():
        if c.doctorate_term is not None:
            for a in c.advisor_ids[:1]:
                children.setdefault(a, []).append(c.id)
    mine = lineage_ids(state)
    named = set(state.schools)
    for root_id in sorted(children):
        root = state.characters.get(root_id)
        if root is None or root_id in named or root_id in mine or root.university_id is None:
            continue
        if any(a in named for a in root.advisor_ids):
            continue  # part of a school already named
        if len(children.get(root_id, ())) < content.balance.students.school_name_direct:
            continue
        size, stack = 0, list(children[root_id])
        while stack and size < need:
            x = stack.pop()
            size += 1
            stack.extend(children.get(x, ()))
        if size < need:
            continue
        uni = state.universities[root.university_id].name
        taken = set(state.schools.values())
        name = f"the {uni} school"
        if name in taken:
            name = f"the school of {root.name}"
        state.schools[root_id] = name
        state.add_log(f"People speak of {name}: {root.name} and {size} students and their students, in "
                      f"{content.disciplines[root.discipline_id].name}.", kind="school", character_ids=[root_id])


def called_back(state: GameState, content: Content, c: Character) -> bool:
    """A record strong enough for a chair to call them back."""
    return in_career(c) and c.prestige >= content.careers.call_back_prestige


# --- yearly ------------------------------------------------------------------------------------


def year_end(state: GameState, content: Content) -> None:
    for c in state.living_characters():
        cd = career(content, c)
        if cd is not None and c.position == Position.NONE:
            lo, hi = content.balance.stats.min, content.balance.stats.max
            if cd.respectability:
                c.stats_true.set("respectability", max(lo, min(hi, c.stats_true.respectability + cd.respectability)))
            c.favor += cd.favor
            c.influence += cd.influence
    _contracts(state, content)
    name_schools(state, content)


def _firm(state: GameState, content: Content, discipline_id: str | None = None) -> str | None:
    firms = [f["name"] for f in content.careers.contracts.get("firms", []) if f["from"] <= state.date.year
             and (discipline_id is None or discipline_id in f.get("disciplines", ["chemistry"]))]  # D6.5: engineering firms
    return state.rng.choice(sorted(firms)) if firms else None


def _contracts(state: GameState, content: Content) -> None:
    k = content.careers.contracts
    if not k:
        return
    year = state.date.year
    rng = state.rng
    for c in sorted(state.living_characters(), key=lambda x: x.id):
        if c.contract_until is not None and c.contract_until < year:
            c.contract_until, c.contract_firm = None, None
            if c.id == state.player_character_id:
                state.add_log(f"{c.name}'s contract with industry ends.", kind="career", character_ids=[c.id])
        if c.contract_until is not None:
            _hire_away(state, content, c)
            continue
        if (c.position != Position.ORDINARIUS or c.discipline_id not in k.get("disciplines", [])
                or c.prestige < k.get("min_prestige", 0) or not rng.bernoulli(k.get("offer_chance", 0))):
            continue
        firm = _firm(state, content, c.discipline_id)
        if firm is None:
            continue
        if c.id == state.player_character_id:
            _offer_player(state, content, c, firm)
            continue
        p = k.get("npc_accept", 0.5)
        traits = set(c.traits) | set(c.hidden_traits)
        if "ambitious" in traits:
            p *= 2
        if "honest" in traits:
            p *= 0.5
        if rng.bernoulli(min(0.95, p)):
            sign(state, content, c, firm)


def sign(state: GameState, content: Content, c: Character, firm: str) -> None:
    k = content.careers.contracts
    c.contract_until = state.date.year + int(k.get("years", 5))
    c.contract_firm = firm
    state.add_log(f"{c.name} signs a contract with {firm}.", kind="career", character_ids=[c.id])
    if c.id != state.player_character_id:
        from . import knowledge

        knowledge.public_act(state, c, f"signed a contract with {firm}, {state.date.year}")


def _offer_player(state: GameState, content: Content, c: Character, firm: str) -> None:
    k = content.careers.contracts
    open_decision(
        state, CONTRACT_OFFER,
        f"{firm} offers {c.name} a contract: {k.get('money', 0):,.0f} ℳ a year for {k.get('years', 5)} years, for "
        f"{float(k.get('share', 0)):.0%} of your research months on the firm's problems. What you find under contract "
        f"appears {k.get('delay_terms', 2)} terms later, and the firm may hire your students away.",
        [DecisionOption(id="sign", label=f"Sign with {firm}"), DecisionOption(id="decline", label="Decline")],
        character_id=c.id, payload={"firm": firm},
    )


@register_resolver(CONTRACT_OFFER)
def _resolve_offer(state: GameState, content: Content, d, option_id: str) -> None:  # type: ignore[no-untyped-def]
    c = state.player
    if option_id == "sign" and c.alive and c.contract_until is None:
        sign(state, content, c, d.payload["firm"])


def contract_income(content: Content, c: Character) -> float:
    """Marks per year from a contract."""
    return float(content.careers.contracts.get("money", 0.0)) if c.contract_until is not None else 0.0


def on_publish(state: GameState, content: Content, c: Character, discipline_id: str) -> None:
    """A result under contract in the firm's field pays a bonus."""
    k = content.careers.contracts
    if c.contract_until is not None and discipline_id in k.get("disciplines", []):
        c.money += float(k.get("solved_bonus", 0.0))


def _hire_away(state: GameState, content: Content, c: Character) -> None:
    from .lineage import current_students

    k = content.careers.contracts
    if not state.rng.bernoulli(k.get("hire_away_chance", 0.0)):
        return
    doctors = [s for s in current_students(state, c.id) if s.doctorate_term is None and s.position == Position.STUDENT]
    if not doctors:
        return
    s = state.rng.choice(sorted(doctors, key=lambda x: x.id))
    cd = content.careers.careers.get("industrial_chemist")
    if cd is None:
        return
    s.advisor_ids = list(s.advisor_ids)
    take(state, content, s, cd, f"is hired away by {c.contract_firm} before finishing the doctorate")
