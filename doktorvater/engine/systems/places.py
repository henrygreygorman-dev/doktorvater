"""The German-speaking world (12, D7.4): languages, borders between blocs, and refuge.

Each university teaches in a language (``languages`` in world.yaml, by year: Pest turns to Hungarian in 1844);
a scholar can be called only where they can teach (``languages`` of their name group). A call across blocs (to
Switzerland, Austria, Hungary) is less often accepted and costs a little standing with the faculty, unless the
state hires foreigners because it must (Zurich). Refuge states take those a campaign has driven out.
"""

from __future__ import annotations

from ..content import Content
from ..model import Chair, Character, GameState, Position


def language(state: GameState, content: Content, university_id: str) -> str:
    u = content.universities.get(university_id)
    return u.language_in(state.date.year) if u is not None else "german"


def speaks(content: Content, c: Character, lang: str) -> bool:
    g = content.name_groups.get(c.origin)
    return lang in (g.languages if g is not None else ["german"])


def can_teach_at(state: GameState, content: Content, c: Character, university_id: str) -> bool:
    return speaks(content, c, language(state, content, university_id))


def bloc(state: GameState, content: Content, university_id: str | None) -> str | None:
    u = state.universities.get(university_id or "")
    if u is None:
        return None
    p = content.polities.get(u.state)
    return p.bloc if p is not None else None


def crosses_border(state: GameState, content: Content, c: Character, university_id: str) -> bool:
    """Whether a call to this university takes ``c`` into another bloc (only for those who hold a post now)."""
    mine = bloc(state, content, c.university_id)
    return mine is not None and mine != bloc(state, content, university_id)


def standing_penalty(state: GameState, content: Content, c: Character, university_id: str) -> float:
    u = state.universities.get(university_id)
    p = content.polities.get(u.state) if u is not None else None
    if p is None or p.hires_foreigners or not crosses_border(state, content, c, university_id):
        return 0.0
    return content.campaigns.settings.cross_border_standing


def is_refuge(state: GameState, content: Content, university_id: str) -> bool:
    u = state.universities.get(university_id)
    p = content.polities.get(u.state) if u is not None else None
    return bool(p is not None and p.refuge)


def may_go(state: GameState, content: Content, c: Character, university_id: str) -> bool:
    """Whether ``c`` could take a post there: it exists, they can teach in its language, no rule bars them."""
    from . import rules

    if university_id not in state.universities or university_id == c.university_id:
        return False
    if not can_teach_at(state, content, c, university_id):
        return False
    return rules.blocking_rule(state, content, c, "posts", university_id) is None


def seat(state: GameState, content: Content, c: Character, university_id: str) -> str:
    """Seat ``c`` at a university outside the appointment round: an empty chair in their field if there is one
    (its vacancy withdrawn), else a new extraordinary professorship. Returns the rank."""
    from . import lifecycle

    uni = state.universities[university_id]
    lifecycle.vacate_positions(state, c)
    idx = next((i for i, ch in enumerate(uni.chairs) if ch.discipline_id == c.discipline_id and ch.holder_id is None),
               None)
    if idx is None:
        uni.chairs.append(Chair(discipline_id=c.discipline_id, rank="extraordinarius"))
        idx = len(uni.chairs) - 1
    state.vacancies = [v for v in state.vacancies if not (v.university_id == university_id and v.chair_index == idx)]
    chair = uni.chairs[idx]
    chair.holder_id = c.id
    c.university_id = university_id
    c.position = Position.ORDINARIUS if chair.rank == "ordinarius" else Position.EXTRAORDINARIUS
    c.occupation = None
    c.career_id = None
    c.left_academia_term = None
    if not c.allocation:
        c.allocation = dict(content.balance.default_allocation)
    return chair.rank
