"""The player's view of the game: the only thing a UI or policy may read.

``player_view`` projects a ``GameState`` into a ``PlayerView`` that holds
player-visible information only. Hidden values (``*_true`` fields, hidden
traits, other characters' Insight and Rigor, others' exact progress, held
findings of others) never cross this boundary; the one exception, per
docs/08, is the player character's own true stats and own progress.

Building a view never touches the RNG, so looking at the game can't change it.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from . import formulas as F
from .calendar import GameDate
from .content import Content
from .model import HIDDEN_STATS, STAT_NAMES, ActionType, Decision, GameState, LogEntry, Position
from .systems import economy, lineage, problems, research, students, testing
from .systems.budget import compute_budget
from .systems.events import LOOKED_AWAY, SEEN, SHATTERING  # noqa: F401  (decision kinds the UI stages differently)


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
    death_year: int | None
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


class BudgetView(V):
    """Next term's budget for the player character, given the current allocation."""

    work_months: float
    teaching_months: float
    scutwork_multiplier: float
    slipped_months: float
    months: dict[ActionType, float]
    in_debt: bool
    income_per_term: float
    household_need_per_term: float


class PlayerCharacterView(CharacterView):
    """The character the player is playing: their own stats are known exactly."""

    stats: dict[str, float]
    conviction: float
    money: float
    private_income: float
    favor: float
    influence: float
    allocation: dict[ActionType, float]
    current_problem_id: str | None
    reading: bool
    budget: BudgetView | None
    replicating_finding_id: str | None
    replication_months_left: float


class ChairView(V):
    discipline_id: str
    holder_id: str | None
    rank: str  # ordinarius | extraordinarius


class VacancyView(V):
    id: str
    university_id: str
    university_name: str
    discipline_id: str
    rank: str
    opened_term: int
    candidate_ids: list[str]
    player_lobbied_for: list[str]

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
    problem_name: str
    program_id: str
    type: str
    authors: dict[str, float]  # character id -> credit share
    author_names: list[str]
    completed_term: int
    published_term: int | None
    held: bool
    scooped: bool
    rushed: bool
    confidence: float  # 0..1
    importance_estimate: float
    depends_on: list[str]
    discipline_id: str
    built_on: int
    replications: list[ReplicationView]
    refuted: bool
    refuted_term: int | None


class ReplicationView(V):
    character_id: str
    name: str
    term: int
    confirmed: bool


class ReckoningFinding(V):
    """At the end, the truth about one finding."""

    finding_id: str
    problem_name: str
    authors: list[str]  # names
    sound: bool
    refuted: bool
    confidence: float
    importance_estimate: float
    importance_revealed: float


class LedgerEntryView(V):
    kind: str  # act | knowing_contribution | omission | consequence | accomplishment
    text: str
    year: int
    affected: list[str]  # names


class ReckoningNode(V):
    character_id: str
    name: str
    depth: int
    estimated_contribution: float
    revealed_contribution: float
    ledger: list[LedgerEntryView]  # everything, hidden entries included: posterity sees it all


class Reckoning(V):
    """Posterity's verdict, shown only once the game is over (08 "End screen")."""

    lineage_score_estimated: float
    lineage_score_revealed: float
    lineage: list[ReckoningNode]
    wrongly_refuted: list[ReckoningFinding]  # sound work the world threw out: credit lost
    undetected_errors: list[ReckoningFinding]  # unsound work the world still believes (confidence >= 50%)
    lineage_findings: list[ReckoningFinding]


class ProblemView(V):
    id: str
    program_id: str
    program_name: str
    discipline_id: str
    name: str
    type: str
    minor: bool
    difficulty: float  # in content units (1..12)
    importance_estimate: float
    requires: list[str]
    closed: bool
    finding_id: str | None
    attemptable: bool  # by the player character, now
    player_progress: float  # fraction 0..1
    player_months_left: float | None  # research-months at the player's current rate
    rumors: dict[str, float]  # other character id -> fraction of the way, as heard


class StudentView(V):
    """One of the player character's current doctoral students, as their advisor knows them."""

    id: str
    name: str
    age: int
    background: str
    registered_religion: str
    origin: str
    traits: list[str]
    terms_enrolled: int
    terms_until_eligible: int  # 0 once the minimum time has passed
    has_publication: bool
    terms_until_gives_up: int
    estimates: dict[str, EstimateView]
    exam: dict[str, float]
    letter: dict[str, float]
    stats_visible: dict[str, float]
    affinity: float
    self_funded: bool
    current_problem_id: str | None
    current_problem_name: str | None
    progress: float  # the advisor knows how far along their own student is
    advising_weight: float
    advised_months_last_term: float


class CandidateView(V):
    id: str
    name: str
    age: int
    sex: str
    background: str
    registered_religion: str
    origin: str
    traits: list[str]
    exam: dict[str, float]
    letter: dict[str, float]
    letter_writer: str | None
    self_funded: bool


class LineageNodeView(V):
    id: str
    name: str
    depth: int
    parent_id: str | None
    birth_year: int
    death_year: int | None
    alive: bool
    position: Position
    university: str | None
    discipline_id: str
    affinity_to_advisor: float
    prestige: float
    estimated_contribution: float  # from published findings: importance estimate x confidence x credit
    is_player: bool
    was_player: bool


class PlayerView(V):
    date: GameDate
    date_label: str
    game_over: str | None
    currency: str
    player: PlayerCharacterView
    characters: dict[str, CharacterView]  # academics, lineage members and current candidates
    universities: dict[str, UniversityView]
    problems: dict[str, ProblemView]
    findings: dict[str, FindingView]
    friendships: dict[str, float]  # other character id -> the player's friendship with them
    vacancies: list[VacancyView]  # chairs the faculties will fill next term
    students: list[StudentView]
    student_capacity: int
    candidates: list[CandidateView]  # the player's recruitment pool, while open
    lineage: list[LineageNodeView]  # depth-first from the founder
    lineage_estimated_score: float  # weighted by depth: balance.prestige.lineage_weights
    lineage_weights: list[float]
    can_retire: bool
    reckoning: Reckoning | None  # None until the game is over
    log: list[LogEntry]
    pending_decisions: list[Decision]


def _character_view(state: GameState, cid: str) -> dict:
    c = state.characters[cid]
    year = c.death_year if c.death_year is not None else state.date.year
    return dict(
        id=c.id,
        name=c.name,
        age=c.age(year),
        alive=c.alive,
        death_year=c.death_year,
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
        stats_visible={s: round(c.stats_true.get(s), 2) for s in STAT_NAMES if s not in HIDDEN_STATS},
        estimates={s: EstimateView(mean=e.mean, sd=e.sd) for s, e in sorted(c.stats_estimate.items())},
    )


def _budget_view(state: GameState, content: Content) -> BudgetView | None:
    p = state.player
    if not p.alive or p.position == Position.NONE:
        return None
    b = compute_budget(p, content, state.date, has_students=bool(state.students_index().get(p.id)))
    income, need = economy.term_income_and_need(state, content, p, b)
    return BudgetView(
        work_months=round(b.total_months, 3),
        teaching_months=round(b.teaching_months, 3),
        scutwork_multiplier=round(b.scutwork_multiplier, 3),
        slipped_months=round(b.slipped_months, 3),
        months={a: round(m, 3) for a, m in b.months.items()},
        in_debt=b.in_debt,
        income_per_term=round(income, 2),
        household_need_per_term=round(need, 2),
    )


def player_view(state: GameState, content: Content, log_tail: int | None = 200) -> PlayerView:
    p = state.player
    budget = _budget_view(state, content)
    player = PlayerCharacterView(
        **_character_view(state, p.id),
        stats={s: round(p.stats_true.get(s), 2) for s in STAT_NAMES},
        conviction=p.conviction,
        money=round(p.money, 2),
        private_income=p.private_income,
        favor=round(p.favor, 2),
        influence=round(p.influence, 2),
        allocation=dict(p.allocation),
        current_problem_id=p.current_problem_id,
        reading=state.has_flag(research.reading_flag(p.id)),
        budget=budget,
        replicating_finding_id=p.replicating_finding_id,
        replication_months_left=round(p.replication_months_left, 2),
    )
    sb = content.balance.students
    now = state.date.index

    # --- the lineage --------------------------------------------------------------
    contribution: dict[str, float] = {}
    published_authors: set[str] = set()
    for f in state.findings.values():
        if f.published:
            for a in f.authors:
                published_authors.add(a.character_id)
                contribution[a.character_id] = contribution.get(a.character_id, 0.0) + testing.estimated_contribution(
                    f, a.credit_share
                )
    tree = lineage.descendants(state, state.lineage_root_id)
    weights = content.balance.prestige.lineage_weights
    lineage_nodes = []
    score = 0.0
    for e in tree:
        c = state.characters[e.character_id]
        est = contribution.get(c.id, 0.0)
        score += est * weights[min(e.depth, len(weights) - 1)]
        lineage_nodes.append(
            LineageNodeView(
                id=c.id,
                name=c.name,
                depth=e.depth,
                parent_id=e.parent_id,
                birth_year=c.birth_year,
                death_year=c.death_year,
                alive=c.alive,
                position=c.position,
                university=state.universities[c.university_id].name if c.university_id else None,
                discipline_id=c.discipline_id,
                affinity_to_advisor=round(c.affinity_to_advisor, 1),
                prestige=round(c.prestige, 1),
                estimated_contribution=round(est, 2),
                is_player=c.id == p.id,
                was_player=c.id in state.player_history,
            )
        )

    # --- students and candidates ------------------------------------------------------------
    student_views = []
    for s in state.students_index().get(p.id, []):
        pr = state.problems.get(s.current_problem_id or "")
        terms = now - (s.enrolled_term or now)
        student_views.append(
            StudentView(
                id=s.id,
                name=s.name,
                age=s.age(state.date.year),
                background=s.background,
                registered_religion=s.registered_religion,
                origin=s.origin,
                traits=list(s.traits),
                terms_enrolled=terms,
                terms_until_eligible=max(0, sb.min_terms - terms),
                has_publication=s.id in published_authors,
                terms_until_gives_up=max(0, sb.max_terms - terms),
                estimates={k: EstimateView(mean=round(e.mean, 2), sd=round(e.sd, 2)) for k, e in sorted(s.stats_estimate.items())},
                exam=dict(s.exam),
                letter=dict(s.letter),
                stats_visible={k: round(s.stats_true.get(k), 2) for k in STAT_NAMES if k not in HIDDEN_STATS},
                affinity=round(s.affinity_to_advisor, 1),
                self_funded=s.self_funded,
                current_problem_id=s.current_problem_id,
                current_problem_name=pr.name if pr else None,
                progress=round(pr.progress_true.get(s.id, 0.0) / pr.difficulty, 4) if pr else 0.0,
                advising_weight=p.advising_weights.get(s.id, 1.0),
                advised_months_last_term=s.advised_months_last_term,
            )
        )
    # The candidates on offer: those in a pending recruitment prompt (the player may have moved since it opened),
    # otherwise the player's own pool.
    candidate_ids: list[str] = []
    for d in state.pending_decisions:
        if d.kind == students.RECRUIT:
            candidate_ids += [cid for cid in d.payload.get("candidate_ids", []) if cid not in candidate_ids]
    if not candidate_ids and p.university_id is not None:
        candidate_ids = list(state.recruitment_pools.get(students.pool_key(p.university_id, p.discipline_id), []))
    candidate_ids = [
        cid for cid in candidate_ids
        if cid in state.characters and state.characters[cid].position == Position.NONE
        and not state.characters[cid].advisor_ids
    ]
    candidates = []
    for cid in candidate_ids:
        c = state.characters[cid]
        writer = state.characters.get(c.letter_writer_id or "")
        candidates.append(
            CandidateView(
                id=c.id, name=c.name, age=c.age(state.date.year), sex=c.sex, background=c.background,
                registered_religion=c.registered_religion, origin=c.origin, traits=list(c.traits),
                exam=dict(c.exam), letter=dict(c.letter), letter_writer=writer.name if writer else None,
                self_funded=c.self_funded,
            )
        )

    # Characters worth knowing about: academics, the whole lineage, and current candidates.
    in_lineage = {e.character_id for e in tree}
    pool_members = {cid for ids in state.recruitment_pools.values() for cid in ids}
    characters = {
        cid: CharacterView(**_character_view(state, cid))
        for cid in sorted(state.characters)
        if cid in in_lineage
        or cid in pool_members
        or (state.characters[cid].alive and state.characters[cid].position != Position.NONE)
    }
    universities = {
        uid: UniversityView(
            id=u.id,
            name=u.name,
            state=u.state,
            prestige_by_discipline={d: round(v, 2) for d, v in u.prestige_by_discipline.items()},
            funding=u.funding,
            equipment_by_discipline=dict(u.equipment_by_discipline),
            chairs=[ChairView(discipline_id=ch.discipline_id, holder_id=ch.holder_id, rank=ch.rank) for ch in u.chairs],
        )
        for uid, u in sorted(state.universities.items())
    }

    scale = content.balance.research.difficulty_scale
    attemptable = {x.id for x in problems.attemptable_by(state, p.id)} if p.alive else set()
    problem_views = {}
    own_problems = {f.problem_id for f in state.findings.values() if any(a.character_id == p.id for a in f.authors)}
    for pid in sorted(state.problems):
        pr = state.problems[pid]
        if not (pr.closed or problems.is_open(state, pr)):
            continue  # not yet conceivable: unknown to the world
        if pr.closed and pr.minor and pid not in own_problems:
            continue  # closed minor problems are history nobody needs on screen
        own = pr.progress_true.get(p.id, 0.0)
        months_left = None
        if not pr.closed and p.alive:
            rate = research.expected_progress_per_month(state, content, p, pr)
            months_left = round((pr.difficulty - own) / rate, 1) if rate > 0 else None
        problem_views[pid] = ProblemView(
            id=pr.id,
            program_id=pr.program_id,
            program_name=content.programs[pr.program_id].name,
            discipline_id=pr.discipline_id,
            name=pr.name,
            type=pr.type,
            minor=pr.minor,
            difficulty=round(pr.difficulty / scale, 2),
            importance_estimate=pr.importance_estimate,
            requires=list(pr.requires),
            closed=pr.closed,
            finding_id=pr.finding_id,
            attemptable=pid in attemptable,
            player_progress=round(own / pr.difficulty, 4),
            player_months_left=months_left,
            rumors={cid: v for cid, v in sorted(pr.progress_rumor.items()) if cid != p.id and cid in characters},
        )

    findings = {
        fid: FindingView(
            id=f.id,
            problem_id=f.problem_id,
            problem_name=state.problems[f.problem_id].name,
            program_id=f.program_id,
            type=f.type,
            authors={a.character_id: a.credit_share for a in f.authors},
            author_names=[state.characters[a.character_id].name for a in f.authors],
            completed_term=f.completed_term,
            published_term=f.published_term,
            held=f.held,
            scooped=f.scooped,
            rushed=f.rushed,
            confidence=round(F.sigmoid(f.confidence_logodds), 4),
            importance_estimate=round(f.importance_estimate, 3),
            depends_on=list(f.depends_on),
            discipline_id=state.problems[f.problem_id].discipline_id,
            built_on=f.built_on,
            replications=[
                ReplicationView(character_id=r.character_id, name=state.characters[r.character_id].name, term=r.term, confirmed=r.confirmed)
                for r in f.replications
            ],
            refuted=f.refuted,
            refuted_term=f.refuted_term,
        )
        for fid, f in sorted(state.findings.items())
        # Unpublished work is secret to everyone but its authors.
        if f.published or any(a.character_id == p.id for a in f.authors)
    }
    friendships = {}
    for key in sorted(state.relationships):
        a, b = key.split("|")
        other = b if a == p.id else a if b == p.id else None
        if other is not None and other in characters:
            friendships[other] = round(state.relationships[key].friendship, 1)
    log = state.log if log_tail is None else state.log[-log_tail:] if log_tail > 0 else []
    return PlayerView(
        date=state.date,
        date_label=str(state.date),
        game_over=state.game_over.reason if state.game_over else None,
        currency=content.economy.currency,
        player=player,
        characters=characters,
        universities=universities,
        problems=problem_views,
        findings=findings,
        friendships=friendships,
        vacancies=[
            VacancyView(
                id=vac.id, university_id=vac.university_id, university_name=state.universities[vac.university_id].name,
                discipline_id=vac.discipline_id, rank=vac.rank, opened_term=vac.opened_term,
                candidate_ids=[c for c in vac.candidate_ids if c in characters],
                player_lobbied_for=sorted(vac.lobby),  # only the player's lobbying is stored on the vacancy
            )
            for vac in state.vacancies
        ],
        students=student_views,
        student_capacity=students.capacity(p, content),
        candidates=candidates,
        lineage=lineage_nodes,
        lineage_estimated_score=round(score, 2),
        lineage_weights=list(weights),
        can_retire=(
            p.alive
            and state.game_over is None
            and p.age(state.date.year) >= content.balance.succession.retire_min_age
            and p.position not in (Position.EMERITUS, Position.STUDENT)
        ),
        reckoning=_reckoning(state, content, tree) if state.game_over is not None else None,
        log=[e.model_copy() for e in log],
        pending_decisions=[d.model_copy(deep=True) for d in state.pending_decisions],
    )

def _reckoning(state: GameState, content: Content, tree: list) -> Reckoning:
    """The end-of-game reveal. Only ever built once the game is over."""
    weights = content.balance.prestige.lineage_weights
    est: dict[str, float] = {}
    rev: dict[str, float] = {}
    for f in state.findings.values():
        for a in f.authors:
            est[a.character_id] = est.get(a.character_id, 0.0) + testing.estimated_contribution(f, a.credit_share)
            rev[a.character_id] = rev.get(a.character_id, 0.0) + testing.revealed_contribution(f, a.credit_share)
    ledger: dict[str, list[LedgerEntryView]] = {}
    for entry in state.ledger:
        ledger.setdefault(entry.character_id, []).append(LedgerEntryView(
            kind=entry.kind, text=entry.text, year=entry.term // 3,
            affected=[state.characters[a].name for a in entry.affected_ids if a in state.characters],
        ))
    nodes = []
    score_est = score_rev = 0.0
    for e in tree:
        w = weights[min(e.depth, len(weights) - 1)]
        score_est += w * est.get(e.character_id, 0.0)
        score_rev += w * rev.get(e.character_id, 0.0)
        nodes.append(ReckoningNode(
            character_id=e.character_id, name=state.characters[e.character_id].name, depth=e.depth,
            estimated_contribution=round(est.get(e.character_id, 0.0), 2),
            revealed_contribution=round(rev.get(e.character_id, 0.0), 2),
            ledger=ledger.get(e.character_id, []),
        ))

    def rf(f) -> ReckoningFinding:
        return ReckoningFinding(
            finding_id=f.id, problem_name=state.problems[f.problem_id].name,
            authors=[state.characters[a.character_id].name for a in f.authors],
            sound=f.sound_true, refuted=f.refuted, confidence=round(F.sigmoid(f.confidence_logodds), 3),
            importance_estimate=round(f.importance_estimate, 2), importance_revealed=round(f.importance_true, 2),
        )

    published = [state.findings[k] for k in sorted(state.findings) if state.findings[k].published]
    in_tree = {e.character_id for e in tree}
    by_importance = lambda f: -f.importance_true  # noqa: E731
    return Reckoning(
        lineage_score_estimated=round(score_est, 2),
        lineage_score_revealed=round(score_rev, 2),
        lineage=nodes,
        wrongly_refuted=[rf(f) for f in sorted((f for f in published if f.refuted and f.sound_true), key=by_importance)[:20]],
        undetected_errors=[
            rf(f) for f in sorted(
                (f for f in published if not f.refuted and not f.sound_true and F.sigmoid(f.confidence_logodds) >= 0.5),
                key=by_importance,
            )[:20]
        ],
        lineage_findings=[rf(f) for f in sorted(
            (f for f in published if any(a.character_id in in_tree for a in f.authors)), key=by_importance
        )],
    )
