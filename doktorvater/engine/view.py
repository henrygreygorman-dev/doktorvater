"""The player's view of the game: the only thing a UI or policy may read.

``player_view`` projects a ``GameState`` into a ``PlayerView`` that holds
player-visible information only. Hidden values (``*_true`` fields, hidden
traits, other characters' Insight and Rigor) never cross this boundary; the
one exception, per docs/08, is the player character's own true stats.
"""

from __future__ import annotations

import math

from pydantic import BaseModel, ConfigDict

from .calendar import GameDate
from .content import Content
from .model import HIDDEN_STATS, STAT_NAMES, ActionType, Decision, GameState, LogEntry, Position


class V(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class EstimateView(V):
    mean: float
    sd: float


class CharacterView(V):
    id: str
    name: str
    age: int
    alive: bool
    sex: str
    registered_religion: str
    background: str
    origin: str
    university_id: str | None
    position: Position
    discipline_id: str
    prestige: float
    traits: list[str]
    ideology: str
    romantic_axis: float
    advisor_ids: list[str]
    affinity_to_advisor: float
    stats_visible: dict[str, float]  # everything except Insight and Rigor
    estimates: dict[str, EstimateView]  # Insight and Rigor, as the player believes them


class PlayerCharacterView(CharacterView):
    """The character the player is playing: their own stats are known exactly."""

    stats: dict[str, float]
    conviction: float
    money: float
    private_income: float
    favor: float
    influence: float
    allocation: dict[ActionType, float]


class ChairView(V):
    discipline_id: str
    holder_id: str | None


class UniversityView(V):
    id: str
    name: str
    state: str
    prestige_by_discipline: dict[str, float]
    funding: float
    equipment_by_discipline: dict[str, float]
    chairs: list[ChairView]


class FindingView(V):
    id: str
    problem_id: str
    program_id: str
    type: str
    authors: dict[str, float]  # character id -> credit share
    published_term: int | None
    held: bool
    confidence: float  # 0..1
    importance_estimate: float
    depends_on: list[str]


class ProblemView(V):
    id: str
    program_id: str
    discipline_id: str
    name: str
    difficulty: float
    importance_estimate: float
    depends_on: list[str]
    player_progress: float
    closed: bool


class PlayerView(V):
    date: GameDate
    date_label: str
    game_over: str | None
    player: PlayerCharacterView
    characters: dict[str, CharacterView]
    universities: dict[str, UniversityView]
    problems: dict[str, ProblemView]
    findings: dict[str, FindingView]
    friendships: dict[str, float]  # relationship key -> friendship
    log: list[LogEntry]
    pending_decisions: list[Decision]


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x)) if x >= 0 else math.exp(x) / (1.0 + math.exp(x))


def _character_view(state: GameState, cid: str) -> dict:
    c = state.characters[cid]
    return dict(
        id=c.id,
        name=c.name,
        age=c.age(state.date.year),
        alive=c.alive,
        sex=c.sex,
        registered_religion=c.registered_religion,
        background=c.background,
        origin=c.origin,
        university_id=c.university_id,
        position=c.position,
        discipline_id=c.discipline_id,
        prestige=round(c.prestige, 2),
        traits=list(c.traits),
        ideology=c.ideology,
        romantic_axis=c.romantic_axis,
        advisor_ids=list(c.advisor_ids),
        affinity_to_advisor=c.affinity_to_advisor,
        stats_visible={s: c.stats_true.get(s) for s in STAT_NAMES if s not in HIDDEN_STATS},
        estimates={s: EstimateView(mean=e.mean, sd=e.sd) for s, e in sorted(c.stats_estimate.items())},
    )


def player_view(state: GameState, content: Content, log_tail: int | None = 200) -> PlayerView:
    p = state.player
    player = PlayerCharacterView(
        **_character_view(state, p.id),
        stats={s: p.stats_true.get(s) for s in STAT_NAMES},
        conviction=p.conviction,
        money=round(p.money, 2),
        private_income=p.private_income,
        favor=p.favor,
        influence=p.influence,
        allocation=dict(p.allocation),
    )
    characters = {cid: CharacterView(**_character_view(state, cid)) for cid in sorted(state.characters)}
    universities = {
        uid: UniversityView(
            id=u.id,
            name=u.name,
            state=u.state,
            prestige_by_discipline=dict(u.prestige_by_discipline),
            funding=u.funding,
            equipment_by_discipline=dict(u.equipment_by_discipline),
            chairs=[ChairView(discipline_id=ch.discipline_id, holder_id=ch.holder_id) for ch in u.chairs],
        )
        for uid, u in sorted(state.universities.items())
    }
    problems = {
        pid: ProblemView(
            id=pr.id,
            program_id=pr.program_id,
            discipline_id=pr.discipline_id,
            name=pr.name,
            difficulty=pr.difficulty,
            importance_estimate=pr.importance_estimate,
            depends_on=list(pr.depends_on),
            player_progress=pr.progress_true.get(p.id, 0.0),
            closed=pr.closed,
        )
        for pid, pr in sorted(state.problems.items())
    }
    findings = {
        fid: FindingView(
            id=f.id,
            problem_id=f.problem_id,
            program_id=f.program_id,
            type=f.type,
            authors={a.character_id: a.credit_share for a in f.authors},
            published_term=f.published_term,
            held=f.held,
            confidence=_sigmoid(f.confidence_logodds),
            importance_estimate=f.importance_estimate,
            depends_on=list(f.depends_on),
        )
        for fid, f in sorted(state.findings.items())
        # A held finding is secret to everyone but its authors.
        if not f.held or any(a.character_id == p.id for a in f.authors)
    }
    log = state.log if log_tail is None else state.log[-log_tail:]
    return PlayerView(
        date=state.date,
        date_label=str(state.date),
        game_over=state.game_over.reason if state.game_over else None,
        player=player,
        characters=characters,
        universities=universities,
        problems=problems,
        findings=findings,
        friendships={k: r.friendship for k, r in sorted(state.relationships.items())},
        log=[e.model_copy() for e in log],
        pending_decisions=[d.model_copy(deep=True) for d in state.pending_decisions],
    )
