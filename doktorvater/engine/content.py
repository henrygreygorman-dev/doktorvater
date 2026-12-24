"""Static, data-driven content loaded from YAML.

Everything a designer might want to change without touching engine code lives
in ``doktorvater/content/*.yaml``: disciplines, universities, backgrounds,
traits, names, the economy, the starting scenario and the balance constants.
Content is validated on load, cross-checked, and fingerprinted so that a save
can tell whether it was made with different content.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any, ClassVar, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_validator

from .model import STAT_NAMES, ActionType, Position

DEFAULT_CONTENT_DIR = Path(__file__).resolve().parent.parent / "content"


class C(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --- balance -------------------------------------------------------------


class StatGenBalance(C):
    mean: float
    sd: float
    min: float
    max: float


class AgingBalance(C):
    insight_growth: float
    insight_growth_until: int
    insight_decline: float
    insight_decline_after: int
    rigor_growth: float
    rigor_growth_until: int
    sitzfleisch_decline: float
    sitzfleisch_decline_after: int
    forbearance_decline: float
    forbearance_decline_after: int


class MortalityBalance(C):
    base_hazard: float  # yearly probability of death at base_age
    base_age: int
    doubling_years: float
    min_age: int  # no age-based deaths before this


class BudgetBalance(C):
    base_months: float
    months_per_sitzfleisch: float
    scutwork_base: float
    scutwork_per_forbearance: float
    slippage_forbearance_pivot: float
    slippage_rate: float
    teaching_months: dict[Position, float]


class ResearchBalance(C):
    difficulty_scale: float
    noise_sd: float
    breadth_base: float
    breadth_per_point: float
    inspiration_per_point: float
    erudition_per_month: float
    soundness_rigor_pivot: float
    soundness_rigor_scale: float
    importance_insight_base: float
    importance_insight_divisor: float
    importance_noise_sd: float
    importance_estimate_noise_sd: float
    confidence_prestige_weight: float
    hold_importance_growth: float
    rush_threshold: float
    rush_rigor_penalty: float
    near_tie_threshold: float
    near_tie_max: int  # only this many, the closest to finishing, dispute priority over one finding


class TestingBalance(C):
    build_success_boost: float  # log-odds to each finding a successful new result rests on
    build_fail_chance: float  # chance that work resting on an unsound finding fails
    build_fail_penalty: float  # log-odds off every finding the failed work rested on
    build_fail_progress_kept: float  # fraction of the difficulty kept after an unexplained failure
    importance_drift_per_build: float  # importance estimate moves this share toward the truth per dependent
    posterity_drift_per_decade: float
    replication_months_min: float
    replication_months_max: float
    replication_confirm: float  # log-odds when a replication reproduces the result
    replication_fail: float  # log-odds lost when it doesn't
    replication_prestige: float  # x importance estimate, for the replicator (unglamorous)
    refutation_prestige: float  # x importance estimate, for whoever pushes a finding over the edge
    refuted_threshold: float  # confidence below this = refuted
    refuted_author_penalty: float  # share of the publication prestige the authors lose
    refuted_dependent_penalty: float  # log-odds off every finding resting on a refuted one
    failed_replication_friendship: float
    refutation_friendship: float
    npc_replication_chance: float  # per term, per NPC researcher with nothing to replicate
    npc_hate_multiplier: float  # weight on findings by authors they dislike
    npc_hate_threshold: float  # friendship at or below this counts as dislike


class EstimateBalance(C):
    signal_sd: float
    observation_sd: float
    sd_floor: float


class PrestigeBalance(C):
    publish_author_multiplier: float
    publish_university_multiplier: float
    teacher_share_student: float  # share of a current student's publication prestige that goes to the advisor
    teacher_share_alumnus: float  # ...and of a former student's (after the doctorate)
    teacher_share_decay: float  # each further generation up the lineage gets this fraction of the one below
    teacher_share_depth: int  # how many generations up the credit travels
    lineage_weights: list[float]  # score weights by depth: own, students, grandstudents, ...; the last repeats
    individual_decay: float
    university_decay: float


class ActionsBalance(C):
    lecture_prestige_per_month: float
    lecture_university_prestige_per_month: float
    lecture_fee_inspiration_factor: float  # fee multiplier per point of Inspiration
    lecture_fee_prestige_factor: float  # fee multiplier per point of university prestige
    fundraise_per_month: float  # marks, scaled by (Charm + Respectability) / 20
    cultivate_favor_per_month: float  # scaled by 0.5 + Charm / 20
    administration_influence_per_month: float  # scaled by 0.5 + Forbearance / 20
    mana_decay: float  # favor and influence, per term


class MoneyBalance(C):
    debt_work_penalty: float  # fraction of work-months lost while in debt (worry)


class ProblemsBalance(C):
    open_min_per_discipline: int  # keep at least this many attemptable problems per discipline
    minor_difficulty_min: float
    minor_difficulty_max: float
    minor_importance_median: float
    minor_importance_sd: float  # lognormal
    minor_max_requires: int
    estimate_noise_sd: float  # noise on a problem's visible importance estimate
    rumor_noise_sd: float  # noise on what the player hears about others' progress
    choice_options: int  # problems offered in the choose-a-problem dialog


class NpcBalance(C):
    perfectionist_hold_min: int
    perfectionist_hold_max: int
    retirement_age: int
    retirement_chance: float  # per year once past retirement_age
    replacement_age_min: int
    replacement_age_max: int


class StudentsBalance(C):
    pool_min: int
    pool_max: int
    pool_prestige_divisor: float  # pool size ~ pool_min + prestige / divisor (+ noise)
    age_min: int
    age_max: int
    stat_offsets: dict[str, float]  # young people haven't read or trained yet
    letter_sd: float
    letter_inflation_chance: float  # a colleague who wants to get rid of the student
    letter_inflation: float
    self_funded_income: float  # private income at or above this needs no stipend
    initial_affinity_min: float
    initial_affinity_max: float
    min_terms: int  # earliest graduation, with at least one published finding
    max_terms: int  # without a finding by then, the student gives up
    capacity: dict[Position, int]  # max students by position (missing = cannot advise)
    npc_yearly_chance: float  # chance an NPC professor takes a student in a given year
    npc_max_students: int  # NPCs stop recruiting at this many current students
    npc_school_max_students: int = 5  # M10: eminent NPC professors build schools
    npc_school_top_share: float = 0.15  # "eminent": prestige in the top share of the field's professors
    school_name_members: int = 15  # an NPC school gets a name in the log from this many doctors
    school_name_direct: int = 6  # of them, the founder's own doctoral students
    npc_gregarious_bonus: float
    npc_solitary_penalty: float


class AdvisingBalance(C):
    rigor_per_month: float
    breadth_per_month: float
    charm_per_month: float
    teach_gap_scale: float  # gains scale with (advisor - student) / this, clipped to 0..1
    affinity_per_month: float
    generous_bonus: float
    possessive_penalty: float
    ideology_mismatch_penalty: float
    neglect_threshold: float  # months per term below which a student feels neglected
    neglect_penalty: float
    affinity_max: float


class SuccessionBalance(C):
    heir_affinity: float
    lost_student_affinity: float
    lost_student_decay: float  # loyalty counts this much less per generation below the nearest played character
    heir_min_age: int
    retire_min_age: int


class CareersBalance(C):
    pd_attrition_after_years: int
    pd_attrition_chance: float  # per year, after that
    relationship_inheritance: float  # share of the advisor's friendships a graduate inherits


class InstitutionsBalance(C):
    chair_growth_base: float  # yearly chance of a new chair per university and discipline, before the factors
    reputation_exponent: float  # how much a discipline's public reputation drives new chairs
    prestige_exponent: float  # ...and the university's standing in the discipline
    funding_exponent: float  # ...and the university's funding
    max_chairs_per_discipline: int
    reference_disciplines: float = 99.0  # D6: growth x min(1, this / active disciplines)
    reputation_decay: float  # yearly decay of a discipline's public reputation
    reputation_smoothing: float  # added to each discipline's reputation when comparing them


class RelationshipsBalance(C):
    same_ideology_drift: float  # per year, colleagues at the same university
    opposed_ideology_drift: float
    familiarity_drift: float  # other colleagues at the same university
    distance_decay: float  # yearly decay toward zero for friends at different universities...
    correspondence_retention: float  # ...reduced by up to this much with a month of letters per term
    cultivate_friendship_per_month: float  # spread over a few colleagues, x Charm/10
    cultivate_contacts: int
    correspond_friendship_per_month: float  # with scholars in your field elsewhere, x Charm/10
    correspond_contacts: int
    friend_threshold: float
    rival_threshold: float
    rival_research_bonus: float  # per active rival in the same program
    rival_research_cap: float
    friend_research_bonus: float  # per friend in the same program
    friend_research_cap: float
    prune_below: float  # drop near-neutral relationships at year end


class EquipmentBalance(C):
    """04 "Equipment and institutes"."""

    university_share: float  # of a university's yearly funding put into its apparatus fund
    min_multiplier: float  # floor on research speed from apparatus (below the period norm, or no university)
    fund_cap_years: float  # the fund holds at most this many years' share
    max_purchases_per_year: int
    wanted_bonus: float  # a university prefers apparatus some open problem needs
    unpaid_decay_chance: float  # yearly, when upkeep can't be paid: one level lost
    institute_base_chance: float  # yearly, per university and discipline, x generosity x relative standing
    petition_prestige: float  # spent on a petition for an institute
    petition_difficulty: float  # chance = generosity x sigmoid((Respectability + weights - difficulty) / 2)
    petition_favor_weight: float
    petition_influence_weight: float


class CollaborationBalance(C):
    """04 "Collaboration"."""

    hands_experimental: float  # a student on the advisor's problem: x (0.5 + Rigor/20)
    hands_theoretical: float
    colleague_efficiency: float
    remote_efficiency: float  # partners at different universities
    invite_friendship_min: float
    accept_base: float  # + friendship/100, + same field, +/- Gregarious/Solitary, - deep in own work
    accept_same_field: float
    generous_lead_factor: float  # the lead keeps this share of their own contribution
    self_serving_gain: float  # the lead takes this share of the others' contribution
    generous_friendship: float
    generous_affinity: float
    self_serving_friendship: float
    self_serving_affinity: float
    grudge_friendship: float  # extra, from a Vain or Ambitious collaborator
    npc_team_friendship: float
    npc_team_chance: float  # yearly, per eligible pair of NPC friends in the same program
    npc_hands_chance: float  # yearly, per student of an NPC professor in an experimental field
    npc_invite_player_chance: float  # yearly, if some friend in the player's field could ask
    decline_friendship: float  # lost by declining an invitation


class AwarenessBalance(C):
    """04 "Finding problems": who knows which problems."""

    read_rate: float  # per reading month, x skill x field
    insight_weight: float
    erudition_weight: float
    importance_reference: float  # Insight's pull scales with true importance / this
    off_field: float  # x the Breadth multiplier, outside your own discipline
    program_bonus: float  # in a program you've published in
    teach_per_month: float  # problems an advisor passes on per advising month
    seminar_share: float  # per year, per problem a colleague in your field at your university knows
    seminar_current_share: float  # ...if they're working on it
    friend_share: float
    friend_current_share: float
    initial_known_scholar: float  # an established scholar knows this share of their field's open problems


class CorrespondenceBalance(C):
    base_hear_chance: float  # per term, per rival on a problem you work on
    hear_per_month: float  # added per month of correspondence
    friend_hear_bonus: float
    noise_reduction_per_month: float  # rumor noise / sqrt(1 + this x months)
    rival_noise_multiplier: float  # rivals write less, or mislead


class AppointmentsBalance(C):
    min_fit: float  # a candidate from another field needs at least this fit (04 "Disciplines are porous")
    max_outside_candidates: int
    max_candidate_age: int
    faculty_friendship_weight: float  # per point of friendship, per faculty member
    recommendation_weight: float  # per point of friendship between the faculty and the candidate's advisors
    respectability_weight: float
    score_noise: float
    lobby_favor_weight: float
    lobby_influence_weight: float
    lobby_prestige_share: float  # share of your prestige spent when you back someone with your name
    lobby_prestige_weight: float
    npc_lobby_share: float  # share of an NPC advisor's favor spent on their student's behalf
    poach_prestige_ratio: float  # a sitting professor is a candidate if the new place is this much stronger
    npc_accept_call_chance: float
    reason_call_accept: float = 0.35  # a post that is no step up, taken only for a reason (a rival, a campaign)
    rival_move_floor: float = 0.6  # a rival drives one only to a department at least this strong, against one's own
    decline_call_prestige: float  # prestige for turning down a call (the home university matches it)
    decline_call_influence: float
    move_prestige_share: float  # share of the old university's discipline prestige a famous leaver takes along
    move_prestige_cap: float  # x the mover's prestige
    students_follow_affinity: float
    extraordinarius_share: float  # of new chairs from growth (catch-up chairs are full chairs)
    catchup_base: float  # yearly chance scale for a ministry's catch-up chair
    catchup_threshold: float  # a polity catches up when its best university is below this share of the leader
    funding_growth: float  # yearly, plus...
    funding_prestige_growth: float  # extra yearly growth per 100 points of average discipline prestige
    prompt_adjacency: float  # a vacancy at the player's university asks them if its field is at least this close
    prompt_friendship: float  # ...and any vacancy does if a candidate is at least this friendly
    prompt_rivalry: float  # ...or at most this
    prompt_top_candidates: int  # ...and only if that candidate is among this many best placed
    prompt_contribution: float = 5.0  # a field counts as one's own past this much work in it (importance x credit)


class EventsBalance(C):
    max_random_per_term: int  # player-facing random events per term (scheduled and hook events aren't capped)
    investment_per_month_advised: float  # shattering targets: weight per month the player advised them
    investment_chosen: float  # x if the player chose them as a student
    investment_played: float  # x if the player has played them
    investment_friend: float  # per 40 points of friendship with the player
    investment_lineage: float  # base weight for any lineage member
    looked_away_seconds: float  # the UI records a shattering screen dismissed faster than this


class IdeologyBalance(C):
    romantic_drift_per_month: float  # student's axis moves toward the advisor's, per month advised
    adopt_per_month: float  # chance per month advised that a loyal student takes the advisor's ideology
    adopt_min_affinity: float
    reaction_per_month: float  # chance per month that an estranged student turns to an opposed ideology
    reaction_max_affinity: float
    romantic_importance: float  # finding importance x (1 + this x axis)
    romantic_rigor: float  # effective Rigor - this x axis when a finding is made


class ExclusionBalance(C):
    female_candidate_chance: dict[int, float]  # by year, interpolated
    ministry_imposition_chance: float  # per vacancy, x the polity's activism (x2 in the Althoff era)
    ministry_favored_ideology_bonus: float
    conversion_affinity_cost: float  # with family: friendship with Jewish colleagues


class ParadigmBalance(C):
    # strain (hidden): open anomalies, anomalies solved the wrong way, refutations
    anomaly_open: float  # an anomaly open and unexplained
    anomaly_per_year: float  # ... growing with the years it stays open
    anomaly_open_cap: float
    anomaly_deepened: float  # an anomaly solved, and the solution doesn't fit
    refutation_weight: float  # per refuted finding in the paradigm's programs, within the window
    refutation_cap: float
    refutation_window_years: int
    estimate_noise: float  # sd of the player's reading of the strain, before Insight and Rigor
    # each run's temper of a field (hidden): variance in when and whether shifts come
    threshold_sd: float  # the challenger's threshold x lognormal(sd)
    conservatism_sd: float  # normal(0, sd) off every chair's stance score
    hinge_difficulty_sd: float  # the hinge problem's difficulty x lognormal(sd)
    # the new foundation
    crank_confidence: float  # log-odds off a hinge result published before the strain is there
    crank_respectability: float
    crank_stigma: float  # off every chair's stance score, fading as the strain catches up
    # the adoption campaign: each chair's yearly score; >= convert converts, <= resist resists
    stance_base: float
    evidence_weight: float  # x ln(1 + sound published findings in the new paradigm's programs)
    strain_weight: float  # x the old paradigm's strain: crisis opens minds
    stake_weight: float  # x own credit in the old paradigm's programs (capped)
    stake_cap: float
    own_new_weight: float  # x own credit in the new paradigm's programs
    age_weight: float  # per year over 40
    teacher_pull: float  # toward the advisor's stance (or the advisor's own stake)
    friend_pull: float  # x friendship with the founder / 100
    trait_pull: float  # Courageous +, Cautious -
    stance_noise: float
    convert_threshold: float
    resist_threshold: float
    adoption_share: float  # of the field's ordinarii converted
    # payoffs and the scramble
    founder_prestige: float
    convert_prestige: float  # x (1 - share converted when they converted): early pays
    resist_prestige: float  # lost by chairs still resisting at adoption
    hinge_importance_bonus: float  # the founding result's importance, on adoption
    importance_fall: float  # open problems of a superseded paradigm keep this share of their importance
    erudition_discount: float  # for unconverted specialists over erudition_age
    erudition_age: int
    # the dynasty on top: your student on the new foundation
    back_progress: float  # share of the hinge's difficulty added when you back them
    back_friendship: float
    block_friendship: float  # (negative)
    block_defy_chance: float  # they go on anyway (doubled if Courageous)


class OfficesBalance(C):
    """Journals, academies, prize questions and the Nobel (03, 08 M8)."""

    accept_base: float  # log-odds that an editor takes an ordinary paper at a journal of reputation 50
    accept_importance: float  # x ln(importance estimate / importance_ref)
    importance_ref: float  # a typical minor result
    accept_reputation: float  # x (reputation - 50) / 50, off: good journals are choosy
    accept_prestige: float  # x ln(1 + lead author's prestige / 100)
    accept_friendship: float  # x the editor's friendship with the lead author / 100
    accept_paradigm: float  # work for a challenger: + if the editor converted, - if they resist
    accept_crank: float  # off a founding result that comes too early
    delay_chance: float  # an NPC editor sits on a paper a term (doubled for rivals)
    venue_prestige_base: float  # prestige x (base + span x reputation / 100)
    venue_prestige_span: float
    venue_confidence: float  # log-odds x (reputation - 50) / 50
    private_prestige: float  # turned down everywhere: printed privately
    private_confidence: float
    evidence_private: float  # weight of privately printed work as paradigm evidence (journals: 0.5 + rep/100)
    reputation_gain: float  # per printed finding: x min(3, importance / ref) x (1 - rep / 100)
    reputation_refuted: float  # per printed finding refuted
    reputation_vindicated: float  # a paper it turned down proves important
    vindicated_built_on: int  # ... built on this many times, or founding an adopted paradigm
    vindicated_importance: float  # ... and a significant result (importance estimate)
    reputation_base: float  # yearly drift toward this
    reputation_drift: float
    editor_forbearance: float  # yearly reputation x (editor's Forbearance - 10): a bad-tempered editor damages it
    editor_months: float  # per term, an obligation like teaching
    editor_retire_age: int
    editor_offer_rank: int  # the player is offered the chair if among this many best-placed candidates
    editor_hear_bonus: float  # the editor hears more of who is working on what in the journal's fields
    desk_max: int  # notable submissions surfacing per term; the rest are handled routinely
    desk_depth: int  # the lineage members whose papers count as notable (students, grand-students)
    revise_catch: float  # chance per point of the editor's Rigor that a referee catches an unsound result
    revise_progress: float  # a caught paper goes back to its author at this share of the work
    revise_confidence: float  # a refereed paper is believed a little more
    sit_terms: int
    sit_noticed: float  # per term sat on: colleagues notice
    sit_respectability: float
    reject_friendship: float
    sit_friendship: float  # when noticed
    revise_friendship: float
    academy_months: float  # per term, for a member
    member_prestige: float
    member_respectability: float
    election_respectability: float  # standing = prestige + this x Respectability ...
    election_friendship: float  # ... + this x the members' friendship with the candidate
    election_local: float  # ... + this for someone at the academy's university
    election_noise: float  # x lognormal
    election_slate: int
    player_vote: float  # the player's vote, in standing
    favoritism_margin: float  # posterity's measure of the passed-over candidate exceeds the chosen one's by this
    favoritism_noticed: float
    favoritism_respectability: float
    prize_interval: int  # years between questions, per academy
    prize_years: int  # deadline
    prize_prestige: float
    prize_pull: float  # NPCs weight a prize question this much more
    prize_entry: float  # share of the work that makes an entry at the deadline
    accessit: float  # an essay prize (no solution) pays this share
    nobel_start: int
    nobel_disciplines: list[str]
    nobel_prestige: float
    nobel_money: float
    nobel_respectability: float
    nobel_nominees: int  # the player chooses among this many
    nobel_nomination_weight: float  # weight x (1 + this x nominations)
    nobel_noise: float
    nobel_passed_over: float  # posterity's measure exceeds the laureate's by this: "passed over"


class SchoolsBalance(C):
    """12, D4: schools, cadets and extinction."""

    cohesion_per_member: float = 0.025  # off cohesion per living member beyond the free ones
    cohesion_free_members: int = 6
    cohesion_per_generation: float = 0.2  # off per mean generation from the head beyond the first
    pressure_per_coldness: float = 40.0  # split pressure: coldness toward one's teacher / this
    pressure_ideology: float = 0.3
    pressure_paradigm: float = 0.8
    pressure_program: float = 0.3
    pressure_cohesion: float = 0.8  # x (1 - cohesion)
    pressure_inspiration: float = 0.2  # the high-Inspiration, undeferential
    split_threshold: float = 1.4
    split_chance: float = 0.12  # a year, once over the threshold
    drift_chance: float = 0.2  # a year: doctors outside the universities, drifted, leave the school
    apostate_chance: float = 0.3  # a hostile cadet who is Combative or very inspired renounces in public
    apostate_friendship: float = -30.0
    oedipal_doubt: float = 0.6  # a hostile cadet's doubt about the parent's core results
    extinct_years: int = 15
    notable_members: int = 8  # extinctions logged for schools this big (or named)
    revival_chance: float = 0.01  # a year, per extinct school
    revival_importance: float = 8.0


class AdvisingStyle(C):
    """12, D5.1: content/advising.yaml."""

    name: str
    description: str = ""
    affinity: float = 1.0
    training: float = 1.0
    inspiration: float = 0.0
    money: float = 0.0
    recommendation: float = 1.0
    labor_share: float = 0.0
    labor_efficiency: float = 0.0
    affinity_per_term: float = 0.0
    likes: list[str] = []
    dislikes: list[str] = []


class DyadSettings(C):
    chance_per_term: float = 0.1
    cooldown_terms: int = 5
    max_per_term: int = 1
    method_gap: float = 5.0
    outgrown_insight: float = 3.0


class BondSettings(C):
    chance_per_term: float = 0.15
    cooldown_terms: int = 6
    min_friendship: float = 35.0
    max_friendship: float = -35.0


class ContactSettings(C):
    repeat_factor: float = 0.6
    hold_terms: int = 3
    hold_decay: float = 0.3


class CollectionSettings(C):
    """12, D6.2: natural history collections (fields.yaml)."""

    kind: str = "collection"  # the equipment kind
    disciplines: list[str] = ["natural_history"]
    care_per_naturalist: float = 0.15  # a year, per natural historian with a post at the university
    per_find: float = 0.3  # what an expedition's find ships home
    per_windfall: float = 0.5
    gift_chance: float = 0.02  # a year, per university with naturalists
    fire_chance: float = 0.004  # a year, per university with a collection: half of it is lost
    neglect: float = 0.25  # a year, with no naturalist to care for it
    sigma_per_level: float = 0.08  # re-examining the specimen: reading noise / (1 + this x level)


class ReceptionSettings(C):
    """12, D6.3: philosophical systems and their reception cycles."""

    disciplines: list[str] = ["philosophy"]
    start: float = 0.4
    rate: float = 0.25  # a year, toward the target
    noise: float = 0.04
    w_fit: float = 0.35  # the currents
    w_chairs: float = 0.4  # chair control
    w_disciples: float = 0.25
    chair_scale: float = 4.0  # a quarter of the chairs counts as full control
    ministry_favor: float = 0.1
    coherence_base: float = 0.1  # the weight of hidden coherence at first ...
    coherence_years: float = 60.0  # ... growing a year by 1/this ...
    coherence_max: float = 0.7  # ... up to this
    prestige: float = 0.6  # a year: x (reception - neutral) x importance x credit
    neutral: float = 0.4


class CommissionDef(C):
    id: str
    name: str
    years: tuple[int, int]
    polities: list[str] | None = None  # None: any
    disciplines: list[str] = ["political_economy"]
    seats: int = 2  # at most this many sitting at once
    money: float = 1000.0  # marks a year
    prestige: float = 3.0  # a year
    term_years: int = 4
    currents: dict[str, float] = Field(default_factory=dict)  # a seat is a public stand (current -> -1..+1)


class CommissionSettings(C):
    """12, D6.4: ministerial commissions and advisory posts for political economists."""

    offer_chance: float = 0.15  # a year, per open seat, to the most eminent eligible
    min_prestige: float = 25.0
    share: float = 0.2  # of research months, taken off the top
    npc_accept: float = 0.7
    commissions: list[CommissionDef] = []


class TechnicalSettings(C):
    """12, D6.5: the Technische Hochschulen and their status gap."""

    doctorates_from: int = 1899  # no doctoral students before this year
    call_factor: float = 0.7  # a TH professor in a call to a university, before then
    prestige_factor: float = 0.85  # what a TH professor's publications bring, before then


class CampaignTargets(C):
    """12, D7.1: who a campaign is after. Exposure adds up; religion and origin, if given, are gates."""

    base: float = 0.0
    religion: list[str] = []
    origin: list[str] = []
    ideology: dict[str, float] = Field(default_factory=dict)
    lean: dict[str, float] = Field(default_factory=dict)  # current -> w; w > 0: the first pole exposes, w < 0: the second
    public: dict[str, float] = Field(default_factory=dict)  # faction -> w, x standing with it (0..1)
    traits: dict[str, float] = Field(default_factory=dict)
    marks: dict[str, float] = Field(default_factory=dict)  # visible acts (sided_liberal_1848)
    programs: list[str] = []  # working in these programs (socialists of the chair)
    program_weight: float = 0.0


class CampaignPhase(C):
    id: str
    years: tuple[int, int]
    intensity: float = 1.0
    measure: Literal["warning_only", "oath", "dismissal"] = "warning_only"
    positions: list[str] | None = None  # only these positions (the Arons law: Privatdozenten); None: all posts
    text: str = ""  # news when the phase begins


class CampaignDef(C):
    id: str
    name: str
    years: tuple[int, int]
    polities: list[str] | None = None  # None: everywhere
    currents: dict[str, float] = Field(default_factory=dict)  # current -> heat added a year, x intensity
    targets: CampaignTargets = CampaignTargets()
    phases: list[CampaignPhase]
    exits: list[str] = []  # refuge universities, in order of preference
    events: list[str] = []  # events written for it elsewhere (the Göttingen Seven), for reference
    radicalize: dict[str, Any] = Field(default_factory=dict)  # {to: ideology, chance}: the pursued harden
    dismissal_note: str = ""


class CampaignSettings(C):
    step_rate: float = 0.12  # yearly chance of a step up the ladder, x exposure x intensity
    escalation: float = 2.5  # x for the next steps once someone is in the file
    stature_weight: float = 0.5  # the prominent are watched: exposure x (1 + w x prestige/200)
    investigation_stress: float = 15.0
    npc_comply: float = 0.7  # an NPC takes the oath
    spared: float = 0.5  # an NPC facing dismissal is protected by the faculty
    npc_leave: float = 0.35  # an NPC who would be dismissed leaves for a refuge instead
    max_asks_per_year: int = 2  # the player hears of at most this many pursued friends a year
    refuge_prestige_loss: float = 0.15
    refuge_stress: float = 12.0
    cross_border_accept: float = 0.6  # x the chance an NPC accepts a call into another bloc
    cross_border_standing: float = 4.0  # off a candidate's standing with a faculty in another bloc


class CampaignsDef(C):
    settings: CampaignSettings = CampaignSettings()
    campaigns: list[CampaignDef] = []


class FieldsDef(C):
    collections: CollectionSettings = CollectionSettings()
    reception: ReceptionSettings = ReceptionSettings()
    commissions: CommissionSettings = CommissionSettings()
    technical: TechnicalSettings = TechnicalSettings()
    contest: dict[str, float] = Field(default_factory=dict)  # discipline -> scrutiny multiplier (policy-relevant work)


class AdvisingDef(C):
    styles: dict[str, AdvisingStyle] = {"balanced": AdvisingStyle(name="Balanced")}
    dyad: DyadSettings = DyadSettings()
    bond: BondSettings = BondSettings()
    contact: ContactSettings = ContactSettings()


class Balance(C):
    stats: StatGenBalance
    schools: SchoolsBalance = SchoolsBalance()
    aging: AgingBalance
    mortality: MortalityBalance
    budget: BudgetBalance
    research: ResearchBalance
    testing: TestingBalance
    estimates: EstimateBalance
    prestige: PrestigeBalance
    actions: ActionsBalance
    money: MoneyBalance
    problems: ProblemsBalance
    npc: NpcBalance
    students: StudentsBalance
    advising: AdvisingBalance
    succession: SuccessionBalance
    careers: CareersBalance
    institutions: InstitutionsBalance
    relationships: RelationshipsBalance
    correspondence: CorrespondenceBalance
    awareness: AwarenessBalance
    equipment: EquipmentBalance
    collaboration: CollaborationBalance
    paradigms: ParadigmBalance
    offices: OfficesBalance
    appointments: AppointmentsBalance
    events: EventsBalance
    ideology: IdeologyBalance
    exclusion: ExclusionBalance
    default_allocation: dict[ActionType, float]
    student_allocation: dict[ActionType, float]


# --- economy ---------------------------------------------------------------


class FamilyNeed(C):
    start_age: int
    full_age: int
    amount: float


class Economy(C):
    currency: str
    household_need: dict[Position, float]  # marks per year
    family_need: FamilyNeed
    salary: dict[Position, float]  # marks per year
    lecture_fee_per_month: float
    student_stipend: float  # marks per year for a student without means


# --- world content -----------------------------------------------------------


class StatWeights(C):
    insight: float
    erudition: float
    rigor: float


class EmergenceTrigger(C):
    """What makes a discipline emerge inside its window (10, M11.1); with neither, it emerges at the window's start."""

    findings: int = 0  # published findings in its programs (problems tagged with other disciplines, before it exists)
    program: str | None = None  # or: this program reaches `milestones` milestones
    milestones: int = 1


class Emergence(C):
    window: tuple[int, int]  # can't emerge before the first year; does at the last regardless
    parents: list[str]  # whose members can move into it
    trigger: EmergenceTrigger = EmergenceTrigger()
    first_chair: str | None = None  # where the first chair is funded (else the strongest university in the parents)
    chairs_per_decade: float = 3.0  # chairs ministries fund in it afterwards, at the strongest universities without one
    max_universities: int = 8  # after this many have a chair, it grows like any discipline
    migrate_share: float = 0.25  # share of one's published work in its programs that moves one into it
    chronicle: str = ""  # the line in the chronicle


class Discipline(C):
    id: str
    name: str
    stat_weights: StatWeights
    experimental: bool
    # How close another discipline is (0..1), by year; linear between points, flat outside them.
    # Symmetric: give each pair once. Unlisted pairs use Content.DEFAULT_ADJACENCY (04 "Disciplines are porous").
    adjacency: dict[str, list[tuple[int, float]]] = Field(default_factory=dict)
    emerges: Emergence | None = None  # None: present from the start


FINDING_TYPES = ("result", "method", "instrument", "corpus", "system")  # system: D6.3


FIELDWORK_KINDS = ("archive", "dig", "expedition", "observation")


class FieldworkSpec(C):
    """A problem that can only be worked on in the field (10, M11.3)."""

    kind: Literal["archive", "dig", "expedition", "observation"]
    terms: int  # how long the character is away
    place: str  # fieldwork.yaml places
    cost: float = 0.0  # marks, paid when setting out


class ProblemDef(C):
    id: str
    name: str
    difficulty: float
    importance: float
    requires: list[str] = Field(default_factory=list)
    earliest_year: int | None = None
    type: str = "result"
    discipline: str | None = None
    is_anomaly: bool = False
    min_equipment: dict[str, int] = Field(default_factory=dict)  # kind -> level needed at your university
    fieldwork: FieldworkSpec | None = None


class EquipmentKind(C):
    """04 "Equipment and institutes": apparatus (or a library) that serves particular programs."""

    id: str
    name: str
    description: str = ""
    disciplines: list[str]  # whose professors buy it and pay its upkeep
    programs: list[str]  # research on these programs' problems is multiplied by 1 + per_level x level
    per_level: float
    cost: float  # marks for the first level
    cost_growth: float  # the next level costs cost x cost_growth ^ level
    upkeep: float  # marks per level per year
    max_level: int
    earliest_year: int | None = None


class InstituteDef(C):
    discipline: str
    name: str
    grants: dict[str, int]  # equipment kind -> levels
    budget: float  # marks a year toward the upkeep of the discipline's equipment
    assistants: int  # salaried posts for doctors waiting for a chair
    earliest_year: int


class MilestoneDef(C):
    n_findings: int
    reward: float


class ProgramDef(C):
    id: str
    name: str
    discipline_ids: list[str]
    paradigm_id: str
    milestones: list[MilestoneDef] = Field(default_factory=list)
    minor_topics: list[str]
    problems: list[ProblemDef]
    minor_from: int | None = None  # no minor problems before this year (a field that doesn't exist yet, M11)
    currents: list[str] = []  # D1.3: what the program's work speaks to (its importance rises when they run hot)

    def discipline_of(self, p: ProblemDef) -> str:
        return p.discipline or self.discipline_ids[0]


class ParadigmDef(C):
    """A paradigm (04 "Paradigm shifts"). Challengers name the paradigm they'd replace and their hinge problem."""

    id: str
    name: str
    disciplines: list[str]
    anomalies: dict[str, Literal["relieves", "deepens"]] = Field(default_factory=dict)
    challenges: str | None = None
    hinge: str | None = None
    threshold: float = 2.0
    devalues: dict[str, int] = Field(default_factory=dict)  # equipment kind -> levels lost on adoption


class JournalDef(C):
    """A journal (03 "Journals"): its editor is a character the engine appoints."""

    id: str
    name: str
    disciplines: list[str]
    founded: int
    reputation: float  # starting value, 0..100


class InteractionDef(C):
    """A targeted interaction (10, M9.2). Its mechanics are in engine/systems/interactions.py; numbers here."""

    id: str
    name: str
    description: str = ""
    pool: Literal["correspond", "cultivate", "advise", "administration"]
    cost: float
    cost_same_university: float | None = None
    tier: Literal["touch", "engage", "invest"] | None = None  # D5.2; None: from the cost
    vacation_only: bool = False  # away from your own university, only in the vacation term
    gate: dict[str, Any] = Field(default_factory=dict)
    follow_up: dict[str, Any] | None = None  # {event: id, chance: p}
    numbers: dict[str, Any] = Field(default_factory=dict)  # everything else in the entry

    def n(self, key: str, default: float = 0.0) -> Any:
        return self.numbers.get(key, default)

    @property
    def tier_name(self) -> str:
        return self.tier or ("touch" if self.cost <= 0.15 else "engage" if self.cost < 1.0 else "invest")


class CareerDef(C):
    """A life outside the chair (10, M10.4): content/careers.yaml."""

    id: str
    name: str
    years: tuple[int, int]
    disciplines: list[str] | None = None
    income: float
    obligation: float  # work-months per term, off the top like teaching
    research: float = 1.0
    by_discipline: dict[str, float] = Field(default_factory=dict)
    prestige: float = 1.0
    respectability: float = 0.0
    favor: float = 0.0
    influence: float = 0.0
    students: int = 0
    students_min_prestige: float = 0.0
    needs_means: float = 0.0
    women: bool = False  # open to women while the universities are closed to them
    women_only: bool = False
    confession: list[str] | None = None
    weight: float = 1.0

    def research_factor(self, discipline_id: str) -> float:
        return self.by_discipline.get(discipline_id, self.research)


class OccupationDef(C):
    """A living outside the universities that isn't a research career (careers.yaml ``occupations``)."""

    name: str
    years: tuple[int, int] = (1810, 1933)
    disciplines: list[str] | None = None
    weight: float = 1.0
    women: bool = True  # open to women
    doctors: bool = False  # only for those with a doctorate (e.g. dismissed professors)


class Careers(C):
    careers: dict[str, CareerDef] = {}
    occupations: list[OccupationDef] = []
    leaving: dict[str, float] = {}
    call_back_prestige: float = 60.0
    contracts: dict[str, Any] = {}


class Interactions(C):
    interactions: dict[str, InteractionDef] = {}
    npc: dict[str, float] = {}


class StressDef(C):
    """Stress (10, M9.3): content/stress.yaml."""

    levels: list[float]
    work_multiplier: list[float]
    vulnerability: dict[str, float]
    temperament: dict[str, dict[str, Any]]
    choices: dict[str, dict[str, float]]
    choice_names: dict[str, str] = {}  # for hover text: "rush a publication"
    against_conviction: float
    circumstance: dict[str, Any]
    recovery: dict[str, float]
    coping: dict[str, Any]
    episode: dict[str, Any]
    defining_flip_chance: float
    allocation_flip_years: int
    allocation_flip_chance: float
    words: list[str]
    npc_aversion_per_stress: float


class CurrentShock(C):
    year: int
    size: float
    name: str = ""


class CurrentDef(C):
    """A live debate (12, D1.1): content/currents.yaml."""

    id: str
    name: str
    poles: tuple[str, str]  # the first pole is +1
    tags: list[str] = []
    position: dict[str, Any] = Field(default_factory=dict)  # ideology/religion/origin/background/discipline/traits: {id: w}; romantic: w
    factions: dict[str, float] = Field(default_factory=dict)  # faction -> feeling about the first pole
    keyframes: dict[int, float]
    shocks: list[CurrentShock] = []


class FactionDef(C):
    id: str
    name: str
    ideologies: list[str] = []  # who counts as one of them (and the ministries that favor them)


class CurrentSettings(C):
    shock_decay: float = 0.7
    heat_decay: float = 0.6
    hot: float = 60.0
    event_weight_cold: float = 0.5
    event_weight_hot: float = 1.5
    importance_cold: float = 0.85
    importance_hot: float = 1.35
    friction: float = 2.0
    friction_min_temperature: float = 40.0
    friend_shelter: float = 0.5
    drift_per_stand: float = 0.08
    drift_decay: float = 0.95
    stance_stress: float = 12.0
    stance_stress_min_position: float = 0.3
    rep_per_stand: float = 12.0
    rep_per_publication: float = 0.6
    rep_publication_min_position: float = 0.25
    rep_publication_min_prestige: float = 15.0
    declaration_chance: float = 0.35  # a year, for each hot current: a public declaration to sign (hook hot_current)
    rep_decay: float = 0.92
    rep_eminent: float = 6.0  # a year, at full eminence, per unit of position x heat
    rep_eminent_min_prestige: float = 80.0
    rep_eminent_min_temperature: float = 30.0
    rep_cap: float = 100.0
    lecture_fee_per_rep: float = 0.0008
    lecture_fee_max: float = 0.25
    ministry_favor_per_rep: float = 0.005
    ministry_score_per_rep: float = 0.05
    faculty_vote_per_rep: float = 0.02


class FigurePlace(C):
    from_: int = Field(alias="from")
    to: int
    place: str
    near: list[str] = []  # university towns from which they could be met


class PatronSpec(C):
    from_: int = Field(alias="from")
    to: int | None = None  # else the figure's death
    disciplines: list[str]
    faction: str | None = None
    stance: dict[str, float] = Field(default_factory=dict)
    grant: float = 100.0  # marks a year at full strength


class FeedsOn(C):
    programs: list[str]
    factions: dict[str, float]
    years: tuple[int, int]


class FigureDef(C):
    """A real person as a landmark (12, D2.1), not a simulated character."""

    id: str
    name: str
    kind: Literal["writer", "composer", "painter", "statesman", "patron", "salonniere"]
    years: tuple[int, int]  # birth, death
    places: list[FigurePlace] = []
    taste: float = 0.0
    currents: list[str] = []
    patron: PatronSpec | None = None
    feeds_on: FeedsOn | None = None

    def place_in(self, year: int) -> FigurePlace | None:
        if not self.years[0] <= year <= self.years[1]:
            return None
        for p in self.places:
            if p.from_ <= year <= p.to:
                return p
        return None


class CircleDef(C):
    """Where cultivation months go (12, D2.2): a salon, a concert society, a learned society ..."""

    id: str
    name: str
    kind: Literal["salon", "musikverein", "learned_society", "stammtisch", "corporation", "academy"]
    description: str = ""
    from_: int | None = Field(default=None, alias="from")
    disciplines: list[str] = []  # learned societies: whom they gather (from every university)
    taste: float = 0.0  # Rationalist -1 .. Romantic +1: who feels at home there
    faction: str | None = None  # the public camp it moves
    stats: dict[str, float] = Field(default_factory=dict)  # charm / inspiration weights
    hosted: bool = False  # a hostess decides who meets whom (an NPC at each university town)
    max_age: int | None = None
    academicians: bool = False  # members of an academy only
    names: dict[str, str] = Field(default_factory=dict)  # university -> the local name


class ReplicationVerb(C):
    verb: str
    sigma: float


class DoubtSettings(C):
    """12, D3: every field is required; the numbers live in doubt.yaml."""

    notice_rate: float
    build_notice_months: float
    failed_build_months: float
    fabrication_factor: float
    false_flag_rate: float
    false_flag_slope: float
    scrutiny_rival: float
    scrutiny_friend: float
    scrutiny_school: float
    scrutiny_paradigm: float
    reading_findings: int
    npc_notice_chance: float
    difficulty_sigma: float
    deference: float
    friendship_bias: float
    hostility_bias: float
    paradigm_bias: float
    overconfident_gap: float
    attack_flag_min: float
    sit_erudition: float
    omission_importance: float
    support_confidence: float
    support_prestige: float
    support_friendship: float
    rival_support_weight: float
    rival_support_friendship: float
    vouch_embarrassment: float
    letter_months: float
    hand_exposed: float
    persuade_base: float
    w_reading: float
    w_rigor: float
    w_charm: float
    w_standing: float
    w_allies: float
    w_defense: float
    alternative_bonus: float
    intensity_threshold: dict[str, float]
    intensity_confidence: dict[str, float]
    attack_prestige: dict[str, float]
    fail_prestige: dict[str, float]
    fail_stress: float
    circle_friendship: float
    punch_down: float
    anomaly_flag: float
    anomaly_failed_build: float
    anomaly_attack: float
    anomaly_decay: float
    anomaly_progress: float
    strain_weight: float
    strain_cap: float
    streit_terms: tuple[int, int]
    streit_prestige: float
    streit_side_friendship: float
    streit_stress: float
    patch_confidence: float
    priority_credit: float
    rehab_after_years: int
    rehab_chance: float
    rehab_penalty: float
    npc_replicate_flag: float
    npc_replicate_chance: float
    npc_routine_replication: float
    npc_support_reading: float
    npc_support_chance: float
    npc_attack_importance: float
    npc_attack_base: float
    npc_attack_prestige: float
    npc_attack_forbearance: float
    npc_grudge: float
    npc_low_rigor: float
    npc_ambition: float
    npc_letter_chance: float
    cascade_min: float
    cascade_chance: float
    cascade_max: int
    cascade_latent: float
    cascade_cooldown_years: int
    head_prestige: float
    defector_prestige: float
    reinterpretation_flags: int


class DoubtDef(C):
    flaws: dict[str, dict[str, float]]
    sensitivity: dict[str, dict[str, float]]
    verbs: dict[str, ReplicationVerb]
    settings: DoubtSettings

    def flaw_weights(self, discipline_id: str) -> dict[str, float]:
        return self.flaws.get(discipline_id, self.flaws["default"])

    def verb(self, discipline_id: str) -> ReplicationVerb:
        return self.verbs.get(discipline_id, self.verbs["default"])


class CultureSettings(C):
    stat_per_month: float = 0.01
    rep_per_month: float = 0.5
    friendship_per_month: float = 1.5
    encounter_per_month: float = 0.3
    encounter_max: float = 0.5
    encounter_gap_terms: int = 2
    host_friend_encounters: float = 2.0  # x the chance with the hostess as a friend
    host_friendship_per_month: float = 3.0
    patron_notice_chance: float = 0.3  # a year, when a patron has a reason to notice someone
    patron_notice_importance: float = 6.0  # a finding this important in the patron's fields is a reason
    patron_notice_max_age: int = 45
    patron_letters: float = 0.5  # correspondence months a term that keep a patron
    patron_gain: float = 8.0  # strength a term with letters
    patron_decay: float = 6.0  # strength lost a term
    patron_drop_rep: float = -30.0  # a protégé this distrusted by the patron's camp is dropped
    patron_favor: float = 2.0  # a year at full strength (introductions)
    patron_standing: float = 0.15  # x strength: weight in appointments within the patron's fields
    patron_fieldwork: float = 0.3  # share of fieldwork costs a full-strength patron pays
    patron_rep: float = 2.0  # a year at full strength, with the patron's faction
    patron_drift: float = 0.02  # a year at full strength: one's position drifts toward the patron's
    patron_npc_per_year: int = 1  # young NPCs each patron takes up a year


class EpigraphDef(C):
    """A line from Faust for a turning point (10, Phase 0.6): Goethe's German, our own plain gloss."""

    id: str  # the screen or moment
    german: str
    gloss: str
    speaker: str


class AcademyDef(C):
    """An academy (03 "Academies and prizes"): members elected by the members."""

    id: str
    name: str
    city: str
    university: str | None = None
    founded: int
    seats: int
    excludes_women: bool = True
    prize_money: float


class Polity(C):
    id: str
    name: str
    generosity: float = 1.0  # how much the state gives: funding growth and catch-up chairs
    ministry_activism: float = 1.0  # how often the ministry overrides a faculty's choice
    favored_ideologies: list[str] = []  # whom the ministry likes to appoint
    # D7.4: the German-speaking world beyond the German states.
    bloc: str = "german_states"  # a call across blocs (to Switzerland, Austria, Hungary) costs more to accept
    refuge: bool = False  # takes those a campaign has driven out (Switzerland)
    hires_foreigners: bool = False  # no standing penalty for candidates from another bloc (Zurich must hire them)
    chair_growth: float = 1.0  # x the chance of new chairs (growth and catch-up): small and background abroad


class UniversityDef(C):
    id: str
    name: str
    state: str
    prestige_by_discipline: dict[str, float]
    funding: float
    equipment: dict[str, int] = Field(default_factory=dict)  # kind -> level
    chairs: list[str]  # discipline ids, one entry per chair
    catchment_religion: dict[str, float]
    catchment_origin: dict[str, float]
    catchment_background: dict[str, float] = Field(default_factory=dict)  # multipliers
    founded: int | None = None  # M10: a university founded during the game (Bonn 1818, Strasbourg 1872)
    kind: Literal["university", "technische_hochschule"] = "university"  # D6.5
    later_names: dict[int, str] = Field(default_factory=dict)  # year -> new name (Landshut becomes Munich, 1826)
    languages: dict[int, str] = Field(default_factory=lambda: {0: "german"})  # D7.4: year -> language of instruction
    split_from: str | None = None  # D7.4: founded by dividing another university (Prague, 1882)
    takes_origin: list[str] = []  # ... and takes that university's scholars of these origins with it

    def language_in(self, year: int) -> str:
        lang = "german"
        for y in sorted(self.languages):
            if year >= y:
                lang = self.languages[y]
        return lang

    def name_in(self, year: int) -> str:
        name = self.name
        for y in sorted(self.later_names):
            if year >= y:
                name = self.later_names[y]
        return name


class Background(C):
    id: str
    name: str
    stat_mods: dict[str, float] = Field(default_factory=dict)
    romantic_drift: float = 0.0
    capital: float = 0.0
    private_income: float = 0.0  # marks per year
    weight: float = 1.0
    religions: list[str] | None = None  # restricts registered religion if set
    sexes: list[str] | None = None

    @model_validator(mode="after")
    def _check_stats(self) -> Background:
        bad = set(self.stat_mods) - set(STAT_NAMES)
        if bad:
            raise ValueError(f"background {self.id}: unknown stats {sorted(bad)}")
        return self


class Bigotry(C):
    """What a prejudice does (01 "Tone", 05 "Bigotry as a relationship mechanic")."""

    against: dict[str, list[str]]  # character filter, e.g. {origin: [german_jewish]}
    estimate_bias: float = 0.0  # added to what this character perceives of their Insight
    vote_penalty: float = 0.0  # against them, when this character sits on a faculty
    colleague_drift: float = 0.0  # yearly friendship change with them at the same university


class Trait(C):
    id: str
    name: str
    opposite: str | None = None
    rare: bool = False
    hidden_chance: float = 0.0  # chance the trait starts hidden
    description: str = ""
    independent_chance: float = 0.0  # rolled on its own, outside the 2-3 personality traits
    excluded_origins: list[str] = []
    bigotry: Bigotry | None = None
    acquired: bool = False  # never rolled at birth; only acquired in play (coping traits, 10 M9.3)
    effects: list[str] = []  # what it does, in a few words with a direction, for hover text


class RulePenalty(C):
    until: int  # last year this applies
    ordinarius: float = 0.0
    extraordinarius: float = 0.0


class Petition(C):
    label: str
    prestige: float
    stat: str
    difficulty: float


class ExclusionRule(C):
    """Who may not do what, where and until when. Content, not code (08 "Exclusion rules")."""

    id: str
    description: str
    who: dict[str, list[str]]  # character filter: sex, religion, origin
    blocks: Literal["enrollment", "posts", "none"] = "none"
    polities: list[str] | None = None  # D7: only in these states (Parität in Prussia); None: everywhere
    from_year: int = 0
    until: dict[str, int] = Field(default_factory=dict)  # polity id or "default" -> last year it applies
    penalties: list[RulePenalty] = []  # informal: subtracted from a candidate's standing, by period
    petition: Petition | None = None


EFFECT_TYPES = frozenset({
    "prestige", "favor", "influence", "money", "stat", "conviction", "romantic", "ideology", "affinity",
    "students_affinity", "friendship", "trait", "dismiss", "die", "leave_academia", "flag", "ledger", "log",
    "check", "chance", "set_polity", "convert", "appoint", "lobby", "change_advisor", "vindicate", "if_sound",
    "notice", "mark", "stress", "demand_months", "reassign_students",
    "fieldwork_progress", "end_fieldwork", "fieldwork_find",
    "heat", "public",  # D1: warm a current; move public reputation with factions
    "fodder", "patron",  # D2: questions from an encounter; a patron takes notice
    "chain",  # D5: the next step of an event chain
    "move", "campaign",  # D7: a move to another university (a refuge); a campaign's mark on a character
})


class EventTrigger(C):
    years: tuple[int, int] | None = None  # inclusive window
    terms: list[str] | None = None  # winter, summer, vacation
    chance: float = 1.0  # per eligible term
    once: bool = True
    once_per_target: bool = False  # once per target character instead of once per game
    cooldown_years: int = 0
    hook: str | None = None  # fired by a system: near_tie, refutation, death, ministry_imposes, vacancy_candidate
    data_in: dict[str, list[str]] = Field(default_factory=dict)  # hook events: the hook's data must match (M11)


class RoleDef(C):
    select: str
    where: dict[str, Any] = Field(default_factory=dict)
    of: str | None = None  # for select: advisor_of
    weight: Literal["uniform", "investment", "prestige"] = "uniform"


class EventOptionDef(C):
    id: str
    label: str
    requires: dict[str, Any] = Field(default_factory=dict)  # stats, traits, prestige, money, favor
    effects: list[dict[str, Any]] = []
    tip: str = ""  # D7: a line for the hover text, before what the effects say
    npc_weight: float = 1.0
    npc_mods: dict[str, float] = Field(default_factory=dict)  # "ideology:liberal": 3, "conviction": 2, ...
    # M9 (10, 9.3): the felt price of the choice.
    stress_choice: str | None = None  # a key in stress.yaml's choices, e.g. keep_head_down
    against_ideologies: list[str] = []  # it cuts against these convictions: 30 x conviction
    defining: bool = False  # taken against a trait, it may turn the trait into its opposite
    # D1 (12): where the choice stands on currents (-1 .. +1 toward the first pole). Taking it is a public stand: it
    # moves public reputation with the factions, one's own position a little, and costs stress against one's position.
    stance: dict[str, float] = Field(default_factory=dict)


class EventDef(C):
    id: str
    title: str
    text: str
    trigger: EventTrigger
    roles: dict[str, RoleDef] = Field(default_factory=dict)  # chosen in order; any empty role cancels the event
    target: str = "player"  # "player", a role (who faces the choice), or "none" (a world event)
    conditions: list[dict[str, Any]] = []
    effects: list[dict[str, Any]] = []  # applied when the event fires
    options: list[EventOptionDef] = []
    npcs: RoleDef | None = None  # everyone matching faces the same choice, decided by npc weights
    npc_effects: list[dict[str, Any]] = []  # applied to every npc matching ``npcs`` (when there are no options)
    shattering: bool = False
    notice: bool = False  # tell the player (a dismissable notice) when there are no options
    currents: list[str] = []  # D1: what the event is about (hot currents raise random ones' chance and salience)
    gate: bool | None = None  # D1.5: through the salience gate (None: yes, unless a consequence of one's own doing)


def _check_effects(effects: list[dict[str, Any]], where: str, errors: list[str]) -> None:
    for e in effects:
        t = e.get("type")
        if t not in EFFECT_TYPES:
            errors.append(f"{where}: unknown effect type {t!r}")
        for branch in ("then", "else"):
            _check_effects(e.get(branch, []), where, errors)


class NameGroup(C):
    id: str
    religions: list[str]
    languages: list[str] = ["german"]  # D7.4: the languages of instruction a scholar of this group can teach in
    male: list[str]
    female: list[str]
    surnames: list[str]


class Ideology(C):
    id: str
    name: str
    weight: float = 1.0
    religions: list[str] | None = None
    opposes: list[str] = []  # colleagues of these ideologies drift apart


class FounderDef(C):
    name: str
    birth_year: int
    sex: str
    registered_religion: str
    background: str
    origin: str
    university_id: str
    position: Position
    discipline_id: str
    stats: dict[str, float]
    traits: list[str]
    ideology: str
    conviction: float
    romantic_axis: float
    money: float
    prestige: float


class Bookmark(C):
    """A place to start (10, M11.4). Later starts play the world headless from start_year to the bookmark's year."""

    id: str
    name: str
    year: int
    description: str = ""
    founder: FounderDef | None = None  # None: the scenario's founder
    advisor_name: str | None = None  # the founder's old teacher, an emeritus at the start (later starts)
    friend_and_rival: bool = True  # later starts: a friend and a rival among the colleagues
    prerun_seed: int = 1  # the world before the bookmark is the same in every game from it


class Scenario(C):
    start_year: int
    end_year: int  # the game ends after the vacation term of this year
    founder: FounderDef
    npc_ordinarius_age: tuple[int, int]
    bookmarks: list[Bookmark] = []

    def bookmark(self, bookmark_id: str | None) -> Bookmark | None:
        if bookmark_id is None:
            return None
        for b in self.bookmarks:
            if b.id == bookmark_id:
                return b
        raise KeyError(f"unknown bookmark {bookmark_id}")


class FieldFind(C):
    """A question that turns up at a place, whatever the traveller went there for."""

    name: str
    program: str
    discipline: str | None = None  # default: the program's first
    type: Literal["result", "method", "instrument", "corpus"] = "result"
    years: tuple[int, int] = (0, 9999)


class FieldPlace(C):
    id: str
    name: str
    finds: list[FieldFind] = []
    local_origin: str | None = None  # name group of the local scholars who may join the work
    local_religion: str | None = None


class FieldKind(C):
    risk: float = 0.0  # chance a term of dying in the field
    illness: float = 0.0  # chance a term of falling ill (stress)
    erudition_per_term: float = 0.0
    respectability_on_return: float = 0.0
    find_chance: float = 0.0  # a term: a new question found on the way
    npc_reserve: float = 0.0  # marks an NPC wants in hand beyond the stay itself, for what may go wrong
    student_affinity_per_term: float = 0.0
    student_training: float = 0.0  # Erudition a term for students who go along
    local_collaborator_chance: float = 0.0  # at setting out, where the place has local scholars
    event_chance: float = 0.3  # a term: something happens on the way (an event from events.yaml, hook fieldwork)
    windfall_chance: float = 0.0  # D5.4: a term, a stroke of luck: progress, prestige, perhaps Inspiration
    windfall_share: float = 0.0  # of the difficulty
    windfall_prestige: float = 0.0


class FieldworkDef(C):
    places: dict[str, FieldPlace]
    kinds: dict[str, FieldKind]
    leave_favor: float = 1.0  # a professor's leave: this much favor with the ministry, or it costs Respectability
    leave_respectability: float = 1.5
    correspond_factor: float = 0.5  # letters from the field count for less
    perks: dict[str, dict[str, float]] = {}  # background -> {risk: x, progress: y} (officers, craftsmen)
    trait_perks: dict[str, dict[str, float]] = {}  # D5.4: trait -> {risk, illness, find, windfall: x}
    npc_willingness: float = 0.5  # weight an NPC gives a problem it must travel for
    npc_margin: float = 1.25  # an NPC sets out with money for the stay they expect to need x this ...
    npc_max_stretch: float = 3.0  # ... and doesn't go if that stay is over this many times the usual one
    npc_rest_terms: int = 3  # at home before going back to unfinished work
    find_importance: float = 3.0  # median importance of a question found in the field (minor ones: about 1)
    find_difficulty: tuple[float, float] = (3.0, 6.0)
    find_anomaly: float = 1.6  # x importance, for a find the settled views don't explain
    find_names: list[str] = ["Observations from {place}"]  # when a place's own finds are used up
    find_adjacency: float = 0.3  # travellers notice questions in fields at least this close to their own


class Content(C):
    balance: Balance
    economy: Economy
    scenario: Scenario
    disciplines: dict[str, Discipline]
    polities: dict[str, Polity]
    universities: dict[str, UniversityDef]
    backgrounds: dict[str, Background]
    traits: dict[str, Trait]
    name_groups: dict[str, NameGroup]
    religions: list[str]
    ideologies: dict[str, Ideology]
    programs: dict[str, ProgramDef]
    events: dict[str, EventDef] = Field(default_factory=dict)
    exclusion_rules: list[ExclusionRule] = []
    equipment: dict[str, EquipmentKind] = {}
    institutes: dict[str, InstituteDef] = {}  # by discipline
    paradigms: dict[str, ParadigmDef] = {}
    journals: dict[str, JournalDef] = {}
    academies: dict[str, AcademyDef] = {}
    epigraphs: dict[str, EpigraphDef] = {}
    interactions: Interactions = Interactions()
    stress: StressDef | None = None
    careers: Careers = Careers()
    fieldwork: FieldworkDef | None = None
    figures: dict[str, FigureDef] = {}  # D2
    circles: dict[str, CircleDef] = {}
    culture: CultureSettings = CultureSettings()
    doubt: DoubtDef | None = None  # 12, D3
    advising: AdvisingDef = AdvisingDef()  # 12, D5
    fields: FieldsDef = FieldsDef()  # 12, D6
    campaigns: CampaignsDef = CampaignsDef()  # 12, D7
    currents: dict[str, CurrentDef] = {}  # D1
    factions: dict[str, FactionDef] = {}
    current_settings: CurrentSettings = CurrentSettings()
    fingerprint: str = ""

    def _check_currents(self) -> list[str]:
        errors: list[str] = []
        known = {"ideology": set(self.ideologies), "religion": set(self.religions), "origin": set(self.name_groups),
                 "background": set(self.backgrounds), "discipline": set(self.disciplines), "traits": set(self.traits)}
        for cd in self.currents.values():
            errors += [f"current {cd.id}: unknown faction {f}" for f in cd.factions if f not in self.factions]
            for key, ws in cd.position.items():
                if key == "romantic":
                    continue
                if key not in known:
                    errors.append(f"current {cd.id}: unknown position key {key}")
                    continue
                errors += [f"current {cd.id}: unknown {key} {x}" for x in ws if x not in known[key]]
            if not cd.keyframes:
                errors.append(f"current {cd.id}: needs keyframes")
        for f in self.factions.values():
            errors += [f"faction {f.id}: unknown ideology {i}" for i in f.ideologies if i not in self.ideologies]
        for ev in self.events.values():
            errors += [f"event {ev.id}: unknown current {c}" for c in ev.currents if c not in self.currents]
            for o in ev.options:
                errors += [f"event {ev.id}/{o.id}: unknown current {c}" for c in o.stance
                           if c not in self.currents and c != "$current"]
        for prog in self.programs.values():
            errors += [f"program {prog.id}: unknown current {c}" for c in prog.currents if c not in self.currents]
        unis = set(self.universities)
        for fg in self.figures.values():
            errors += [f"figure {fg.id}: unknown current {c}" for c in fg.currents if c not in self.currents]
            for pl in fg.places:
                errors += [f"figure {fg.id}: unknown university {u}" for u in pl.near if u not in unis]
                if not (fg.years[0] <= pl.from_ <= pl.to <= fg.years[1]):
                    errors.append(f"figure {fg.id}: place {pl.place} {pl.from_}-{pl.to} outside their life {fg.years}")
            if fg.patron is not None:
                errors += [f"figure {fg.id}: unknown discipline {x}" for x in fg.patron.disciplines if x not in self.disciplines]
                if fg.patron.faction is not None and fg.patron.faction not in self.factions:
                    errors.append(f"figure {fg.id}: unknown faction {fg.patron.faction}")
            if fg.feeds_on is not None:
                errors += [f"figure {fg.id}: unknown program {x}" for x in fg.feeds_on.programs if x not in self.programs]
        for cd in self.circles.values():
            if cd.faction is not None and cd.faction not in self.factions:
                errors.append(f"circle {cd.id}: unknown faction {cd.faction}")
            errors += [f"circle {cd.id}: unknown university {u}" for u in cd.names if u not in unis]
        for ev in self.events.values():
            for cond in ev.conditions:
                for k in ("figure_near", "figure_alive"):
                    if k in cond and cond[k] not in self.figures:
                        errors.append(f"event {ev.id}: unknown figure {cond[k]}")

            def walk(effs: list) -> None:
                for e in effs:
                    if e.get("type") == "fodder":
                        errors.extend(f"event {ev.id}: unknown program {p}" for p in e.get("programs", [e.get("program")])
                                      if p not in self.programs)
                    if e.get("type") == "patron" and e.get("figure") not in self.figures:
                        errors.append(f"event {ev.id}: unknown patron {e.get('figure')}")
                    if e.get("type") == "chain":
                        nxt = self.events.get(e.get("event", ""))
                        if nxt is None or nxt.trigger.hook != "chain":
                            errors.append(f"event {ev.id}: chain to {e.get('event')}, which is no chain event")
                    walk(e.get("then", []))
                    walk(e.get("else", []))

            walk(ev.effects)
            for o in ev.options:
                walk(o.effects)
        return errors

    @property
    def fieldwork_places(self) -> dict[str, FieldPlace]:
        return self.fieldwork.places if self.fieldwork is not None else {}

    DEFAULT_ADJACENCY: ClassVar[float] = 0.05
    _adjacency_memo: dict = PrivateAttr(default_factory=dict)

    def adjacency(self, a: str, b: str, year: int) -> float:
        """How close two disciplines are in a given year: 1 for the same one (04 "Disciplines are porous")."""
        if a == b:
            return 1.0
        memo = self.__pydantic_private__["_adjacency_memo"]  # type: ignore[index]
        key = (a, b, year)
        v = memo.get(key)
        if v is None:
            v = memo[key] = self._adjacency(a, b, year)
        return v  # type: ignore[no-any-return]

    def _adjacency(self, a: str, b: str, year: int) -> float:
        points = self.disciplines[a].adjacency.get(b) or self.disciplines[b].adjacency.get(a)
        if not points:
            return self.DEFAULT_ADJACENCY
        points = sorted(points)
        if year <= points[0][0]:
            return points[0][1]
        for (y0, v0), (y1, v1) in zip(points, points[1:]):
            if year <= y1:
                return v0 + (v1 - v0) * (year - y0) / (y1 - y0)
        return points[-1][1]

    def challenger_by_hinge(self) -> dict[str, ParadigmDef]:
        return {p.hinge: p for p in self.paradigms.values() if p.hinge}

    def problem_def(self, problem_id: str) -> tuple[ProgramDef, ProblemDef] | None:
        for prog in self.programs.values():
            for p in prog.problems:
                if p.id == problem_id:
                    return prog, p
        return None

    @model_validator(mode="after")
    def _cross_check(self) -> Content:
        errors: list[str] = []
        discs = set(self.disciplines)
        errors += self._check_currents()
        for d in self.disciplines.values():
            for other, points in d.adjacency.items():
                if other not in discs or other == d.id:
                    errors.append(f"discipline {d.id}: bad adjacency partner {other}")
                if not points or any(not 0.0 <= v <= 1.0 for _, v in points):
                    errors.append(f"discipline {d.id}: adjacency to {other} needs points with values in 0..1")
                if d.id in self.disciplines.get(other, d).adjacency and other != d.id:
                    errors.append(f"disciplines {d.id} and {other}: give their adjacency once")
        all_problem_ids: list[str] = [p.id for prog in self.programs.values() for p in prog.problems]
        if self.paradigms:
            for prog in self.programs.values():
                if prog.paradigm_id not in self.paradigms:
                    errors.append(f"program {prog.id}: unknown paradigm {prog.paradigm_id}")
            pids = set(all_problem_ids)
            for pd in self.paradigms.values():
                errors += [f"paradigm {pd.id}: unknown discipline {d}" for d in pd.disciplines if d not in discs]
                errors += [f"paradigm {pd.id}: unknown anomaly {a}" for a in pd.anomalies if a not in pids]
                errors += [f"paradigm {pd.id}: unknown equipment {k}" for k in pd.devalues if k not in self.equipment]
                if pd.challenges is not None:
                    if pd.challenges not in self.paradigms or pd.challenges == pd.id:
                        errors.append(f"paradigm {pd.id}: challenges unknown paradigm {pd.challenges}")
                    if pd.hinge not in pids:
                        errors.append(f"paradigm {pd.id}: a challenger needs a hinge problem (got {pd.hinge})")
                elif pd.hinge is not None:
                    errors.append(f"paradigm {pd.id}: a hinge needs a paradigm to challenge")
        for d in self.disciplines.values():
            em = d.emerges
            if em is None:
                continue
            errors += [f"discipline {d.id}: unknown parent {x}" for x in em.parents if x not in discs or x == d.id]
            if em.first_chair is not None and em.first_chair not in self.universities:
                errors.append(f"discipline {d.id}: unknown first_chair university {em.first_chair}")
            if em.trigger.program is not None and em.trigger.program not in self.programs:
                errors.append(f"discipline {d.id}: unknown trigger program {em.trigger.program}")
            if em.window[0] > em.window[1]:
                errors.append(f"discipline {d.id}: emergence window is backwards")
            if any(d.id in u.chairs for u in self.universities.values()):
                errors.append(f"discipline {d.id}: emerges later, so no university can start with a chair in it")
        for prog in self.programs.values():
            for p in prog.problems:
                fw = p.fieldwork
                if fw is not None and (self.fieldwork is None or fw.place not in self.fieldwork.places):
                    errors.append(f"problem {p.id}: unknown fieldwork place {fw.place}")
                if fw is not None and self.fieldwork is not None and fw.kind not in self.fieldwork.kinds:
                    errors.append(f"problem {p.id}: fieldwork kind {fw.kind} has no numbers in fieldwork.yaml")
        if self.fieldwork is not None:
            for pl in self.fieldwork.places.values():
                if pl.local_origin is not None and pl.local_origin not in self.name_groups:
                    errors.append(f"fieldwork place {pl.id}: unknown local_origin {pl.local_origin}")
                if pl.local_religion is not None and pl.local_religion not in self.religions:
                    errors.append(f"fieldwork place {pl.id}: unknown local_religion {pl.local_religion}")
                for fd in pl.finds:
                    if fd.program not in self.programs:
                        errors.append(f"fieldwork place {pl.id}: unknown program {fd.program}")
                    if fd.discipline is not None and fd.discipline not in discs:
                        errors.append(f"fieldwork place {pl.id}: unknown discipline {fd.discipline}")
            errors += [f"fieldwork perks: unknown background {b}" for b in self.fieldwork.perks if b not in self.backgrounds]
            errors += [f"fieldwork trait_perks: unknown trait {t}" for t in self.fieldwork.trait_perks if t not in self.traits]
        ids = [b.id for b in self.scenario.bookmarks]
        if len(ids) != len(set(ids)):
            errors.append("scenario: bookmark ids must be unique")
        for b in self.scenario.bookmarks:
            f = b.founder or self.scenario.founder
            if f.university_id not in self.universities or f.discipline_id not in discs:
                errors.append(f"bookmark {b.id}: unknown university or discipline for the founder")
            if not self.scenario.start_year <= b.year < self.scenario.end_year:
                errors.append(f"bookmark {b.id}: year {b.year} is outside the game")
        for j in self.journals.values():
            errors += [f"journal {j.id}: unknown discipline {d}" for d in j.disciplines if d not in discs]
        for a in self.academies.values():
            if a.university is not None and a.university not in self.universities:
                errors.append(f"academy {a.id}: unknown university {a.university}")
        errors += [f"offices: unknown Nobel discipline {d}" for d in self.balance.offices.nobel_disciplines if d not in discs]
        if len(all_problem_ids) != len(set(all_problem_ids)):
            errors.append("problem ids must be unique across all programs")
        known_problems = set(all_problem_ids)
        for prog in self.programs.values():
            for d in prog.discipline_ids:
                if d not in discs:
                    errors.append(f"program {prog.id}: unknown discipline {d}")
            if not prog.minor_topics:
                errors.append(f"program {prog.id}: needs minor_topics")
            for p in prog.problems:
                if prog.discipline_of(p) not in prog.discipline_ids:
                    errors.append(f"problem {p.id}: discipline not in its program")
                if p.type not in FINDING_TYPES:
                    errors.append(f"problem {p.id}: unknown type {p.type}")
                for r in p.requires:
                    if r not in known_problems:
                        errors.append(f"problem {p.id}: requires unknown problem {r}")
                for k in p.min_equipment:
                    if k not in self.equipment:
                        errors.append(f"problem {p.id}: unknown equipment {k}")
        for k in self.equipment.values():
            for d in k.disciplines:
                if d not in discs:
                    errors.append(f"equipment {k.id}: unknown discipline {d}")
            for pr in k.programs:
                if pr not in self.programs:
                    errors.append(f"equipment {k.id}: unknown program {pr}")
        for d, inst in self.institutes.items():
            if d not in discs or inst.discipline != d:
                errors.append(f"institute {inst.name}: unknown discipline {d}")
            for k in inst.grants:
                if k not in self.equipment:
                    errors.append(f"institute {inst.name}: unknown equipment {k}")
        for u in self.universities.values():
            if u.state not in self.polities:
                errors.append(f"university {u.id}: unknown state {u.state}")
            for k in u.equipment:
                if k not in self.equipment:
                    errors.append(f"university {u.id}: unknown equipment {k}")
            for d in [*u.chairs, *u.prestige_by_discipline]:
                if d not in discs:
                    errors.append(f"university {u.id}: unknown discipline {d}")
            for r in u.catchment_religion:
                if r not in self.religions:
                    errors.append(f"university {u.id}: unknown religion {r}")
            for o in u.catchment_origin:
                if o not in self.name_groups:
                    errors.append(f"university {u.id}: unknown origin {o}")
            for b in u.catchment_background:
                if b not in self.backgrounds:
                    errors.append(f"university {u.id}: unknown background {b}")
            if u.split_from is not None and u.split_from not in self.universities:
                errors.append(f"university {u.id}: splits from unknown {u.split_from}")
        langs = {lang for g in self.name_groups.values() for lang in g.languages}
        for u in self.universities.values():
            for lang in u.languages.values():
                if lang not in langs:
                    errors.append(f"university {u.id}: nobody speaks {lang}")
        for rule in self.exclusion_rules:
            for pid in rule.polities or []:
                if pid not in self.polities:
                    errors.append(f"rule {rule.id}: unknown polity {pid}")
        for k in self.campaigns.campaigns:
            for pid in k.polities or []:
                if pid not in self.polities:
                    errors.append(f"campaign {k.id}: unknown polity {pid}")
            for uid in k.exits:
                if uid not in self.universities:
                    errors.append(f"campaign {k.id}: unknown exit {uid}")
            for cur in [*k.currents, *k.targets.lean]:
                if self.currents and cur not in self.currents:
                    errors.append(f"campaign {k.id}: unknown current {cur}")
            for f in k.targets.public:
                if self.factions and f not in self.factions:
                    errors.append(f"campaign {k.id}: unknown faction {f}")
            for i in k.targets.ideology:
                if i not in self.ideologies:
                    errors.append(f"campaign {k.id}: unknown ideology {i}")
            for p in k.targets.programs:
                if p not in self.programs:
                    errors.append(f"campaign {k.id}: unknown program {p}")
            for e in k.events:
                if e not in self.events:
                    errors.append(f"campaign {k.id}: unknown event {e}")
            for ph in k.phases:
                if not (k.years[0] <= ph.years[0] <= ph.years[1] <= k.years[1]):
                    errors.append(f"campaign {k.id}: phase {ph.id} outside the campaign's years")
        for t in self.traits.values():
            if t.opposite is not None:
                other = self.traits.get(t.opposite)
                if other is None or other.opposite != t.id:
                    errors.append(f"trait {t.id}: opposite {t.opposite} is not mutual")
        for g in self.name_groups.values():
            for r in g.religions:
                if r not in self.religions:
                    errors.append(f"name group {g.id}: unknown religion {r}")
        for b in self.backgrounds.values():
            for r in b.religions or []:
                if r not in self.religions:
                    errors.append(f"background {b.id}: unknown religion {r}")
        for ev in self.events.values():
            _check_effects(ev.effects, f"event {ev.id}", errors)
            _check_effects(ev.npc_effects, f"event {ev.id}", errors)
            for o in ev.options:
                _check_effects(o.effects, f"event {ev.id} option {o.id}", errors)
                if o.stress_choice and self.stress is not None and o.stress_choice not in self.stress.choices:
                    errors.append(f"event {ev.id} option {o.id}: unknown stress_choice {o.stress_choice}")
                for i in o.against_ideologies:
                    if i not in self.ideologies:
                        errors.append(f"event {ev.id} option {o.id}: unknown ideology {i}")
            if ev.target not in ("player", "none") and ev.target not in ev.roles:
                errors.append(f"event {ev.id}: target {ev.target} is not a role")
            if ev.shattering and ev.options:
                errors.append(f"event {ev.id}: shattering events have no options")
            if ev.trigger.terms:
                for t in ev.trigger.terms:
                    if t not in ("winter", "summer", "vacation"):
                        errors.append(f"event {ev.id}: unknown term {t}")
        for t in self.traits.values():
            if t.bigotry is not None:
                for k in t.bigotry.against:
                    if k not in ("sex", "religion", "origin"):
                        errors.append(f"trait {t.id}: bigotry filter on unknown field {k}")
        alloc = self.balance.default_allocation
        if abs(sum(alloc.values()) - 1.0) > 1e-9:
            errors.append("balance.default_allocation must sum to 1")
        f = self.scenario.founder
        if f.university_id not in self.universities:
            errors.append(f"founder: unknown university {f.university_id}")
        if f.discipline_id not in discs:
            errors.append(f"founder: unknown discipline {f.discipline_id}")
        if f.background not in self.backgrounds:
            errors.append(f"founder: unknown background {f.background}")
        if set(f.stats) != set(STAT_NAMES):
            errors.append("founder: stats must list exactly the nine core stats")
        for t in f.traits:
            if t not in self.traits:
                errors.append(f"founder: unknown trait {t}")
        if f.ideology not in self.ideologies:
            errors.append(f"founder: unknown ideology {f.ideology}")
        if errors:
            raise ValueError("content errors:\n  " + "\n  ".join(errors))
        return self


# --- loading -----------------------------------------------------------------


def _read_yaml(path: Path) -> Any:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _index(items: list[dict[str, Any]], what: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for item in items:
        if item["id"] in out:
            raise ValueError(f"duplicate {what} id: {item['id']}")
        out[item["id"]] = item
    return out


def apply_overrides(raw: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """Set dotted paths (e.g. ``balance.research.noise_sd``) in raw content."""
    raw = copy.deepcopy(raw)
    for dotted, value in sorted(overrides.items()):
        node: Any = raw
        parts = dotted.split(".")
        for p in parts[:-1]:
            if not isinstance(node, dict) or p not in node:
                raise KeyError(f"override path not found: {dotted}")
            node = node[p]
        if not isinstance(node, dict) or parts[-1] not in node:
            raise KeyError(f"override path not found: {dotted}")
        node[parts[-1]] = value
    return raw


def load_raw_content(content_dir: Path = DEFAULT_CONTENT_DIR) -> dict[str, Any]:
    d = Path(content_dir)
    world = _read_yaml(d / "world.yaml")
    return {
        "balance": _read_yaml(d / "balance.yaml"),
        "economy": _read_yaml(d / "economy.yaml"),
        "scenario": _read_yaml(d / "scenario.yaml"),
        "disciplines": _index(_read_yaml(d / "disciplines.yaml"), "discipline"),
        "polities": _index(world["polities"], "polity"),
        "universities": _index(world["universities"], "university"),
        "religions": world["religions"],
        "ideologies": _index(world["ideologies"], "ideology"),
        "backgrounds": _index(_read_yaml(d / "backgrounds.yaml"), "background"),
        "traits": _index(_read_yaml(d / "traits.yaml"), "trait"),
        "name_groups": _index(_read_yaml(d / "names.yaml"), "name group"),
        "programs": _index(_read_yaml(d / "programs.yaml"), "program"),
        "events": _index(_read_yaml(d / "events.yaml"), "event"),
        "exclusion_rules": _read_yaml(d / "rules.yaml")["exclusion_rules"],
        "equipment": _index(_read_yaml(d / "equipment.yaml")["kinds"], "equipment kind"),
        "institutes": {i["discipline"]: i for i in _read_yaml(d / "equipment.yaml")["institutes"]},
        "paradigms": _index(_read_yaml(d / "paradigms.yaml")["paradigms"], "paradigm"),
        "journals": _index(_read_yaml(d / "journals.yaml")["journals"], "journal"),
        "academies": _index(_read_yaml(d / "academies.yaml")["academies"], "academy"),
        "epigraphs": _index(_read_yaml(d / "epigraphs.yaml")["epigraphs"], "epigraph"),
        "interactions": _interactions(_read_yaml(d / "interactions.yaml")),
        "stress": _read_yaml(d / "stress.yaml"),
        "careers": _careers(_read_yaml(d / "careers.yaml")),
        "fieldwork": _fieldwork(_read_yaml(d / "fieldwork.yaml")) if (d / "fieldwork.yaml").exists() else None,
        **_currents(d),
        **_culture(d),
        **({"doubt": _read_yaml(d / "doubt.yaml")} if (d / "doubt.yaml").exists() else {}),
        **({"advising": _read_yaml(d / "advising.yaml")} if (d / "advising.yaml").exists() else {}),
        **({"fields": _read_yaml(d / "fields.yaml")} if (d / "fields.yaml").exists() else {}),
        **({"campaigns": _read_yaml(d / "campaigns.yaml")} if (d / "campaigns.yaml").exists() else {}),
    }


def _culture(d: Path) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if (d / "figures.yaml").exists():
        out["figures"] = _index(_read_yaml(d / "figures.yaml").get("figures", []), "figure")
    if (d / "circles.yaml").exists():
        raw = _read_yaml(d / "circles.yaml")
        out["circles"] = _index(raw.get("circles", []), "circle")
        out["culture"] = raw.get("settings", {})
    return out


def _currents(d: Path) -> dict[str, Any]:
    if not (d / "currents.yaml").exists():
        return {}
    raw = _read_yaml(d / "currents.yaml")
    return {"currents": _index(raw.get("currents", []), "current"), "factions": _index(raw.get("factions", []), "faction"),
            "current_settings": raw.get("settings", {})}


def _fieldwork(raw: dict[str, Any]) -> dict[str, Any]:
    return {**raw, "places": _index(raw.get("places", []), "fieldwork place")}


def _careers(raw: dict[str, Any]) -> dict[str, Any]:
    return {"careers": {c["id"]: c for c in raw.get("careers", [])}, "leaving": raw.get("leaving", {}),
            "call_back_prestige": raw.get("call_back_prestige", 60.0), "contracts": raw.get("contracts", {}),
            "occupations": raw.get("occupations", [])}


_INTERACTION_FIELDS = {"id", "name", "description", "pool", "cost", "cost_same_university", "tier", "vacation_only", "gate",
                       "follow_up"}


def _interactions(raw: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for item in raw.get("interactions", []):
        known = {k: v for k, v in item.items() if k in _INTERACTION_FIELDS}
        known["numbers"] = {k: v for k, v in item.items() if k not in _INTERACTION_FIELDS}
        if item["id"] in out:
            raise ValueError(f"duplicate interaction id: {item['id']}")
        out[item["id"]] = known
    return {"interactions": out, "npc": raw.get("npc", {})}


def fingerprint(raw: dict[str, Any]) -> str:
    blob = json.dumps(raw, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def load_content(
    content_dir: Path = DEFAULT_CONTENT_DIR, overrides: dict[str, Any] | None = None
) -> Content:
    raw = load_raw_content(content_dir)
    if overrides:
        raw = apply_overrides(raw, overrides)
    raw["fingerprint"] = fingerprint(raw)
    return Content.model_validate(raw)
