"""The player's view of the game: the only thing a UI or policy may read.

``player_view`` projects a ``GameState`` into a ``PlayerView`` that holds
player-visible information only. Hidden values (``*_true`` fields, hidden
traits, other characters' Insight and Rigor, others' exact progress, held
findings of others) never cross this boundary; the one exception, per
docs/08, is the player character's own true stats and own progress.

Building a view never touches the RNG, so looking at the game can't change it.
"""

from __future__ import annotations

from functools import cached_property

from pydantic import BaseModel, ConfigDict, PrivateAttr, computed_field

from . import formulas as F
from .calendar import TERMS_PER_YEAR, GameDate, Term
from .content import Content
from .model import HIDDEN_STATS, STAT_NAMES, ActionType, Decision, GameState, LogEntry, Position
from .systems import (
    awareness, collaboration, economy, equipment, fieldwork, interactions, knowledge, lineage, offices, paradigms,
    problems, programs, research, stress, students,
    testing,
)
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
    career: str | None = None  # a life outside the chair (10, M10.4)
    occupation: str | None = None  # left the universities for work that isn't research
    contract_firm: str | None = None  # under contract with industry
    commission: str | None = None  # D6.4: a seat on a ministerial commission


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
    # M9: months already spoken for (queued interactions and events' claims), by pool, and what the allocation
    # would do to the player's stress in a term like this (by action; negative is relief).
    reserved_months: dict[str, float] = {}
    stress_by_action: dict[str, float] = {}
    stress_multiplier: float = 1.0  # what stress leaves of the work-months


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
    team: list["TeamMemberView"] = []  # working on the player's problem (04 "Collaboration")
    joined_lead: str | None = None  # the name of the lead whose problem the player is working on
    # M9: the player's own stress, exactly (their vulnerability stays hidden).
    stress: float = 0.0
    stress_level: int = 0
    stress_word: str = ""
    episode_terms_left: int = 0
    stress_notes: list["StressNoteView"] = []  # recent reasons, newest first
    away: str | None = None  # M11: in the field, e.g. "In Egypt and Nubia until the vacation of 1845, for ..."
    away_problem_id: str | None = None
    rush_stress: str | None = None  # hover text: what rushing a publication would cost you in stress
    circle: str | None = None  # D2.2: where cultivation months go
    circles: list["CircleView"] = []
    patron: str | None = None  # D2.4: e.g. "Alexander von Humboldt (warm)"
    patron_tip: str | None = None
    advising_style: str = "balanced"  # D5.1
    advising_styles: list[tuple[str, str, str]] = []  # (id, name, description)


class SchoolView(V):
    """D4: a school as the player sees it."""

    name: str
    head: str | None
    living_members: int
    members_in_posts: int
    cohesion: str  # close-knit | holding together | loose | fraying
    cadets: list[str] = []  # "X's school (hostile)"
    status: str = "active"


class CircleView(V):
    id: str
    name: str
    description: str
    locked: str | None = None


class CurrentView(V):
    """A live debate as the player feels it (12, D1): how hot, and where they themselves stand."""

    id: str
    name: str
    poles: tuple[str, str]
    temperature: float  # 0..100 (the weather is public)
    word: str  # quiet, cool, warm, hot, boiling
    hot: bool
    position: float  # the player's own, -1..+1 toward the first pole
    position_word: str  # e.g. "leans to the secular state"


class StandingView(V):
    """How a faction of the educated public sees someone (12, D1.4): a word and a rough band, never the number."""

    faction: str
    name: str
    word: str
    band: str


class StressNoteView(V):
    term: int
    date_label: str
    reason: str
    amount: float


class QueuedView(V):
    id: str
    interaction_id: str
    name: str
    target_id: str
    target_name: str
    pool: str
    cost: float
    waiting: str | None
    detail: str = ""


class FactView(V):
    key: str
    name: str
    source: str
    reliability: float
    evidence: str | None
    via_name: str | None
    term: int


class ActionOptionView(V):
    id: str
    name: str
    description: str
    pool: str
    cost: float
    locked: str | None  # why not, or None
    stress: str | None = None  # hover text: what it costs you in stress, if it's a choice stress.yaml prices
    needs: list[str] = []  # params the UI must ask for: finding_id, vacancy_id, candidate_id
    tier: str = ""  # D5.2: touch | engage | invest
    repeat: float = 1.0  # D5.2: what another interaction with them this term still yields (1 = full)


class ChoiceView(V):
    id: str
    label: str
    candidates: list[tuple[str, str]] = []  # for a vacancy: (id, name)


class RecordLine(V):
    year: int
    text: str


class PersonView(V):
    """Everything the player knows about one person (10, M9.1), and what they can do with them."""

    id: str
    name: str
    age: int
    alive: bool
    death_year: int | None
    sex: str
    registered_religion: str
    origin: str
    ideology: str
    position: Position
    university_id: str | None
    university_name: str | None
    discipline_id: str
    discipline_name: str
    prestige: float
    is_player: bool
    stats_visible: dict[str, float]
    estimates: dict[str, EstimateView]
    estimate_ranges: dict[str, tuple[float, float]]  # Insight and Rigor: a likely range
    estimate_source: str
    traits: list[FactView]
    public_standing: list[StandingView] = []  # D1.4: what the newspapers make of them (public, roughly)
    career: str | None = None  # a life outside the chair (10, M10.4)
    occupation: str | None = None
    contract_firm: str | None = None
    commission: str | None = None  # D6.4
    school: str | None = None  # the named school they founded or belong to (10, M10.2)
    work: str | None
    work_source: str | None
    findings: list[tuple[str, str, int, float, bool]]  # (id, problem name, year, importance estimate, refuted)
    record: list[RecordLine]
    friendship: float | None
    history: list[str]
    known_friends: list[tuple[str, str]]  # (id, name)
    known_rivals: list[tuple[str, str]]
    advisor: tuple[str, str] | None
    students: list[tuple[str, str]]
    mood: str | None
    mood_reliability: str
    hopes: str | None
    actions: list[ActionOptionView]
    queued: list[QueuedView]
    held_findings: list[ChoiceView]
    vacancies: list[ChoiceView]


class TeamMemberView(V):
    id: str
    name: str
    role: str  # hands (your student) | colleague
    same_university: bool
    work_share: float  # of the work done so far on the current problem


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
    equipment: dict[str, int]  # kind -> level
    institutes: list[str]  # discipline ids
    chairs: list[ChairView]


class EquipmentOfferView(V):
    """Apparatus at the player's university, and whether the player can buy the next level."""

    kind_id: str
    name: str
    description: str
    level: int
    max_level: int
    per_level: float
    program_names: list[str]
    upkeep_per_level: float
    next_cost: float | None  # None at the maximum
    locked_reason: str | None  # why the player can't buy it now


class WorkshopView(V):
    """04 "Equipment and institutes": the player's university's apparatus."""

    university_name: str
    offers: list[EquipmentOfferView]
    institutes: list[str]  # names of institutes at the player's university
    petition_locked_reason: str | None
    petition_chance: float
    petition_prestige: float
    institute_name: str | None  # the one the player could petition for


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
    venue: str | None = None  # journal name, "proceedings" or "printed privately"
    in_press: bool = False
    withdrawn: bool = False  # a referee caught an error; the authors went back to work
    # D3 (12)
    my_doubt: str | None = None  # the player's private doubt or reading, in words
    can_attack: bool = False
    core: bool = False  # what its program stands on
    supporters: list[str] = []  # who confirmed it in print
    attackers: list[str] = []  # who attacked it in print
    patched: int = 0
    reception: str | None = None  # D6.3: a philosophical system's standing, in words (public)
    rehabilitated: bool = False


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
    group: str | None = None  # an omission shown with others from the same event and year (Reckoning.omission_groups)


class OmissionGroupView(V):
    """Omissions from one event in one year, shared by several members of the lineage (10, Phase 0.5)."""

    key: str
    title: str  # the event, e.g. "The Berlin antisemitism dispute"
    year: int
    text: str  # e.g. "12 members of your lineage kept their heads down during ..."
    members: list[str]  # names
    member_ids: list[str]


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
    omission_groups: list[OmissionGroupView] = []  # acts and knowing contributions are never grouped
    favors: list[str] = []  # favoritism in elections, prizes and nominations: posterity sees it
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
    equipment_multiplier: float  # research speed from apparatus at the player's university
    needs_equipment: list[str]  # what the player's university lacks for it, e.g. "Spectroscope 1"
    founds: str | None = None  # the paradigm this problem would found (04 "Paradigm shifts")
    anomaly_of: str | None = None  # the paradigm this open anomaly strains
    prize: str | None = None  # an open prize question on it, e.g. "Prussian Academy of Sciences, deadline 1840"
    player_progress: float  # fraction 0..1
    player_months_left: float | None  # research-months at the player's current rate (in the field, for fieldwork)
    rumors: dict[str, float]  # other character id -> fraction of the way, as heard
    # M11: only in the field, e.g. "an archive trip: the Royal Library in Paris, 1 term, 200 marks"
    fieldwork: str | None = None
    fieldwork_blocked: str | None = None  # why the player can't set out for it now (None: they can)


class ProgramProblemView(V):
    """One question in a program, as the player knows it."""

    problem_id: str
    name: str
    depth: int  # in the dependency tree
    minor: bool
    status: str  # solved | open | refuted (solved, then refuted: open again)
    importance_estimate: float
    finding_id: str | None
    authors: list[str]  # names, if solved
    lineage: bool  # solved by someone in the player's lineage
    confidence: float | None
    working: list[str]  # names of those known to be on it (rumor), or the player


class ProgramView(V):
    """04 "Programs in play": a program as the player sees it."""

    id: str
    name: str
    discipline_ids: list[str]
    milestones: list[int]  # findings needed for each
    milestones_reached: int
    published: int
    lineage_stake: float  # 0..1 of everyone's visible contribution
    player_stake: float
    health: str  # young | quiet | progressive | steady | degenerating
    paradigm: str = ""  # its paradigm's name
    paradigm_status: str = "reigning"  # reigning | dormant | challenging | adopted | superseded
    built_on_share: float
    refuted_share: float
    attacks_recent: int = 0  # D3: public attacks on its findings in the last twenty years
    known_open: int
    solved_minor: int  # minor results, not listed one by one
    problems: list[ProgramProblemView]


class StanceView(V):
    name: str
    university: str | None
    stance: str  # converts | waits | resists
    lineage: bool
    founder: bool


class ParadigmView(V):
    """04 "Paradigm shifts": what the player can see of a paradigm. The strain is the player's own reading."""

    id: str
    name: str
    disciplines: list[str]
    status: str  # reigning | dormant | challenging | adopted | superseded
    challenges: str | None  # the paradigm it would replace (name)
    challenged_by: str | None  # the paradigm that would replace it (name)
    strain_label: str | None  # quiet | murmurs | strained | in crisis: the player's reading (only where a challenger exists)
    hinge: str | None  # the founding question, once the player knows of it (name)
    hinge_problem_id: str | None
    founder: str | None
    founded_year: int | None
    adopted_year: int | None
    crank: bool
    converts: int  # among the field's ordinarii
    chairs: int
    stances: list[StanceView]
    player_stance: str | None
    can_declare: bool
    programs: list[str]


class JournalView(V):
    """A journal as anyone can see it (03 "Journals"): reputation is public."""

    id: str
    name: str
    disciplines: list[str]
    founded: int
    editor_id: str | None
    editor: str | None
    editor_since: int | None
    reputation: float
    printed: int
    player_editor: bool
    leaning: str | None  # the editor's side in a live paradigm fight, e.g. "for Structure Theory"
    vindicated: list[str]  # famous rejections: "X's “Y”"


class AcademyView(V):
    id: str
    name: str
    city: str
    founded: int
    seats: int
    members: list[str]  # names
    lineage_members: int  # living members of the player's lineage
    player_member: bool
    excludes_women: bool


class PrizeView(V):
    id: str
    academy: str
    problem_id: str
    problem_name: str
    discipline_id: str
    posed_year: int
    deadline_year: int
    status: str  # open | awarded | accessit (best essay) | lapsed
    winners: list[str]
    lineage: bool  # won by the player's lineage
    money: float


class NobelView(V):
    year: int
    discipline_id: str
    laureate: str
    laureate_id: str
    lineage: bool
    passed_over: str | None  # posterity's choice, shown only at the reckoning


class OfficesView(V):
    journals: list[JournalView]
    academies: list[AcademyView]
    prizes: list[PrizeView]
    nobels: list[NobelView]
    player_offices: list[str]  # e.g. "Editor of the Annalen der Physik since 1850"
    office_months: float  # per term
    nobel_nomination: str | None  # whom the player has nominated for the coming prize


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
    career: str | None = None
    occupation: str | None = None
    school: str | None = None  # D4: "your school", or the school they founded or joined after leaving it


class PlayerView(V):
    """What the player may see.

    The cheap parts are fields. The expensive parts (characters, findings, problems, programs, paradigms, offices,
    the workshop, universities, the lineage, the reckoning) are computed on first use and cached, so a headless
    policy that reads only a few pays only for those (10, Phase 0.2). They serialize like any field.

    A view describes the game at the moment it was built: read what you need from it before acting on the game.
    """

    date: GameDate
    date_label: str
    game_over: str | None
    currency: str
    player: PlayerCharacterView
    friendships: dict[str, float]  # other character id -> the player's friendship with them
    colleague_ids: list[str] = []  # D5.2: academics at the player's university (who can come to an evening)
    schools: dict[str, str] = {}  # NPC schools people speak of: founder's name -> the school (10, M10.2)
    vacancies: list[VacancyView]  # chairs the faculties will fill next term
    students: list[StudentView]
    student_capacity: int
    candidates: list[CandidateView]  # the player's recruitment pool, while open
    lineage_weights: list[float]
    can_retire: bool
    log: list[LogEntry]
    pending_decisions: list[Decision]
    interaction_queue: list[QueuedView] = []  # M9: planned interactions, paid next term
    currents: list[CurrentView] = []  # D1: the world's weather, and where the player stands
    public_standing: list[StandingView] = []  # D1.4: the player's own public reputation, roughly
    school: "SchoolView | None" = None  # D4: the player's school
    prompt_cap: int = 3  # D1.5: how many choices a term reach the player
    _parts: "_Parts" = PrivateAttr()

    @computed_field  # type: ignore[prop-decorator]
    @cached_property
    def characters(self) -> dict[str, CharacterView]:
        """Academics, lineage members and current candidates."""
        return self._parts.characters()

    @computed_field  # type: ignore[prop-decorator]
    @cached_property
    def universities(self) -> dict[str, UniversityView]:
        return self._parts.universities()

    @computed_field  # type: ignore[prop-decorator]
    @cached_property
    def problems(self) -> dict[str, ProblemView]:
        return self._parts.problems()

    @computed_field  # type: ignore[prop-decorator]
    @cached_property
    def programs(self) -> dict[str, ProgramView]:
        return self._parts.programs()

    @computed_field  # type: ignore[prop-decorator]
    @cached_property
    def findings(self) -> dict[str, FindingView]:
        return self._parts.findings()

    @computed_field  # type: ignore[prop-decorator]
    @cached_property
    def held_findings(self) -> list[FindingView]:
        """The player character's own finished results not yet published (cheap: no scan of the literature)."""
        return self._parts.held_findings()

    @computed_field  # type: ignore[prop-decorator]
    @cached_property
    def workshop(self) -> WorkshopView | None:
        """None without a university post."""
        return self._parts.workshop()

    @computed_field  # type: ignore[prop-decorator]
    @cached_property
    def paradigms(self) -> list[ParadigmView]:
        return self._parts.paradigms()

    @computed_field  # type: ignore[prop-decorator]
    @cached_property
    def offices(self) -> OfficesView | None:
        return self._parts.offices()

    @computed_field  # type: ignore[prop-decorator]
    @cached_property
    def lineage(self) -> list[LineageNodeView]:
        """Depth-first from the founder."""
        return self._parts.lineage_nodes()[0]

    @computed_field  # type: ignore[prop-decorator]
    @cached_property
    def lineage_estimated_score(self) -> float:
        """Weighted by depth: balance.prestige.lineage_weights."""
        return self._parts.lineage_nodes()[1]

    @computed_field  # type: ignore[prop-decorator]
    @cached_property
    def reckoning(self) -> Reckoning | None:
        """None until the game is over."""
        return self._parts.reckoning()

    def force(self) -> "PlayerView":
        """Compute every lazy part now (for tests that compare lazy and eager views)."""
        for name in type(self).model_computed_fields:
            getattr(self, name)
        return self


def _school_of(state: GameState, c) -> str | None:  # type: ignore[no-untyped-def]
    """The named school ``c`` founded, or the nearest one above them."""
    seen: set[str] = set()
    x = c
    while x is not None and x.id not in seen:
        if x.id in state.schools:
            return state.schools[x.id]
        seen.add(x.id)
        x = state.characters.get(x.advisor_ids[0]) if x.advisor_ids else None
    return None


def _occupation(state: GameState, content: Content, c) -> str | None:  # type: ignore[no-untyped-def]
    if c.position != Position.NONE or c.career_id is not None or c.id == state.player_character_id:
        return None
    if c.occupation is None and c.left_academia_term is not None:  # (left before occupations were kept)
        from .systems.careers import pick_occupation

        return pick_occupation(state, content, c, year=c.left_academia_term // 3)
    return c.occupation


def _career_name(content: Content | None, c) -> str | None:  # type: ignore[no-untyped-def]
    if c.career_id is None or c.position != Position.NONE:
        return None
    cd = content.careers.careers.get(c.career_id) if content is not None else None
    return cd.name if cd is not None else c.career_id


def _character_view(state: GameState, cid: str, content: Content | None = None) -> dict:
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
        traits=knowledge.known_trait_ids(state, c),  # only what the player has seen evidence of (10, M9.1)
        ideology=c.ideology,
        romantic_axis=c.romantic_axis,
        advisor_ids=list(c.advisor_ids),
        affinity_to_advisor=c.affinity_to_advisor,
        stats_visible={s: round(c.stats_true.get(s), 2) for s in STAT_NAMES if s not in HIDDEN_STATS},
        estimates={s: EstimateView(mean=e.mean, sd=e.sd) for s, e in sorted(c.stats_estimate.items())},
        career=_career_name(content, c),
        occupation=_occupation(state, content, c) if content is not None else c.occupation,
        contract_firm=c.contract_firm,
        commission=_commission_name(content, c) if content is not None else None,
    )


def _budget_view(state: GameState, content: Content) -> BudgetView | None:
    p = state.player
    if not p.alive or p.position == Position.NONE:
        return None
    b = compute_budget(p, content, state.date, has_students=bool(state.students_index().get(p.id)),
                       office_months=offices.office_months(state, content, p))
    income, need = economy.term_income_and_need(state, content, p, b)
    reserved: dict[str, float] = {}
    for d in state.month_demands:
        if d.until_term >= state.date.index:
            reserved[d.pool] = reserved.get(d.pool, 0.0) + d.months
    for q in state.interaction_queue:
        idef = content.interactions.interactions.get(q.interaction_id)
        c = state.characters.get(q.target_id)
        if idef is not None and c is not None:
            reserved[idef.pool] = reserved.get(idef.pool, 0.0) + max(0.0, interactions.cost(state, idef, c) - q.paid)
    by_action: dict[str, float] = {}
    for _, amount, a in stress.allocation_stress(content, p, b.months, vacation=state.date.term == Term.VACATION,
                                                 n_students=len(state.students_index().get(p.id, []))):
        if a is not None:
            by_action[a.value] = round(by_action.get(a.value, 0.0) + amount, 2)
    return BudgetView(
        work_months=round(b.total_months, 3),
        teaching_months=round(b.teaching_months, 3),
        scutwork_multiplier=round(b.scutwork_multiplier, 3),
        slipped_months=round(b.slipped_months, 3),
        months={a: round(m, 3) for a, m in b.months.items()},
        in_debt=b.in_debt,
        income_per_term=round(income, 2),
        household_need_per_term=round(need, 2),
        reserved_months={k: round(v, 3) for k, v in sorted(reserved.items())},
        stress_by_action=by_action,
        stress_multiplier=round(stress.work_multiplier(content, p, state.date.index), 3),
    )


class _Parts:
    """Builds the expensive parts of a view on demand, each once."""

    def __init__(self, state: GameState, content: Content, programs: bool) -> None:
        self.state, self.content, self.with_programs = state, content, programs
        self._cache: dict[str, object] = {}

    def _once(self, key: str, build):  # type: ignore[no-untyped-def]
        if key not in self._cache:
            self._cache[key] = build()
        return self._cache[key]

    # --- shared pieces ------------------------------------------------------------------
    def tree(self) -> list:
        return self._once("tree", lambda: lineage.descendants(self.state, self.state.lineage_root_id))

    def lineage_ids(self) -> set[str]:
        return self._once("lineage_ids", lambda: {e.character_id for e in self.tree()})

    def visible_ids(self) -> list[str]:
        """Characters worth knowing about: academics, the whole lineage, and current candidates."""
        def build() -> list[str]:
            state = self.state
            in_lineage = self.lineage_ids()
            pool_members = {cid for ids in state.recruitment_pools.values() for cid in ids}
            content, year = self.content, state.date.year
            mine = state.player.discipline_id
            near = {d for d in content.disciplines
                    if d == mine or content.adjacency(mine, d, year) >= content.balance.appointments.prompt_adjacency}

            def known(c) -> bool:  # type: ignore[no-untyped-def]
                if not c.alive:
                    return False
                if c.position != Position.NONE:
                    return True
                return c.career_id is not None and c.discipline_id in near  # still at work in a field near yours

            return [cid for cid in sorted(state.characters)
                    if cid in in_lineage or cid in pool_members or known(state.characters[cid])]
        return self._once("visible_ids", build)

    def visible_set(self) -> set[str]:
        return self._once("visible_set", lambda: set(self.visible_ids()))

    # --- the parts ----------------------------------------------------------------------
    def characters(self) -> dict[str, CharacterView]:
        return {cid: CharacterView(**_character_view(self.state, cid, self.content)) for cid in self.visible_ids()}

    def universities(self) -> dict[str, UniversityView]:
        return {
            uid: UniversityView(
                id=u.id,
                name=u.name,
                state=u.state,
                prestige_by_discipline={d: round(v, 2) for d, v in u.prestige_by_discipline.items()},
                funding=u.funding,
                equipment=dict(sorted(u.equipment.items())),
                institutes=list(u.institutes),
                chairs=[ChairView(discipline_id=ch.discipline_id, holder_id=ch.holder_id, rank=ch.rank) for ch in u.chairs],
            )
            for uid, u in sorted(self.state.universities.items())
        }

    def problems(self) -> dict[str, ProblemView]:
        return self._once("problems", self._build_problems)

    def _build_problems(self) -> dict[str, ProblemView]:
        state, content = self.state, self.content
        p = state.player
        visible = self.visible_set()
        scale = content.balance.research.difficulty_scale
        attemptable = {x.id for x in problems.attemptable_by(state, p.id)} if p.alive else set()
        hinges = content.challenger_by_hinge()
        anomalies = {a: pd.name for pd in content.paradigms.values() for a in pd.anomalies}
        out = {}
        prize_labels = {q.problem_id: f"{content.academies[q.academy_id].name}, deadline {q.deadline_year}"
                        for q in state.prize_questions if q.status == "open"}
        own_problems = {f.problem_id for f in state.findings.values() if any(a.character_id == p.id for a in f.authors)}
        for pid in sorted(state.problems):
            pr = state.problems[pid]
            if not (pr.closed or problems.is_open(state, pr)):
                continue  # not yet conceivable: unknown to the world
            if pr.closed and pr.minor and pid not in own_problems:
                continue  # closed minor problems are history nobody needs on screen
            if not pr.closed and not awareness.knows(p, pr):
                continue  # open questions the player hasn't found yet (04 "Finding problems")
            own = pr.progress_true.get(p.joined_id if p.joined_id and pid == p.current_problem_id else p.id, 0.0)
            months_left = None
            if not pr.closed and p.alive:
                rate = research.expected_progress_per_month(state, content, p, pr, planning=True)
                months_left = round((pr.difficulty - own) / rate, 1) if rate > 0 else None
            out[pid] = ProblemView(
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
                equipment_multiplier=1.0 if pr.closed else round(equipment.multiplier(state, content, p.university_id, pr.program_id), 3),
                needs_equipment=[] if pr.closed else [f"{content.equipment[k].name} {lvl}" for k, lvl in equipment.lacking(state, p, pr).items()],
                founds=hinges[pid].name if pid in hinges else None,
                anomaly_of=anomalies.get(pid),
                prize=prize_labels.get(pid),
                player_progress=round(own / pr.difficulty, 4),
                player_months_left=months_left,
                rumors={cid: v for cid, v in sorted(pr.progress_rumor.items()) if cid != p.id and cid in visible},
                fieldwork=None if pr.closed or pr.fieldwork is None else fieldwork.describe(content, pr),
                fieldwork_blocked=None if pr.closed or pr.fieldwork is None else fieldwork.why_not(state, content, p, pr),
            )
        return out

    def _finding_view(self, f) -> FindingView:  # type: ignore[no-untyped-def]  # noqa: D401
        state, content = self.state, self.content
        return FindingView(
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
            venue=(content.journals[f.venue_id].name if f.venue_kind == "journal" and f.venue_id in content.journals
                   else "printed privately" if f.venue_kind == "private"
                   else "proceedings" if f.venue_kind == "proceedings" else None),
            in_press=f.in_press,
            withdrawn=f.withdrawn,
            reception=_reception_word(f),
            **_doubt_fields(state, content, f),
        )

    def findings(self) -> dict[str, FindingView]:
        pid = self.state.player_character_id
        return {
            fid: self._finding_view(f)
            for fid, f in sorted(self.state.findings.items())
            # Unpublished work is secret to everyone but its authors.
            if f.published or any(a.character_id == pid for a in f.authors)
        }

    def held_findings(self) -> list[FindingView]:
        pid = self.state.player_character_id
        return [
            self._finding_view(f) for _, f in sorted(self.state.findings.items())
            if f.held and any(a.character_id == pid for a in f.authors)
        ]

    def workshop(self) -> WorkshopView | None:
        return _workshop(self.state, self.content)

    def paradigms(self) -> list[ParadigmView]:
        return _paradigms(self.state, self.content, self.lineage_ids())

    def offices(self) -> OfficesView | None:
        return _offices(self.state, self.content, self.lineage_ids())

    def programs(self) -> dict[str, ProgramView]:
        if not self.with_programs:
            return {}
        visible = self.visible_set()
        names = {cid: self.state.characters[cid].name for cid in visible}
        return _programs(self.state, self.content, self.problems(), names, self.lineage_ids())

    def lineage_nodes(self) -> tuple[list[LineageNodeView], float]:
        return self._once("lineage_nodes", self._build_lineage_nodes)

    def _build_lineage_nodes(self) -> tuple[list[LineageNodeView], float]:
        state, content = self.state, self.content
        p = state.player
        contribution: dict[str, float] = {}
        for f in state.findings.values():
            if f.published:
                for a in f.authors:
                    contribution[a.character_id] = contribution.get(a.character_id, 0.0) + testing.estimated_contribution(
                        f, a.credit_share
                    )
        weights = content.balance.prestige.lineage_weights
        nodes = []
        score = 0.0
        for e in self.tree():
            c = state.characters[e.character_id]
            est = contribution.get(c.id, 0.0)
            score += est * weights[min(e.depth, len(weights) - 1)]
            nodes.append(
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
                    career=_career_name(content, c),
                    occupation=_occupation(state, content, c),
                    school=_school_label(state, content, c),
                )
            )
        return nodes, round(score, 2)

    def reckoning(self) -> Reckoning | None:
        if self.state.game_over is None:
            return None
        return _reckoning(self.state, self.content, self.tree())


def player_view(state: GameState, content: Content, log_tail: int | None = 200, programs: bool = True,
                eager: bool = False) -> PlayerView:
    """Everything the player may see.

    ``programs=False`` leaves out the Programs tab (headless policies don't read it). The expensive parts are lazy;
    ``eager`` computes them all at once.
    """
    p = state.player
    now = state.date.index
    budget = _budget_view(state, content)
    player = PlayerCharacterView(
        **_character_view(state, p.id, content),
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
        team=_team(state),
        joined_lead=state.characters[p.joined_id].name if p.joined_id in state.characters else None,
        away=fieldwork.away_label(state, content, p),
        away_problem_id=p.fieldwork_problem_id if fieldwork.in_field(p, now) else None,
        rush_stress=stress.price_tip(content, p, "rush"),
        **_culture_fields(state, content, p),
        stress=round(p.stress, 1),
        stress_level=stress.level(content, p),
        stress_word=stress.word(content, p),
        episode_terms_left=max(0, (p.episode_until or -1) - now + 1) if p.episode_until is not None else 0,
        stress_notes=[StressNoteView(term=n.term, date_label=_term_label(n.term), reason=n.reason, amount=n.amount)
                      for n in reversed(state.stress_notes)],
    )
    parts = _Parts(state, content, programs)
    sb = content.balance.students
    now = state.date.index

    # --- students and candidates ------------------------------------------------------------
    student_views = []
    my_students = state.students_index().get(p.id, [])
    published_authors: set[str] = set()
    if my_students:
        mine = {s.id for s in my_students}
        published_authors = {a.character_id for f in state.findings.values() if f.published
                             for a in f.authors if a.character_id in mine}
    for s in my_students:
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
                traits=knowledge.known_trait_ids(state, s),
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

    visible = parts.visible_set()
    friendships = {}
    for other, rel in state.relations_of(p.id):
        if other in visible:
            friendships[other] = round(rel.friendship, 1)
    log = state.log if log_tail is None else state.log[-log_tail:] if log_tail > 0 else []
    view = PlayerView(
        date=state.date,
        date_label=str(state.date),
        game_over=state.game_over.reason if state.game_over else None,
        currency=content.economy.currency,
        player=player,
        friendships=friendships,
        colleague_ids=sorted(c.id for c in state.living_characters() if p.university_id and c.id != p.id
                             and c.university_id == p.university_id and c.position != Position.STUDENT),
        schools={state.characters[r].name: n for r, n in sorted(state.schools.items()) if r in state.characters},
        currents=current_views(state, content) if content.currents else [],
        public_standing=standing_views(content, p) if p.alive else [],
        school=school_view(state, content) if state.school_units else None,
        prompt_cap=state.prompt_cap,
        vacancies=[
            VacancyView(
                id=vac.id, university_id=vac.university_id, university_name=state.universities[vac.university_id].name,
                discipline_id=vac.discipline_id, rank=vac.rank, opened_term=vac.opened_term,
                candidate_ids=[c for c in vac.candidate_ids if c in visible],
                player_lobbied_for=sorted(k for k, v in vac.lobby.items() if v > 0),  # only the player's lobbying is stored on the vacancy
            )
            for vac in state.vacancies
        ],
        students=student_views,
        student_capacity=students.capacity(p, content),
        candidates=candidates,
        lineage_weights=list(content.balance.prestige.lineage_weights),
        can_retire=(
            p.alive
            and state.game_over is None
            and p.age(state.date.year) >= content.balance.succession.retire_min_age
            and p.position not in (Position.EMERITUS, Position.STUDENT)
        ),
        log=[e.model_copy() for e in log],
        pending_decisions=[Decision.model_validate(d.model_dump()) for d in state.pending_decisions],  # (a deep copy)
        interaction_queue=_queue_views(state, content),
    )
    view._parts = parts
    return view.force() if eager else view


def _offices(state: GameState, content: Content, lineage_ids: set[str]) -> OfficesView:
    p = state.player
    names = lambda ids: [state.characters[i].name for i in ids]  # noqa: E731
    journals = []
    for jid, js in sorted(state.journals.items(), key=lambda x: (content.journals[x[0]].founded, x[0])):
        jd = content.journals[jid]
        ed = offices.editor_of(state, jid)
        leaning = None
        if ed is not None:
            for pid, ps in sorted(state.paradigms.items()):
                pd = content.paradigms[pid]
                if ps.status == "challenging" and set(pd.disciplines) & set(jd.disciplines) and ed.id in ps.stances:
                    st = ps.stances[ed.id]
                    leaning = (f"for {pd.name}" if st == "converts"
                               else f"for {content.paradigms[pd.challenges].name}" if st == "resists" else None)  # type: ignore[index]
        vind = []
        for fid in js.vindicated:
            f = state.findings[fid]
            vind.append(f"{' and '.join(names(a.character_id for a in f.authors))}'s “{state.problems[f.problem_id].name}”")
        journals.append(JournalView(
            id=jid, name=jd.name, disciplines=list(jd.disciplines), founded=jd.founded,
            editor_id=ed.id if ed else None, editor=ed.name if ed else None,
            editor_since=js.editors[-1].from_year if ed and js.editors else None,
            reputation=round(js.reputation, 1), printed=js.printed, player_editor=ed is not None and ed.id == p.id,
            leaning=leaning, vindicated=vind,
        ))
    academies = []
    for aid, a in sorted(state.academies.items(), key=lambda x: (content.academies[x[0]].founded, x[0])):
        ad = content.academies[aid]
        living = [m for m in a.member_ids if state.characters[m].alive]
        academies.append(AcademyView(
            id=aid, name=ad.name, city=ad.city, founded=ad.founded, seats=ad.seats, members=names(living),
            lineage_members=sum(1 for m in living if m in lineage_ids), player_member=p.id in living,
            excludes_women=ad.excludes_women,
        ))
    prizes = [
        PrizeView(
            id=q.id, academy=content.academies[q.academy_id].name, problem_id=q.problem_id,
            problem_name=state.problems[q.problem_id].name, discipline_id=state.problems[q.problem_id].discipline_id,
            posed_year=q.posed_year, deadline_year=q.deadline_year, status=q.status, winners=names(q.winner_ids),
            lineage=any(w in lineage_ids for w in q.winner_ids), money=content.academies[q.academy_id].prize_money,
        )
        for q in reversed(state.prize_questions)
    ]
    over = state.game_over is not None
    nobels = [
        NobelView(
            year=n.year, discipline_id=n.discipline_id, laureate=state.characters[n.laureate_id].name,
            laureate_id=n.laureate_id, lineage=n.laureate_id in lineage_ids,
            passed_over=state.characters[n.passed_over_true].name if over and n.passed_over_true else None,
        )
        for n in reversed(state.nobels)
    ]
    mine = []
    for jid in offices.journals_edited(state, p.id):
        js = state.journals[jid]
        mine.append(f"Editor of the {content.journals[jid].name} since {js.editors[-1].from_year}")
    aid = offices.academy_of(state, p.id)
    if aid is not None:
        mine.append(f"Member of the {content.academies[aid].name} since {state.academies[aid].elected.get(p.id, '?')}")
    nom = state.nobel_nominations.get(p.discipline_id)
    return OfficesView(
        journals=journals, academies=academies, prizes=prizes, nobels=nobels, player_offices=mine,
        office_months=round(offices.office_months(state, content, p), 2) if p.alive else 0.0,
        nobel_nomination=state.characters[nom].name if nom in state.characters else None,
    )


def _team(state: GameState) -> list[TeamMemberView]:
    p = state.player
    pr = state.problems.get(p.current_problem_id or "")
    shares = collaboration.work_shares(pr, p.id) if pr is not None else {}
    out = []
    for m in collaboration.members(state, p):
        if not m.alive:
            continue
        out.append(TeamMemberView(
            id=m.id, name=m.name, role="hands" if collaboration.is_student_of(m, p) else "colleague",
            same_university=m.university_id == p.university_id, work_share=round(shares.get(m.id, 0.0), 3),
        ))
    return out


def _workshop(state: GameState, content: Content) -> WorkshopView | None:
    p = state.player
    if p.university_id is None or not p.alive or p.position in (Position.NONE, Position.STUDENT):
        return None
    uni = state.universities[p.university_id]
    offers = []
    for k in sorted(content.equipment.values(), key=lambda k: k.id):
        level = uni.equipment.get(k.id, 0)
        if p.discipline_id not in k.disciplines and level == 0:
            continue
        offers.append(EquipmentOfferView(
            kind_id=k.id, name=k.name, description=k.description, level=level, max_level=k.max_level,
            per_level=k.per_level, program_names=[content.programs[x].name for x in k.programs],
            upkeep_per_level=k.upkeep,
            next_cost=equipment.level_cost(k, level) if level < k.max_level else None,
            locked_reason=equipment.purchase_status(state, content, p, k),
        ))
    why, chance = equipment.petition_status(state, content, p)
    inst = content.institutes.get(p.discipline_id)
    return WorkshopView(
        university_name=uni.name, offers=offers,
        institutes=[content.institutes[d].name for d in uni.institutes if d in content.institutes],
        petition_locked_reason=why, petition_chance=chance,
        petition_prestige=content.balance.equipment.petition_prestige,
        institute_name=inst.name if inst else None,
    )


def _paradigms(state: GameState, content: Content, lineage_ids: set[str]) -> list[ParadigmView]:
    out = []
    pl = state.player
    for pid in sorted(content.paradigms):
        pd = content.paradigms[pid]
        ps = state.paradigms.get(pid)
        if ps is None:
            continue
        challenger = paradigms.challenger_of(content, pid)
        threshold = challenger.threshold if challenger else 1.0
        hp = state.problems.get(pd.hinge or "")
        hinge_known = hp is not None and (hp.closed or awareness.knows(pl, hp))
        share = (0, 0)
        if pd.challenges and ps.status == "challenging":
            _, n, chairs = paradigms.converted_share(state, pd, ps)
            share = (n, chairs)
        stances = []
        for cid, st in sorted(ps.stances.items(), key=lambda kv: (STANCE_ORDER[kv[1]], state.characters[kv[0]].name)):
            c = state.characters[cid]
            stances.append(StanceView(
                name=c.name, university=state.universities[c.university_id].name if c.university_id else None,
                stance=st, lineage=cid in lineage_ids, founder=cid == ps.founder_id,
            ))
        founder = state.characters.get(ps.founder_id or "")
        out.append(ParadigmView(
            id=pid, name=pd.name, disciplines=[content.disciplines[d].name for d in pd.disciplines], status=ps.status,
            challenges=content.paradigms[pd.challenges].name if pd.challenges else None,
            challenged_by=challenger.name if challenger else None,
            strain_label=paradigms.strain_label(ps.strain_estimate, threshold) if challenger and ps.status in ("reigning", "adopted") else None,
            hinge=hp.name if hinge_known else None, hinge_problem_id=hp.id if hinge_known else None,
            founder=founder.name if founder else None,
            founded_year=ps.founded_term // TERMS_PER_YEAR if ps.founded_term is not None else None,
            adopted_year=ps.adopted_term // TERMS_PER_YEAR if ps.adopted_term is not None else None,
            crank=ps.crank, converts=share[0], chairs=share[1], stances=stances,
            player_stance=ps.stances.get(pl.id), can_declare=paradigms.can_declare(state, content, pd),
            programs=[content.programs[k].name for k in paradigms.programs_of(content, pid)],
        ))
    return out


STANCE_ORDER = {"converts": 0, "waits": 1, "resists": 2}


def _programs(state: GameState, content: Content, problem_views: dict, names: dict[str, str], lineage_ids: set[str]) -> dict:
    p = state.player
    out = {}
    published = programs.published_by_program(state)
    by_prog: dict[str, list[str]] = {}
    for pid, pr in state.problems.items():
        if pid in problem_views:
            by_prog.setdefault(pr.program_id, []).append(pid)
    for prog_id in sorted(content.programs):
        prog = content.programs[prog_id]
        ps = state.programs[prog_id]
        pub = published.get(prog_id, [])
        depth = programs.depths(state, prog_id, by_prog.get(prog_id, []))
        label, built, refuted, _ = programs.health(state, prog_id, pub)
        rows = []
        solved_minor = 0
        for pid in sorted(depth, key=lambda k: (depth[k], k)):
            pr = state.problems[pid]
            pv = problem_views.get(pid)
            if pv is None:
                continue  # unknown to the player, or not yet conceivable
            f = state.findings.get(pr.finding_id or "")
            if pr.minor and pr.closed:
                solved_minor += 1
                if not (f and any(a.character_id in lineage_ids for a in f.authors)):
                    continue
            working = [names[c] for c in pv.rumors if c in names]
            if not pr.closed and p.current_problem_id == pid:
                working.insert(0, p.name)
            rows.append(ProgramProblemView(
                problem_id=pid, name=pr.name, depth=depth[pid], minor=pr.minor,
                status="solved" if pr.closed else "open",
                importance_estimate=round(f.importance_estimate if f else pr.importance_estimate, 2),
                finding_id=pr.finding_id,
                authors=[state.characters[a.character_id].name for a in f.authors] if f else [],
                lineage=bool(f and any(a.character_id in lineage_ids for a in f.authors)),
                confidence=round(F.sigmoid(f.confidence_logodds), 3) if f else None,
                working=working,
            ))
        out[prog_id] = ProgramView(
            id=prog_id, name=prog.name, discipline_ids=list(prog.discipline_ids),
            milestones=[m.n_findings for m in prog.milestones], milestones_reached=ps.milestones_reached,
            published=len(pub),
            lineage_stake=round(programs.share(state, prog_id, lineage_ids, pub), 3),
            player_stake=round(programs.share(state, prog_id, {p.id}, pub), 3),
            health=label, built_on_share=built, refuted_share=refuted,
            attacks_recent=sum(1 for a in state.attacks if state.date.index - a.term <= 60
                               and a.finding_id in state.findings and state.findings[a.finding_id].program_id == prog_id),
            paradigm=content.paradigms[prog.paradigm_id].name if prog.paradigm_id in content.paradigms else prog.paradigm_id,
            paradigm_status=paradigms.status(state, prog.paradigm_id),
            known_open=sum(1 for r in rows if r.status == "open"),
            solved_minor=solved_minor,
            problems=rows,
        )
    return out


def _omission_groups(state: GameState, content: Content, in_tree: set[str]) -> list[tuple[OmissionGroupView, list[str]]]:
    """Omissions by lineage members that share an event and a year, when there are two or more (10, Phase 0.5).

    Returns each group with the ids of its ledger entries.
    """
    by_key: dict[tuple[str, int], list] = {}
    for entry in state.ledger:
        if entry.kind == "omission" and entry.source_event_id and entry.character_id in in_tree:
            by_key.setdefault((entry.source_event_id, entry.term // TERMS_PER_YEAR), []).append(entry)
    out = []
    for (source, year), entries in sorted(by_key.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        if len(entries) < 2:
            continue
        ev = content.events.get(source)
        texts = {e.text for e in entries}
        shared = _group_text(ev, year) or (next(iter(texts)) if len(texts) == 1 else None)
        n = len(entries)
        text = (f"{n} members of your lineage {shared[:1].lower()}{shared[1:]}" if shared
                else f"{n} members of your lineage, each in their own way.")
        out.append((OmissionGroupView(
            key=f"{source}:{year}", title=ev.title if ev else source, year=year, text=text,
            members=[state.characters[e.character_id].name for e in entries],
            member_ids=[e.character_id for e in entries],
        ), [e.id for e in entries]))
    return out


def _group_text(ev, year: int) -> str | None:  # type: ignore[no-untyped-def]
    """An event's own wording for an omission many shared (``group_text`` on its ledger effect), if it has one."""
    if ev is None:
        return None
    for effects in [ev.effects, ev.npc_effects] + [o.effects for o in ev.options]:
        for e in effects:
            if e.get("type") == "ledger" and e.get("kind") == "omission" and e.get("group_text"):
                return str(e["group_text"]).replace("{year}", str(year))
    return None


def _reckoning(state: GameState, content: Content, tree: list) -> Reckoning:
    """The end-of-game reveal. Only ever built once the game is over."""
    weights = content.balance.prestige.lineage_weights
    est: dict[str, float] = {}
    rev: dict[str, float] = {}
    for f in state.findings.values():
        for a in f.authors:
            est[a.character_id] = est.get(a.character_id, 0.0) + testing.estimated_contribution(f, a.credit_share)
            rev[a.character_id] = rev.get(a.character_id, 0.0) + testing.revealed_contribution(f, testing.true_share(a))
    in_tree = {e.character_id for e in tree}
    groups = _omission_groups(state, content, in_tree)
    grouped = {eid: g.key for g, ids in groups for eid in ids}
    ledger: dict[str, list[LedgerEntryView]] = {}
    for entry in state.ledger:
        ledger.setdefault(entry.character_id, []).append(LedgerEntryView(
            kind=entry.kind, text=entry.text, year=entry.term // TERMS_PER_YEAR,
            affected=[state.characters[a].name for a in entry.affected_ids if a in state.characters],
            group=grouped.get(entry.id),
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
    by_importance = lambda f: -f.importance_true  # noqa: E731
    return Reckoning(
        lineage_score_estimated=round(score_est, 2),
        lineage_score_revealed=round(score_rev, 2),
        lineage=nodes,
        omission_groups=[g for g, _ in groups],
        favors=list(state.favors),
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


# --- M9: people -------------------------------------------------------------------------------------


def _term_label(index: int) -> str:
    year, term = divmod(index, TERMS_PER_YEAR)
    return f"{['Winter', 'Summer', 'Vacation'][term]} {year}"


def _queue_views(state: GameState, content: Content) -> list[QueuedView]:
    out = []
    for q in state.interaction_queue:
        idef = content.interactions.interactions.get(q.interaction_id)
        c = state.characters.get(q.target_id)
        if idef is None or c is None:
            continue
        detail = ""
        if "finding_id" in q.params and q.params["finding_id"] in state.findings:
            detail = state.problems[state.findings[q.params["finding_id"]].problem_id].name
        if "candidate_id" in q.params and q.params["candidate_id"] in state.characters:
            detail = f"for {state.characters[q.params['candidate_id']].name}"
        out.append(QueuedView(id=q.id, interaction_id=idef.id, name=idef.name, target_id=c.id, target_name=c.name,
                              pool=idef.pool, cost=interactions.cost(state, idef, c), waiting=q.waiting, detail=detail))
    return out


def _needs(idef) -> list[str]:  # type: ignore[no-untyped-def]
    out = []
    if idef.gate.get("held_finding"):
        out.append("finding_id")
    if idef.gate.get("vacancy"):
        out.append("vacancy_id")
    if idef.id == "ask_recommendation":
        out.append("candidate_id")
    return out


def person_view(state: GameState, content: Content, cid: str) -> PersonView:
    """What the player knows about ``cid``: only what the player character would know (design rule 3)."""
    from .systems.appointments import chair_title
    from .systems.relationships import friendship

    c = state.characters.get(cid)
    if c is None:
        raise KeyError(cid)
    p = state.player
    is_player = c.id == p.id
    base = _character_view(state, cid, content)
    names = {x.id: x.name for x in state.characters.values()}
    uni = state.universities.get(c.university_id or "")
    year = state.date.year

    # Traits: with evidence and source.
    if is_player:
        traits = [FactView(key=t, name=content.traits[t].name if t in content.traits else t, source="yourself",
                           reliability=1.0, evidence=None, via_name=None, term=state.date.index) for t in c.traits]
    else:
        traits = [FactView(key=f.key, name=content.traits[f.key].name if f.key in content.traits else f.key,
                           source=f.source, reliability=f.reliability, evidence=f.evidence,
                           via_name=names.get(f.via_id or ""), term=f.term) for f in knowledge.known_traits(state, cid)]

    # Gifts: exact public stats; a likely range for Insight and Rigor.
    ranges = {s: (round(max(1.0, e.mean - 1.5 * e.sd), 1), round(min(20.0, e.mean + 1.5 * e.sd), 1))
              for s, e in sorted(c.stats_estimate.items())}
    src = knowledge.fact(state, cid, "stat", "estimate_source")
    if is_player:
        est_source = "yourself"
    elif p.id in c.advisor_ids:
        est_source = "advised"
    else:
        est_source = str(src.value) if src is not None else "reputation"

    # Work: what they are on, if the player has reason to know.
    work, work_source = None, None
    pr = state.problems.get(c.current_problem_id or "")
    close = is_player or p.id in c.advisor_ids or (c.university_id is not None and c.university_id == p.university_id)
    if pr is not None and close:
        work, work_source = pr.name, "yourself" if is_player else "close at hand"
    else:
        wf = knowledge.fact(state, cid, "work", "problem")
        if wf is not None:
            work, work_source = str(wf.value), f"{wf.source}, {_term_label(wf.term)}"
    findings = []
    for f in sorted(state.findings.values(), key=lambda x: (x.published_term or 0, x.id)):
        if f.published and any(a.character_id == cid for a in f.authors):
            findings.append((f.id, state.problems[f.problem_id].name, f.published_term // TERMS_PER_YEAR,
                             round(f.importance_estimate, 2), f.refuted))

    # The public record.
    record: list[RecordLine] = []
    for r in state.appointment_record:
        if r.character_id == cid:
            u = state.universities.get(r.university_id)
            record.append(RecordLine(year=r.term // TERMS_PER_YEAR,
                                     text=f"called as {r.rank} to {u.name if u else r.university_id}"))
    for aid, ast in sorted(state.academies.items()):
        if cid in ast.elected:
            record.append(RecordLine(year=ast.elected[cid], text=f"elected to the {content.academies[aid].name}"))
    for q in state.prize_questions:
        if cid in q.winner_ids and q.awarded_year is not None:
            record.append(RecordLine(year=q.awarded_year,
                                     text=f"won the {content.academies[q.academy_id].name}'s prize question"
                                          + (" (accessit)" if q.status == "accessit" else "")))
    for n in state.nobels:
        if n.laureate_id == cid:
            record.append(RecordLine(year=n.year, text=f"Nobel Prize ({content.disciplines[n.discipline_id].name})"))
    for jid, js in sorted(state.journals.items()):
        for et in js.editors:
            if et.character_id == cid:
                record.append(RecordLine(year=et.from_year, text=f"editor of {content.journals[jid].name}"))
    if c.doctorate_term is not None:
        record.append(RecordLine(year=c.doctorate_term // TERMS_PER_YEAR, text="doctorate"))
    for f in knowledge.facts(state, cid):
        if f.kind == "act":
            record.append(RecordLine(year=f.term // TERMS_PER_YEAR, text=str(f.value)))
    record.sort(key=lambda r: (r.year, r.text))

    # Relationships.
    fr = None if is_player else round(friendship(state, p.id, cid), 1)
    rel = None if is_player else state.relationships.get("|".join(sorted((p.id, cid))))
    known_friends, known_rivals = [], []
    for f in knowledge.facts(state, cid):
        if f.kind == "relationship" and f.value is True:
            kind, other = f.key.split(":", 1)
            if other in names:
                (known_friends if kind == "friend" else known_rivals).append((other, names[other]))
    adv = state.characters.get(c.advisor_ids[0]) if c.advisor_ids else None
    their_students = sorted(((s.id, s.name) for s in state.characters.values() if cid in s.advisor_ids),
                            key=lambda x: x[1])

    mood, mood_rel = stress.others_word(state, content, c) if c.alive else (None, "unknown")
    hopes = knowledge.fact(state, cid, "mood", "hopes")

    actions, held, vacs = [], [], []
    from .systems import dyads

    if not is_player and c.alive and p.alive:
        for idef, cost, why in interactions.options_for(state, content, c):
            priced = content.stress is not None and idef.id in content.stress.choices
            actions.append(ActionOptionView(id=idef.id, name=idef.name, description=idef.description, pool=idef.pool,
                                            cost=cost, locked=why, needs=_needs(idef), tier=idef.tier_name,
                                            repeat=round(dyads.contact_factor(state, content, c.id), 2),
                                            stress=stress.price_tip(content, p, idef.id) if priced else None))
        # The twelfth: the existing invitation to collaborate (04), which acts at once.
        why = None if p.current_problem_id else "you have no problem of your own in hand"
        if why is None:
            why = collaboration.invite_status(state, content, p, c)
        actions.append(ActionOptionView(id="invite_collaborator", name="Invite to collaborate",
                                        description="Ask them to join your work on your current problem. They work on it "
                                                    "with you; credit is split at publication.",
                                        pool="research", cost=0.0, locked=why))
        held = [ChoiceView(id=f.id, label=state.problems[f.problem_id].name) for f in interactions._held(state)]
        for v in state.vacancies:
            vacs.append(ChoiceView(id=v.id, label=chair_title(content, state, v),
                                   candidates=[(x, names[x]) for x in v.candidate_ids if x in names]))
    return PersonView(
        id=c.id, name=c.name, age=base["age"], alive=c.alive, death_year=c.death_year, sex=c.sex,
        registered_religion=c.registered_religion, origin=c.origin, ideology=c.ideology, position=c.position,
        university_id=c.university_id, university_name=uni.name if uni else None, discipline_id=c.discipline_id,
        discipline_name=content.disciplines[c.discipline_id].name, prestige=round(c.prestige, 1), is_player=is_player,
        stats_visible=base["stats_visible"] if not is_player else {s: round(c.stats_true.get(s), 2) for s in STAT_NAMES},
        estimates=base["estimates"], estimate_ranges=ranges, estimate_source=est_source, traits=traits,
        career=base["career"], occupation=base["occupation"], contract_firm=base["contract_firm"], commission=base["commission"], school=_school_of(state, c),
        work=work, work_source=work_source, findings=findings, record=record, friendship=fr,
        history=list(rel.history) if rel else [], known_friends=known_friends, known_rivals=known_rivals,
        advisor=(adv.id, adv.name) if adv else None, students=their_students, mood=mood, mood_reliability=mood_rel,
        hopes=str(hopes.value) if hopes else None, actions=actions, queued=[q for q in _queue_views(state, content)
                                                                              if q.target_id == cid],
        held_findings=held, vacancies=vacs, public_standing=standing_views(content, c, 20.0 if not is_player else 0.0),
    )


def standing_views(content: Content, c, min_abs: float = 0.0) -> list[StandingView]:  # type: ignore[no-untyped-def]
    """A person's public reputation by faction, as words and bands (strongest first)."""
    from .systems import currents

    out = []
    for fid, v in sorted(c.public_rep.items(), key=lambda kv: (-abs(kv[1]), kv[0])):
        if abs(v) < max(5.0, min_abs) or fid not in content.factions:
            continue
        out.append(StandingView(faction=fid, name=content.factions[fid].name, word=currents.rep_word(v),
                                band=currents.rep_band(v)))
    return out


def _school_label(state: GameState, content: Content, c) -> str | None:  # type: ignore[no-untyped-def]
    if not state.school_units:
        return None
    from .systems import schools

    sc = schools.school_of(state, c)
    if sc is None:
        return "drifted away" if c.school_drifted else None
    if sc.id == state.player.school_id:
        return "your school"
    rel = {"cordial": "", "hostile": ", hostile", "apostate": ", apostate", "main": ""}[sc.relation]
    return f"{schools.name(state, content, sc)}{rel}"


def school_view(state: GameState, content: Content) -> "SchoolView | None":
    from .systems import schools

    sc = schools.school_of(state, state.player)
    if sc is None:
        return None
    living = schools.living_members(state, sc)
    head = state.characters.get(sc.head_id or "")
    word = ("close-knit" if sc.cohesion >= 0.8 else "holding together" if sc.cohesion >= 0.55
            else "loose" if sc.cohesion >= 0.3 else "fraying")
    cadets = [f"{schools.name(state, content, x)} ({x.relation})" for x in state.school_units.values()
              if x.parent_id == sc.id]
    return SchoolView(name=schools.name(state, content, sc), head=head.name if head else None,
                      living_members=len(living), members_in_posts=sum(1 for m in living if m.position in schools.POSTED),
                      cohesion=word, cadets=cadets, status=sc.status)


def _doubt_fields(state: GameState, content: Content, f) -> dict:  # type: ignore[no-untyped-def]
    """D3: what the player privately thinks of a finding, and its public record of support and attack."""
    if content.doubt is None:
        return {}
    from .systems import doubt

    out: dict = {"core": f.core, "patched": f.patched, "rehabilitated": f.rehabilitated}
    if f.supporters:
        out["supporters"] = [state.characters[c].name for c in sorted(f.supporters) if c in state.characters]
    att = [a for a in state.attacks if a.finding_id == f.id] if state.attacks else []
    if att:
        out["attackers"] = sorted({state.characters[a.attacker_id].name for a in att if a.attacker_id in state.characters})
    p = state.player
    d = state.doubts.get(f"{f.id}|{p.id}")
    if d is not None:
        if d.reading_n:
            out["my_doubt"] = (f"Your replication {doubt.shown_band(content, p, d.reading or 0.0)} it "
                               f"({doubt.trust_note(state, content, p, f, d.reading_n)})")
        else:
            out["my_doubt"] = f"You have {doubt.word(d.strength)} about it"
        out["can_attack"] = doubt.can_attack(content, d) is None
    return out


def _culture_fields(state: GameState, content: Content, p) -> dict:  # type: ignore[no-untyped-def]
    """D2: the player's circle and the circles open to them, and their patron (a word for the strength)."""
    from .systems import culture

    out0 = {"advising_style": p.advising_style,
            "advising_styles": [(k, s.name, s.description) for k, s in content.advising.styles.items()]}
    if not content.circles or not p.alive:
        return out0
    circles = [CircleView(id=cd.id, name=culture.circle_name(state, content, cd, p.university_id),
                          description=cd.description, locked=why) for cd, why in culture.available(state, content, p)]
    out: dict = {**out0, "circles": circles, "circle": p.circle}
    pg = state.patronage.get(p.id)
    fg = content.figures.get(pg.figure_id) if pg is not None else None
    if pg is not None and fg is not None:
        warmth = "close" if pg.strength >= 60 else "warm" if pg.strength >= 30 else "cooling"
        out["patron"] = f"{fg.name} ({warmth})"
        out["patron_tip"] = (f"Your patron. A small grant each year, introductions (favor), a word when chairs in their "
                             f"fields fall vacant, help with the costs of fieldwork, and standing with their camp; their "
                             f"views rub off. Keep up the letters (at least {content.culture.patron_letters:g} months of "
                             f"correspondence a term) or it cools.")
    return out


def current_views(state: GameState, content: Content) -> list[CurrentView]:
    from .systems import currents

    p = state.player
    temps = currents.temperatures(state, content)
    out = []
    for cid, cd in content.currents.items():
        t = temps[cid]
        pos = currents.position(content, p, cid) if p.alive else 0.0
        if abs(pos) < 0.15:
            pw = "undecided"
        else:
            strength = "firmly for" if abs(pos) >= 0.6 else "leans to"
            pole = cd.poles[0] if pos > 0 else cd.poles[1]
            pw = f"{strength} {pole[:1].lower() + pole[1:] if pole[:2] != pole[:2].upper() else pole}"
        out.append(CurrentView(id=cid, name=cd.name, poles=cd.poles, temperature=round(t), word=currents.word(t),
                               hot=t >= content.current_settings.hot, position=round(pos, 2), position_word=pw))
    out.sort(key=lambda v: -v.temperature)
    return out


def _reception_word(f) -> str | None:  # type: ignore[no-untyped-def]
    """D6.3: how a published system is received (public knowledge; its coherence stays hidden)."""
    if f.type != "system" or not f.published:
        return None
    from .systems.reception import word

    return word(f.reception if f.reception is not None else 0.4, f.reception_phase == "low")


def _commission_name(content: Content, c) -> str | None:  # type: ignore[no-untyped-def]
    from .systems.commissions import current

    k = current(content, c)
    return k.name if k is not None else None
