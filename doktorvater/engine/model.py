"""Mutable game state.

Naming rule for hidden information: any field holding a value the player must
not see ends in ``_true`` (or is named ``hidden_*``). The player-visible
counterpart is an ``*_estimate`` field. Only ``engine.view`` turns state into
something a UI or policy may read, and it never copies ``_true``/``hidden_``
fields for anyone but the player character's own stats.

Static content (disciplines, backgrounds, traits, balance numbers) lives in
``engine.content`` and is referenced here by id.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_serializer

from .calendar import GameDate
from .rng import GameRng, RngState

SAVE_SCHEMA_VERSION = 1

STAT_NAMES: tuple[str, ...] = (
    "insight",
    "rigor",
    "breadth",
    "erudition",
    "sitzfleisch",
    "forbearance",
    "charm",
    "inspiration",
    "respectability",
)
HIDDEN_STATS: tuple[str, ...] = ("insight", "rigor")
STAT_MIN, STAT_MAX = 0.0, 20.0


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=False)

    def __setattr__(self, name: str, value: object) -> None:
        # Fast path (assignment is never validated): a declared field goes straight into the instance dict. Private
        # attributes, properties and unknown names (which raise) take pydantic's way.
        if name in type(self).__pydantic_fields__:
            self.__dict__[name] = value
        else:
            super().__setattr__(name, value)


class Position(StrEnum):
    STUDENT = "student"
    PRIVATDOZENT = "privatdozent"
    EXTRAORDINARIUS = "extraordinarius"
    ORDINARIUS = "ordinarius"
    EMERITUS = "emeritus"
    NONE = "none"


class ActionType(StrEnum):
    RESEARCH = "research"
    READ = "read"  # finding problems worth working on (04 "Finding problems")
    ADVISE = "advise"
    LECTURE = "lecture"
    FUNDRAISE = "fundraise"
    CULTIVATE = "cultivate"
    CORRESPOND = "correspond"
    ADMINISTRATION = "administration"


INTERESTING_ACTIONS = frozenset({ActionType.RESEARCH, ActionType.READ, ActionType.ADVISE})
SCUTWORK_ACTIONS = frozenset(set(ActionType) - INTERESTING_ACTIONS)


class Stats(Model):
    insight: float
    rigor: float
    breadth: float
    erudition: float
    sitzfleisch: float
    forbearance: float
    charm: float
    inspiration: float
    respectability: float

    def get(self, name: str) -> float:
        return getattr(self, name)

    def set(self, name: str, value: float) -> None:
        setattr(self, name, min(STAT_MAX, max(STAT_MIN, value)))


class Estimate(Model):
    """What the player believes about a hidden value: a mean and an uncertainty."""

    mean: float
    sd: float


# Every assignment of anyone's advisors, so GameState.children_index can update itself instead of rebuilding.
# (No constructor sets advisors: new characters get them by assignment.) Trimmed by starting a new generation.
ADVISOR_CHANGES: list = []
ADVISOR_GEN = [0]
# Bumped when anyone's post or life changes ("pos") or any published record changes ("work"): cache keys.
EPOCH = {"pos": 0, "work": 0}
_POS_FIELDS = frozenset(("position", "university_id", "death_year", "doctorate_term", "career_id"))
# Characters whose post or life changed, so GameState's world index can re-file just them (trimmed like the above).
POS_CHANGES: list = []
_EMPTY: dict = {}
POS_GEN = [0]


class _WorldIndex:
    """The living, in id order, and the living by (university, position). Kept current from POS_CHANGES."""

    __slots__ = ("chars_id", "gen", "pos", "known", "slot", "buckets", "living", "living_set", "memo")

    def __init__(self, chars: dict, gen: int, pos: int) -> None:
        self.chars_id, self.gen, self.pos = id(chars), gen, pos
        self.known: set[str] = set(chars)
        self.slot: dict[str, tuple] = {}
        self.buckets: dict[tuple, set[str]] = {}
        self.living = [chars[k] for k in sorted(chars) if chars[k].death_year is None]
        self.living_set = {c.id for c in self.living}
        self.memo: dict = {}  # query -> sorted ids; cleared whenever anyone is re-filed
        for c in self.living:
            s = (c.university_id, c.position)
            self.slot[c.id] = s
            self.buckets.setdefault(s, set()).add(c.id)

    def place(self, c) -> None:  # type: ignore[no-untyped-def]
        import bisect

        alive = c.death_year is None
        new = (c.university_id, c.position) if alive else None
        old = self.slot.get(c.id)
        if old != new:
            self.memo.clear()
            if old is not None:
                self.buckets[old].discard(c.id)
            if new is None:
                self.slot.pop(c.id, None)
            else:
                self.slot[c.id] = new
                self.buckets.setdefault(new, set()).add(c.id)
        if alive and c.id not in self.living_set:
            self.memo.clear()
            bisect.insort(self.living, c, key=lambda x: x.id)
            self.living_set.add(c.id)
        elif not alive and c.id in self.living_set:
            self._unlive(c.id)

    def drop(self, cid: str) -> None:
        self.memo.clear()
        old = self.slot.pop(cid, None)
        if old is not None:
            self.buckets[old].discard(cid)
        if cid in self.living_set:
            self._unlive(cid)

    def _unlive(self, cid: str) -> None:
        import bisect

        i = bisect.bisect_left(self.living, cid, key=lambda x: x.id)
        while self.living[i].id != cid:
            i += 1
        del self.living[i]
        self.living_set.discard(cid)


class Character(Model):
    id: str
    name: str
    birth_year: int
    death_year: int | None = None
    sex: Literal["male", "female"]
    registered_religion: str
    background: str
    origin: str  # name group / place of origin, e.g. "german", "polish"

    university_id: str | None = None
    position: Position = Position.NONE
    discipline_id: str
    current_problem_id: str | None = None

    stats_true: Stats
    stats_estimate: dict[str, Estimate] = Field(default_factory=dict)  # keys in HIDDEN_STATS

    traits: list[str] = Field(default_factory=list)
    hidden_traits: list[str] = Field(default_factory=list)

    ideology: str
    conviction: float  # 0 lukewarm .. 1 fervent
    romantic_axis: float  # -1 rationalist .. +1 romantic

    advisor_ids: list[str] = Field(default_factory=list)
    affinity_to_advisor: float = 0.0
    enrolled_term: int | None = None  # when they became a doctoral student
    doctorate_term: int | None = None
    left_academia_term: int | None = None
    # Recruitment signals, as shown to whoever saw the candidate (visible, but noisy and possibly inflated).
    exam: dict[str, float] = Field(default_factory=dict)  # insight, rigor
    letter: dict[str, float] = Field(default_factory=dict)  # insight, rigor
    letter_writer_id: str | None = None
    self_funded: bool = False  # family can pay; no stipend needed
    advising_weights: dict[str, float] = Field(default_factory=dict)  # student id -> relative share
    advised_months_last_term: float = 0.0
    replicating_finding_id: str | None = None  # a replication in progress takes research months first
    replication_months_left: float = 0.0
    correspond_months: float = 0.0  # last term's correspondence (keeps distant friendships alive)
    modifiers: list[StatModifier] = Field(default_factory=list)
    chosen_by_player: bool = False  # recruited by a character the player was playing
    months_advised_by_player: float = 0.0
    known_problem_ids: list[str] = Field(default_factory=list)  # beyond the minor problems of their own field
    joined_id: str | None = None  # working on this lead's problem (04 "Collaboration")
    team_ids: list[str] = Field(default_factory=list)  # those working on this character's problem
    reading_months_year: float = 0.0  # NPCs read once a year, with what they set aside
    marks: list[str] = Field(default_factory=list)  # what events remember about someone (e.g. sided_liberal_1848)
    prestige: float = 0.0
    allocation: dict[ActionType, float] = Field(default_factory=dict)
    money: float = 0.0
    private_income: float = 0.0  # marks per year from family means
    favor: float = 0.0  # mana: goodwill with ministry and colleagues
    influence: float = 0.0  # mana: weight in appointments
    # M9: stress (10, 9.3). Vulnerability is hidden, even from the character's player.
    stress: float = 0.0  # 0..100
    vulnerability: float = 0.35  # 0..1: how readily stress at the top level becomes an episode
    episode_until: int | None = None  # in an episode until this term (inclusive)
    stressed_this_term: bool = False  # a stressor struck this term (no vacation recovery)
    against_type_years: dict[str, int] = Field(default_factory=dict)  # trait -> years running acting against it
    # M10: a life outside the chair (content/careers.yaml), and industry contracts
    career_id: str | None = None
    career_term: int | None = None
    occupation: str | None = None  # a living outside the universities that isn't research (careers.yaml occupations)
    contract_until: int | None = None  # year; a firm's contract (chemistry, from the 1860s)
    contract_firm: str | None = None
    commission_id: str | None = None  # D6.4: a seat on a ministerial commission (fields.yaml)
    commission_until: int | None = None  # year
    # M11 fieldwork: away until this term (inclusive), working only on this problem, with this leader (themself,
    # or the one whose party they joined: a student along as hands, a local scholar).
    fieldwork_problem_id: str | None = None
    fieldwork_until: int | None = None
    fieldwork_leader_id: str | None = None
    fieldwork_terms: int = 0  # terms spent in the field, all told
    fieldwork_resume_id: str | None = None  # an NPC's unfinished work in the field, to go back to with money saved
    fieldwork_home_term: int | None = None  # when they came home from it
    # D1 (12): drift of one's positions on currents from what one has done (only for those who matter; the rest of
    # a position is derived, currents.position), and public reputation by faction (-100..100; kept for few).
    current_drift: dict[str, float] = Field(default_factory=dict)
    public_rep: dict[str, float] = Field(default_factory=dict)
    circle: str | None = None  # D2.2: where their cultivation months go (circles.yaml); None: no circle in particular
    school_id: str | None = None  # D4: the live school they belong to (None: none, or drifted away)
    advising_style: str = "balanced"  # D5.1: advising.yaml styles (the player's choice; NPCs by temperament)
    school_drifted: bool = False

    def __setattr__(self, name: str, value: object) -> None:
        if name in _POS_FIELDS:
            EPOCH["pos"] += 1
            if len(POS_CHANGES) > 50000:
                POS_CHANGES.clear()
                POS_GEN[0] += 1
            POS_CHANGES.append(self)
        elif name == "advisor_ids":
            if len(ADVISOR_CHANGES) > 20000:
                ADVISOR_CHANGES.clear()
                ADVISOR_GEN[0] += 1
            ADVISOR_CHANGES.append((self, list(self.__dict__.get("advisor_ids", ())), list(value)))  # type: ignore[call-overload]
        super().__setattr__(name, value)

    @property
    def alive(self) -> bool:
        return self.death_year is None

    def age(self, year: int) -> int:
        return year - self.birth_year


FactSource = Literal["advised", "collaborated", "colleague", "letter", "visit", "public", "rumor", "inherited",
                     "examination"]


class Fact(Model):
    """Something the player character knows about someone, and how (10, M9.1)."""

    subject_id: str
    kind: Literal["stat", "trait", "act", "relationship", "mood", "work"]
    key: str  # e.g. "insight", "courageous", "friend:c123", "problem"
    value: str | float | bool
    source: FactSource
    via_id: str | None = None  # who told you, for letters and rumors
    term: int
    reliability: float  # 0..1
    evidence: str | None = None  # e.g. "attacked Weber's result, 1842"


class StressNote(Model):
    """One reason the player character's stress moved this term (shown to them in full)."""

    term: int
    reason: str
    amount: float


class QueuedInteraction(Model):
    """An interaction the player has queued, paid from its pool at the start of the next term (10, M9.2)."""

    id: str
    interaction_id: str
    target_id: str
    params: dict[str, str] = Field(default_factory=dict)  # finding_id, vacancy_id, candidate_id
    queued_term: int
    paid: float = 0.0  # months paid so far: a thin pool pays over several terms
    waiting: str | None = None  # why it hasn't happened yet


class MonthDemand(Model):
    """An event's claim on the player's months from a pool (a colleague's lectures to cover)."""

    pool: str
    months: float
    until_term: int
    reason: str


class StatModifier(Model):
    """A temporary change to a stat (grief, a scandal), reverted at ``until_term``."""

    stat: str
    delta: float  # the change actually applied (after clipping)
    until_term: int
    reason: str


LedgerKind = Literal["act", "knowing_contribution", "omission", "consequence", "accomplishment"]


class LedgerEntry(Model):
    """What a life cost, and what it gave (05 "The ledger"). Never netted against anything."""

    id: str
    term: int
    character_id: str  # who it's charged to (or credited to)
    kind: LedgerKind
    text: str  # short, factual, no commentary
    affected_ids: list[str] = Field(default_factory=list)  # named people the game knows
    magnitude: float | None = None
    source_finding_ids: list[str] = Field(default_factory=list)
    source_event_id: str | None = None  # the event or decision that produced it (omissions are grouped by it)
    revealed: bool = True  # hidden entries come out later, at the latest at the reckoning


class EventHook(Model):
    """Something a system noticed that an event may respond to (a near-tie, a death, a refutation)."""

    kind: str
    roles: dict[str, str] = Field(default_factory=dict)  # role name -> character or finding id
    data: dict[str, Any] = Field(default_factory=dict)


class Chair(Model):
    discipline_id: str
    holder_id: str | None = None
    rank: Literal["ordinarius", "extraordinarius"] = "ordinarius"


class Vacancy(Model):
    """An empty chair the faculty will fill next term (08 'Chairs and appointments')."""

    id: str
    university_id: str
    chair_index: int
    discipline_id: str
    rank: Literal["ordinarius", "extraordinarius"]
    opened_term: int
    candidate_ids: list[str]
    lobby: dict[str, float] = Field(default_factory=dict)  # candidate id -> lobbying bonus
    declined_ids: list[str] = Field(default_factory=list)  # called, but said no
    waivers: list[str] = Field(default_factory=list)  # excluded by rule, but the ministry made an exception
    imposed_id: str | None = None  # the ministry's own candidate, if it overrode the faculty
    displaced_id: str | None = None  # the faculty's choice it overrode
    prompted: bool = False  # the player was asked about it (10, Phase 0.1); otherwise it goes in the digest


class AppointmentRecord(Model):
    """One appointment, for the record (the simulator's reads; later, the dominance metrics of 10, M10)."""

    term: int
    character_id: str
    university_id: str
    discipline_id: str
    rank: Literal["ordinarius", "extraordinarius"]
    from_university_id: str | None = None  # where they were called from, if they moved
    outside: bool = False  # from outside the universities


class University(Model):
    id: str
    name: str
    state: str  # polity id, e.g. "hanover"
    prestige_by_discipline: dict[str, float]
    funding: float  # marks per year available to the faculty
    chairs: list[Chair]
    equipment: dict[str, int] = Field(default_factory=dict)  # kind -> level (04 "Equipment and institutes")
    equipment_fund: float = 0.0  # marks set aside for apparatus
    institutes: list[str] = Field(default_factory=list)  # discipline ids
    collection_care: float = 0.0  # D6.2: toward the next level of its natural history collection (-1 .. +1)


FindingType = Literal["result", "method", "instrument", "corpus", "system"]  # system: philosophy (D6.3)


class Problem(Model):
    """An open question. Problems are shared: everyone races on the same ones.

    ``requires`` lists problems that must be closed by a published finding
    before this one can be attempted; the resulting findings become the new
    finding's ``depends_on``.
    """

    id: str
    program_id: str
    discipline_id: str
    name: str
    type: FindingType = "result"
    difficulty: float  # absolute progress needed (content difficulty x difficulty_scale)
    importance_true: float
    importance_estimate: float
    requires: list[str] = Field(default_factory=list)  # problem ids
    earliest_year: int | None = None
    minor: bool = False
    progress_true: dict[str, float] = Field(default_factory=dict)  # character id -> progress
    progress_rumor: dict[str, float] = Field(default_factory=dict)  # character id -> fraction, as heard
    is_anomaly: bool = False
    min_equipment: dict[str, int] = Field(default_factory=dict)  # kind -> level needed at the researcher's university
    fieldwork: dict[str, Any] | None = None  # M11: kind, terms, place, cost; only solvable in the field
    team_work: dict[str, dict[str, float]] = Field(default_factory=dict)  # lead id -> contributor id -> progress
    opened_year: int | None = None  # first year it was open (anomalies strain more the longer they stay open)
    closed: bool = False
    finding_id: str | None = None  # the published finding that closed it


class Authorship(Model):
    character_id: str
    credit_share: float  # as published
    work_share: float | None = None  # who really did the work, for joint findings (posterity sees it)

    def __setattr__(self, name: str, value: object) -> None:
        if name == "credit_share":
            EPOCH["work"] += 1
        super().__setattr__(name, value)


class Replication(Model):
    """A public record: someone repeated the work and did or did not get the same result."""

    character_id: str
    term: int
    confirmed: bool

class Finding(Model):
    id: str
    problem_id: str
    program_id: str
    type: FindingType
    authors: list[Authorship]
    completed_term: int
    published_term: int | None = None  # GameDate.index; None while held
    held: bool = False
    scooped: bool = False  # someone else published first; never published
    rushed: bool = False
    credit_split: str | None = None  # generous | contribution | self_serving, for joint findings
    hold_until_term: int | None = None  # NPC perfectionists
    sound_true: bool
    importance_true: float
    confidence_logodds: float
    importance_estimate: float
    depends_on: list[str] = Field(default_factory=list)
    built_on: int = 0  # later findings that rested on this one and worked
    replications: list[Replication] = Field(default_factory=list)
    refuted: bool = False  # public verdict; may be wrong
    refuted_term: int | None = None
    # Where it appeared (03 "Journals"). proceedings: before the field had a journal; private: turned down everywhere.
    venue_id: str | None = None  # a journal id
    venue_kind: Literal["journal", "proceedings", "private"] | None = None
    venue_reputation: float | None = None  # the journal's reputation when it printed it
    in_press: bool = False  # submitted and accepted (or on an editor's desk), not yet printed
    withdrawn: bool = False  # a referee caught an error: the author went back to work
    tried_journal_ids: list[str] = Field(default_factory=list)  # journals that turned it down
    # D3 (12): doubt and refutation
    flaw: str | None = None  # hidden: calculation | literature | conceptual | artifact | fabrication (unsound only)
    core: bool = False  # what its program stands on (else its protective belt)
    supporters: dict[str, float] = Field(default_factory=dict)  # who vouched for it publicly, and how strongly
    patched: int = 0  # times its authors adjusted it under attack
    rehabilitated: bool = False  # refuted, and later shown right
    # D6.3: a philosophical system's standing (0..1), public; it rises and falls in reception cycles
    reception: float | None = None
    reception_phase: str = ""  # "fashion" | "low" (out of favor: a rise to 0.5 is a return) | "" (in between)

    def __setattr__(self, name: str, value: object) -> None:
        if name in ("published_term", "refuted", "authors"):
            EPOCH["work"] += 1
        super().__setattr__(name, value)

    @property
    def published(self) -> bool:
        return self.published_term is not None


class Relationship(Model):
    friendship: float = 0.0  # -100..100; negative is rivalry
    history: list[str] = Field(default_factory=list)


def _new_relationship() -> "Relationship":
    """Relationship() without validation (it has no arguments to check): the hot path creates thousands a year."""
    r = object.__new__(Relationship)
    object.__setattr__(r, "__dict__", {"friendship": 0.0, "history": []})
    object.__setattr__(r, "__pydantic_fields_set__", set())
    object.__setattr__(r, "__pydantic_extra__", None)
    object.__setattr__(r, "__pydantic_private__", None)
    return r


def relationship_key(a: str, b: str) -> str:
    """Stable, order-independent key for a pair of characters."""
    if a == b:
        raise ValueError("a character has no relationship with themself")
    lo, hi = (a, b) if a < b else (b, a)
    return f"{lo}|{hi}"


class LogEntry(Model):
    term_index: int
    text: str
    kind: str = "info"
    character_ids: list[str] = Field(default_factory=list)
    epigraph: str | None = None  # a Faust line for a turning point (content/epigraphs.yaml)


class DecisionOption(Model):
    id: str
    label: str
    enabled: bool = True
    locked_reason: str | None = None
    tip: str | None = None  # shown on hover: what the choice costs in stress, and why


class Decision(Model):
    """A choice the player must make before the next term can be advanced."""

    id: str
    kind: str
    character_id: str | None = None
    created_term: int
    prompt: str
    options: list[DecisionOption]
    payload: dict[str, Any] = Field(default_factory=dict)
    epigraph: str | None = None  # a Faust line for a turning point (content/epigraphs.yaml)


class ProgramState(Model):
    """Mutable per-program bookkeeping (static definitions live in content)."""

    id: str
    milestones_reached: int = 0
    minor_problems_generated: int = 0


ParadigmStatus = Literal["reigning", "dormant", "challenging", "adopted", "superseded"]
Stance = Literal["converts", "waits", "resists"]


class ParadigmState(Model):
    """Where a paradigm stands (04 "Paradigm shifts"). Strain is hidden; the player sees an estimate."""

    id: str
    status: ParadigmStatus
    strain_true: float = 0.0  # hidden
    strain_estimate: float | None = None  # the player's reading, redrawn yearly
    hinge_finding_id: str | None = None
    founder_id: str | None = None
    founded_term: int | None = None
    crank: bool = False  # founded before the strain was there
    # Each run, each field's temper is drawn afresh (hidden): how much strain it bears before a
    # challenger is taken seriously, and how much its chairs resist new ideas.
    threshold_true: float | None = None  # challengers only; None until drawn
    conservatism_true: float = 0.0  # off every chair's stance score
    stances: dict[str, Stance] = Field(default_factory=dict)  # chair holders (and the player)
    converted_at: dict[str, float] = Field(default_factory=dict)  # id -> share of chairs converted when they did
    adopted_term: int | None = None


class EditorTerm(Model):
    character_id: str
    from_year: int
    to_year: int | None = None


class JournalState(Model):
    """A journal's editor and reputation (03 "Journals"). Reputation is public."""

    id: str
    editor_id: str | None = None
    reputation: float
    editors: list[EditorTerm] = Field(default_factory=list)
    printed: int = 0
    rejected: dict[str, str] = Field(default_factory=dict)  # finding id -> the editor who turned it down
    vindicated: list[str] = Field(default_factory=list)  # rejections that proved important (the Mayer case)
    offer_pending: bool = False  # the editorship has been offered to the player
    desk: dict[str, int] = Field(default_factory=dict)  # the player's desk decisions: accept/revise/reject/sit -> count


class Submission(Model):
    """A paper accepted and in press, or on the player's desk."""

    finding_id: str
    journal_id: str
    until_term: int | None = None  # printed at the start of this term; None: on the player's desk
    sat_on_by: str | None = None  # the editor who is sitting on it


class AcademyState(Model):
    id: str
    member_ids: list[str] = Field(default_factory=list)  # living members
    elected: dict[str, int] = Field(default_factory=dict)  # everyone ever elected -> year
    next_prize_year: int | None = None
    slate: list[str] = Field(default_factory=list)  # an election waiting on the player's vote
    slate_scores_true: dict[str, float] = Field(default_factory=dict)  # hidden: the members' standing of each


class PrizeQuestion(Model):
    """A Preisfrage: an academy poses a real open problem with a deadline (03)."""

    id: str
    academy_id: str
    problem_id: str
    posed_year: int
    deadline_year: int
    status: Literal["open", "awarded", "accessit", "lapsed"] = "open"
    winner_ids: list[str] = Field(default_factory=list)
    awarded_year: int | None = None


class NobelPrize(Model):
    year: int
    discipline_id: str
    laureate_id: str
    nominations: int = 0
    passed_over_true: str | None = None  # hidden: whom posterity would have chosen (revealed at the reckoning)


class Trip(Model):
    """D5.4: a record of one stay in the field, for the chronicle and the balance reads."""

    lead_id: str
    kind: str
    start: int
    end: int | None = None
    died: bool = False
    finds: int = 0
    windfalls: int = 0
    prestige_before: float = 0.0
    prestige_after: float | None = None  # three years after coming home
    fit: float = 1.0  # how well the lead's background and traits suit the kind (the product of the perks)


class ChainStep(Model):
    """D5.2: the next step of an event chain, due in a given term."""

    event_id: str
    term: int
    roles: dict[str, str] = Field(default_factory=dict)
    data: dict[str, Any] = Field(default_factory=dict)


class School(Model):
    """D4: a live school (not the genealogy, which never changes)."""

    id: str
    founder_id: str
    head_id: str | None
    parent_id: str | None = None  # the school it split from
    relation: Literal["main", "cordial", "hostile", "apostate"] = "main"  # toward the parent
    discipline_id: str
    member_ids: list[str] = Field(default_factory=list)  # everyone who has belonged and not left (dead included)
    founded_term: int
    last_member_term: int  # when a new doctoral member last joined
    status: Literal["active", "dormant", "extinct"] = "active"
    dormant_since: int | None = None
    extinct_term: int | None = None
    revived_term: int | None = None
    name: str | None = None
    cohesion: float = 1.0


class Doubt(Model):
    """D3: a character's private doubt about a finding (a flag), and their readings of it if they replicated."""

    finding_id: str
    character_id: str
    strength: float  # 0..~1.5: how strong the reason to doubt is
    source: str  # read | built_on | failed_build | told | replication | reinterpretation | counter
    term: int
    reading_sum: float = 0.0  # sum of readings (+ supports, - against); hidden noise and bias included
    reading_n: int = 0
    acted: str | None = None  # sit | support | letter | hand | attack | None (nothing yet)

    @property
    def reading(self) -> float | None:
        return self.reading_sum / self.reading_n if self.reading_n else None


class Attack(Model):
    """D3.5: a public attack on a finding, kept until vindication settles it."""

    id: str
    attacker_id: str
    finding_id: str
    intensity: Literal["query", "correction", "full"]
    term: int
    persuaded: bool
    grudge: bool = False  # driven by hostility and poor judgment
    cascade: bool = False  # part of a wave
    settled: bool = False
    prestige_delta: float = 0.0  # what it has brought the attacker so far (gains, losses, vindication)
    strength: float = 0.0  # the reading it rested on (how far against)


class Streit(Model):
    """D3.6: a public quarrel over an attacked finding, for a few terms."""

    attack_id: str
    attacker_id: str
    author_id: str
    finding_id: str
    until_term: int


class Patronage(Model):
    """A patron figure has taken someone up (12, D2.4). Kept up by letters; strength 0..100."""

    figure_id: str
    strength: float
    since_term: int


class GameOver(Model):
    reason: Literal["time", "extinction"]
    term_index: int


class GameState(Model):
    schema_version: int = SAVE_SCHEMA_VERSION
    content_fingerprint: str
    seed: int
    date: GameDate
    rng_state: RngState | None = None

    next_ids: dict[str, int] = Field(default_factory=dict)
    player_character_id: str
    lineage_root_id: str

    characters: dict[str, Character] = Field(default_factory=dict)
    universities: dict[str, University] = Field(default_factory=dict)
    programs: dict[str, ProgramState] = Field(default_factory=dict)
    paradigms: dict[str, ParadigmState] = Field(default_factory=dict)
    journals: dict[str, JournalState] = Field(default_factory=dict)
    submissions: list[Submission] = Field(default_factory=list)
    academies: dict[str, AcademyState] = Field(default_factory=dict)
    prize_questions: list[PrizeQuestion] = Field(default_factory=list)
    nobels: list[NobelPrize] = Field(default_factory=list)
    nobel_nominations: dict[str, str] = Field(default_factory=dict)  # the player's, discipline -> character id
    favors: list[str] = Field(default_factory=list)  # favoritism in votes and prizes: posterity sees it
    # M9 (10): what the player character knows about others; queued interactions; claims on their months.
    knowledge: dict[str, list[Fact]] = Field(default_factory=dict)  # subject id -> facts
    interaction_queue: list[QueuedInteraction] = Field(default_factory=list)
    month_demands: list[MonthDemand] = Field(default_factory=list)
    stress_notes: list[StressNote] = Field(default_factory=list)  # the player character's, recent terms
    schools: dict[str, str] = Field(default_factory=dict)  # M10: NPC school roots -> the school's name
    # NPCs simulated once a year (turn.background_ids), chosen at the first term of each year; saved so a
    # resumed game makes the same choice.
    background: list[str] = Field(default_factory=list)
    background_year: int | None = None
    pending_disciplines: list[str] = Field(default_factory=list)  # M11: disciplines that haven't emerged yet
    emerged: dict[str, int] = Field(default_factory=dict)  # M11: discipline -> the year it emerged
    bookmark_id: str | None = None  # M11: where this game started
    problems: dict[str, Problem] = Field(default_factory=dict)
    findings: dict[str, Finding] = Field(default_factory=dict)
    relationships: dict[str, Relationship] = Field(default_factory=dict)
    # Open recruitment pools: "university|discipline" -> candidate character ids (vacation term until next term).
    recruitment_pools: dict[str, list[str]] = Field(default_factory=dict)
    # Public reputation of each discipline: recent published importance, decaying yearly. Drives new chairs.
    discipline_reputation: dict[str, float] = Field(default_factory=dict)
    vacancies: list[Vacancy] = Field(default_factory=list)
    last_appointed: dict[str, int] = Field(default_factory=dict)  # who took a post in which round (work_index)
    # Posts someone was called to and declined: character id -> ["university:discipline:rank"]. That department
    # doesn't call them to that post again.
    declined_posts: dict[str, list[str]] = Field(default_factory=dict)
    # The player's friends and rivals as last told to them (other id -> "friend" | "rival"), and whose they are:
    # a change between terms is announced (relationships.bond_news). None: not yet taken (nothing to announce).
    player_bonds: dict[str, str] | None = None
    player_bonds_of: str | None = None
    # D1 (12): heat events and acts have added to currents (fading yearly); the salience gate's cap on choices a term
    # (the player's "prompt me less / more"), and choices held over from last term (each is held once, then settled).
    current_heat: dict[str, float] = Field(default_factory=dict)
    prompt_cap: int = 3
    deferred_decisions: list[Decision] = Field(default_factory=list)
    # D2 (12): salon hostesses by university town (NPC ids); patrons by protégé; the player's last encounter.
    salon_hosts: dict[str, str] = Field(default_factory=dict)
    patronage: dict[str, Patronage] = Field(default_factory=dict)
    last_encounter_term: int | None = None
    # D3 (12)
    doubts: dict[str, Doubt] = Field(default_factory=dict)  # "finding|character"
    attacks: list[Attack] = Field(default_factory=list)
    streits: list[Streit] = Field(default_factory=list)
    program_anomalies: dict[str, float] = Field(default_factory=dict)
    program_heads: dict[str, str] = Field(default_factory=dict)  # program -> its leading living author
    program_released: dict[str, int] = Field(default_factory=dict)  # program -> term of its last wave
    # D4 (12)
    school_units: dict[str, School] = Field(default_factory=dict)
    school_deaths: list[str] = Field(default_factory=list)  # who died this year (for deathbed reconciliations)
    # D5 (12)
    chains: list[ChainStep] = Field(default_factory=list)  # the next steps of event chains, by term
    dyad_last: dict[str, int] = Field(default_factory=dict)  # student -> term of their last advising event
    bond_last: dict[str, int] = Field(default_factory=dict)  # person -> term of their last friendship/rivalry event
    contact: dict[str, int] = Field(default_factory=dict)  # person -> term the player last interacted with them
    contact_count: dict[str, int] = Field(default_factory=dict)  # person -> interactions this term (reset each term)
    campaign_marks: dict[str, int] = Field(default_factory=dict)  # D7: "<campaign>|<character>" -> 1 warned, 2 investigated, 3 done
    tier_counts: dict[str, int] = Field(default_factory=dict)  # touch / engage / invest (the player's) and dyad / bond / chain events, over the game
    trips: list[Trip] = Field(default_factory=list)  # D5.4: digs and expeditions (not archive trips)
    appointment_record: list[AppointmentRecord] = Field(default_factory=list)
    ledger: list[LedgerEntry] = Field(default_factory=list)
    event_hooks: list[EventHook] = Field(default_factory=list)  # cleared every term by the events phase
    event_history: dict[str, int] = Field(default_factory=dict)  # event id (or id:character) -> term last fired
    player_history: list[str] = Field(default_factory=list)  # every character the player has played, in order
    event_flags: list[str] = Field(default_factory=list)  # kept sorted; see add_flag
    new_discoveries: list[str] = Field(default_factory=list)  # only in saves from before question_news
    question_news: dict[str, str] = Field(default_factory=dict)  # problem id -> how the player learned of it, until told
    questions_heard: dict[str, int] = Field(default_factory=dict)  # problem id -> term the player was told of it (recent)
    log: list[LogEntry] = Field(default_factory=list)
    pending_decisions: list[Decision] = Field(default_factory=list)
    game_over: GameOver | None = None

    _rng: GameRng = PrivateAttr()
    # Caches, never saved: the living (rebuilt when someone is added, removed or dies) and per-term values.
    _world: _WorldIndex | None = PrivateAttr(default=None)
    _deaths: int = PrivateAttr(default=0)
    _term_cache: dict = PrivateAttr(default_factory=dict)
    _rel_index: dict = PrivateAttr(default_factory=dict)
    _children: tuple | None = PrivateAttr(default=None)  # (characters id, generation, position, version, index)
    _rel_known: set = PrivateAttr(default_factory=set)
    _work_begun: bool = PrivateAttr(default=False)  # set by the term loop once the term's allocation is made

    def model_post_init(self, __context: Any) -> None:
        self._rng = GameRng(seed=self.seed, state=self.rng_state)

    @model_serializer(mode="wrap")
    def _serialize(self, handler: Any) -> dict[str, Any]:
        # Always capture the live RNG position, so every dump can be resumed exactly.
        self.rng_state = self._rng.get_state()
        return handler(self)

    # --- helpers ---------------------------------------------------------
    @property
    def rng(self) -> GameRng:
        return self.__pydantic_private__["_rng"]  # type: ignore[index,no-any-return]  # (fast path)

    def new_id(self, prefix: str) -> str:
        n = self.next_ids.get(prefix, 0) + 1
        self.next_ids[prefix] = n
        return f"{prefix}{n:05d}"

    def has_flag(self, flag: str) -> bool:
        return flag in self.event_flags

    def add_flag(self, flag: str) -> None:
        if flag not in self.event_flags:
            self.event_flags.append(flag)
            self.event_flags.sort()

    def clear_flag(self, flag: str) -> None:
        if flag in self.event_flags:
            self.event_flags.remove(flag)

    def add_log(self, text: str, kind: str = "info", character_ids: list[str] | None = None,
                epigraph: str | None = None) -> None:
        self.log.append(LogEntry(term_index=self.date.index, text=text, kind=kind,
                                 character_ids=character_ids or [], epigraph=epigraph))

    @property
    def player(self) -> Character:
        return self.characters[self.player_character_id]

    def living_characters(self) -> list[Character]:
        """Living characters in id order (deterministic)."""
        return list(self.world().living)

    def world(self) -> _WorldIndex:
        """The world index, brought up to date: re-files whoever changed post or life, was added or removed."""
        priv = self.__pydantic_private__
        w = priv["_world"]  # type: ignore[index]
        chars = self.characters
        if w is None or w.chars_id != id(chars) or w.gen != POS_GEN[0]:
            w = priv["_world"] = _WorldIndex(chars, POS_GEN[0], len(POS_CHANGES))  # type: ignore[index]
            return w  # type: ignore[no-any-return]
        known = w.known
        if len(known) != len(chars) or (chars and next(reversed(chars)) not in known):
            keys = chars.keys()
            for cid in known - keys:
                w.drop(cid)
            for cid in sorted(keys - known):
                w.place(chars[cid])
            known.intersection_update(keys)
            known.update(keys)
        if w.pos < len(POS_CHANGES):
            for obj in POS_CHANGES[w.pos:]:
                if chars.get(obj.id) is obj:
                    w.place(obj)
            w.pos = len(POS_CHANGES)
        return w  # type: ignore[no-any-return]

    def living_at(self, university_id: str | None, *positions: Position) -> list[Character]:
        """The living at a university in these posts, in id order."""
        w = self.world()
        key = (university_id, positions)
        ids = w.memo.get(key)
        if ids is None:
            ids = w.memo[key] = sorted(i for p in positions for i in w.buckets.get((university_id, p), ()))
        chars = self.characters
        return [chars[i] for i in ids]

    def living_in(self, *positions: Position) -> list[Character]:
        """The living in these posts anywhere, in id order."""
        w = self.world()
        key = ("*", positions)
        ids = w.memo.get(key)
        if ids is None:
            want = set(positions)
            ids = w.memo[key] = sorted(i for (u, p), s in w.buckets.items() if p in want for i in s)
        chars = self.characters
        return [chars[i] for i in ids]

    def relations_of(self, cid: str) -> list[tuple[str, "Relationship"]]:
        """(other id, relationship) for everyone ``cid`` has a relationship with, by other id. Rebuilt only when
        pairs are added or removed."""
        rels = self.relationships
        mine = self.relation_keys(cid)
        return [(o, rels[k]) for o, k in sorted(mine.items()) if k in rels]

    def relation_keys(self, cid: str) -> dict[str, str]:
        """Other id -> relationship key, for everyone ``cid`` has a relationship with (unordered; read-only)."""
        priv = self.__pydantic_private__
        rels = self.relationships
        known = priv["_rel_known"]  # type: ignore[index]
        index = priv["_rel_index"]  # type: ignore[index]
        if len(known) != len(rels) or (rels and next(reversed(rels)) not in known):
            keys = rels.keys()
            for k in known - keys:  # pruned
                a, b = k.split("|")
                index[a].pop(b, None)
                index[b].pop(a, None)
            for k in keys - known:  # new
                a, b = k.split("|")
                index.setdefault(a, {})[b] = k
                index.setdefault(b, {})[a] = k
            known.intersection_update(keys)
            known.update(keys)
        return index.get(cid, _EMPTY)  # type: ignore[no-any-return]

    def children_index(self) -> dict[str, list[str]]:
        """Advisor id -> everyone (any stage, alive or not) who had them, in id order. Read-only; cached."""
        import bisect

        ch = self._children
        if ch is None or ch[0] != id(self.characters) or ch[1] != ADVISOR_GEN[0]:
            index: dict[str, list[str]] = {}
            for k in sorted(self.characters):
                for a in self.characters[k].advisor_ids:
                    index.setdefault(a, []).append(k)
            ch = (id(self.characters), ADVISOR_GEN[0], len(ADVISOR_CHANGES), (ch[3] + 1) if ch else 0, index)
        elif ch[2] < len(ADVISOR_CHANGES):
            index = ch[4]
            changed = False
            for obj, old, new in ADVISOR_CHANGES[ch[2]:]:
                if self.characters.get(obj.id) is not obj:
                    continue  # another game's character
                for a in old:
                    lst = index.get(a, [])
                    if obj.id in lst:
                        lst.remove(obj.id)
                for a in new:
                    lst = index.setdefault(a, [])
                    if obj.id not in lst:
                        bisect.insort(lst, obj.id)
                changed = True
            ch = (ch[0], ch[1], len(ADVISOR_CHANGES), ch[3] + (1 if changed else 0), index)
        self._children = ch
        return ch[4]  # type: ignore[no-any-return]

    def children_version(self) -> int:
        self.children_index()
        return self._children[3]  # type: ignore[index]

    def note_death(self) -> None:
        self._deaths += 1

    @property
    def work_index(self) -> int:
        """The first term whose work is still to come: this term until its allocation is made, and between terms
        (an answer to a decision takes effect from the term about to run); the next term once the work has begun.

        Durations count from here, so a thing that lasts N terms lasts N terms of work whether an event began it in
        the middle of a term or the player's answer began it between terms. ``until`` = ``work_index + N - 1``.
        """
        return self.date.index + (1 if self._work_begun else 0)

    def until(self, terms: int) -> int:
        """The last term of something that lasts ``terms`` terms of work (at least one), starting now."""
        return self.work_index + max(1, int(terms)) - 1

    def term_cached(self, key: tuple, build):  # type: ignore[no-untyped-def]
        """A cached value: one slot per name (``key[0]``), rebuilt when the term or the rest of ``key`` changes.

        Nothing else ever evicts a slot, so a snapshot taken early in a term holds for the whole term.
        """
        name, full = key[0], (self.date.index, *key[1:])
        slot = self._term_cache.get(name)
        if slot is None or slot[0] != full:
            slot = (full, build())
            self._term_cache[name] = slot
        return slot[1]

    def students_index(self) -> dict[str, list[Character]]:
        """Advisor id -> current (living) doctoral students, in id order. Read-only; cached until anyone's post,
        life or advisors change."""
        def build() -> dict[str, list[Character]]:
            index: dict[str, list[Character]] = {}
            for c in self.living_characters():
                if c.position == Position.STUDENT:
                    for a in c.advisor_ids:
                        index.setdefault(a, []).append(c)
            return index

        key = ("students", len(self.characters), sum(self.next_ids.values()), EPOCH["pos"], self.children_version())
        return self.term_cached(key, build)  # type: ignore[no-any-return]

    def relationship(self, a: str, b: str) -> Relationship:
        key = relationship_key(a, b)
        rels = self.relationships
        rel = rels.get(key)
        if rel is None:
            rel = rels[key] = _new_relationship()
            priv = self.__pydantic_private__
            known = priv["_rel_known"]  # type: ignore[index]
            if known and key not in known:  # keep the index (relations_of) current
                known.add(key)
                x, y = key.split("|")
                index = priv["_rel_index"]  # type: ignore[index]
                index.setdefault(x, {})[y] = key
                index.setdefault(y, {})[x] = key
        return rel
