"""Advising: how you learn who your students are, and how you shape them (docs/08)."""

from __future__ import annotations

import math

from .. import formulas as F
from ..content import Content
from ..model import ActionType, Character, GameState
from . import awareness, knowledge, rules
from .budget import TermBudget

TRAINABLE = (("rigor", "rigor_per_month"), ("breadth", "breadth_per_month"), ("charm", "charm_per_month"))


def advise_student(state: GameState, content: Content, advisor: Character, student: Character, months: float) -> None:
    ab = content.balance.advising
    eb = content.balance.estimates
    student.advised_months_last_term = round(months, 3)
    if months <= 0:
        return

    # Learning who they are: only the player's own advising sharpens the player's estimates.
    # A prejudiced advisor misreads Insight (05 "Bigotry as a relationship mechanic").
    if advisor.id == state.player_character_id:
        student.months_advised_by_player = round(student.months_advised_by_player + months, 3)
        obs_sd = eb.observation_sd / math.sqrt(months)
        bias = rules.estimate_bias(content, advisor, student)
        for stat in ("insight", "rigor"):
            est = student.stats_estimate[stat]
            obs = student.stats_true.get(stat) + state.rng.normal(0.0, obs_sd) + (bias if stat == "insight" else 0.0)
            mean, sd = F.bayes_update(est.mean, est.sd, obs, obs_sd, eb.sd_floor)
            est.mean, est.sd = round(mean, 3), round(sd, 3)
        knowledge.learn(state, student.id, "stat", "estimate_source", "advised", "advised")
        if state.rng.bernoulli(knowledge.ADVISING_TRAIT_CHANCE * min(1.0, months)):
            knowledge.observe_some_trait(state, student, "advised", evidence=f"advising {student.name}, {state.date.year}")

    # An advisor knows more questions than a beginner (04 "Finding problems").
    awareness.teach(state, content, advisor, student, months)

    # You can only teach what you're better at. (D5.1: the player's style trains more or less.)
    is_player = advisor.id == state.player_character_id
    train = 1.0
    if is_player:
        from .dyads import training_factor

        train = training_factor(content, advisor)
    for stat, rate_name in TRAINABLE:
        gap = advisor.stats_true.get(stat) - student.stats_true.get(stat)
        scale = min(1.0, max(0.0, gap / ab.teach_gap_scale))
        student.stats_true.set(stat, student.stats_true.get(stat) + getattr(ab, rate_name) * months * scale * train)

    traits = set(advisor.traits) | set(advisor.hidden_traits)
    mult = 1.0 + (ab.generous_bonus if "generous" in traits else 0.0) - (ab.possessive_penalty if "possessive" in traits else 0.0)
    gain = months * ab.affinity_per_month * mult
    if is_player:
        from .dyads import affinity_factor

        gain *= affinity_factor(content, advisor, student)
    if advisor.ideology != student.ideology:
        gain -= months * ab.ideology_mismatch_penalty
    student.affinity_to_advisor = round(min(ab.affinity_max, max(0.0, student.affinity_to_advisor + gain)), 3)

    # Students take on their advisor's outlook, or react against it (02 "Political ideology", "Cultural axis").
    ib = content.balance.ideology
    student.romantic_axis = round(min(1.0, max(-1.0, student.romantic_axis
                                               + ib.romantic_drift_per_month * months * (advisor.romantic_axis - student.romantic_axis))), 3)
    if student.ideology != advisor.ideology:
        if student.affinity_to_advisor >= ib.adopt_min_affinity and state.rng.bernoulli(min(1.0, ib.adopt_per_month * months)):
            _turn(state, content, student, advisor.ideology, f"comes round to {advisor.name}'s politics")
    if student.affinity_to_advisor <= ib.reaction_max_affinity and state.rng.bernoulli(min(1.0, ib.reaction_per_month * months)):
        opposed = sorted(content.ideologies[advisor.ideology].opposes) if advisor.ideology in content.ideologies else []
        if opposed:
            _turn(state, content, student, state.rng.choice(opposed), f"turns against {advisor.name}'s politics")


def _turn(state: GameState, content: Content, c: Character, ideology: str, how: str) -> None:
    ide = content.ideologies.get(ideology)
    if ide is None or (ide.religions is not None and c.registered_religion not in ide.religions) or c.ideology == ideology:
        return
    c.ideology = ideology
    state.add_log(f"{c.name} {how} ({ide.name.lower()}).", kind="ideology", character_ids=[c.id])

def run_advising(state: GameState, content: Content, budgets: dict[str, TermBudget]) -> None:
    ab = content.balance.advising
    advised: dict[str, float] = {}
    index = state.students_index()
    for aid in sorted(budgets):
        advisor = state.characters[aid]
        students = index.get(aid, [])
        if not students:
            continue
        months = budgets[aid].months.get(ActionType.ADVISE, 0.0)
        weights = [max(0.0, advisor.advising_weights.get(s.id, 1.0)) for s in students]
        total = sum(weights) or 1.0
        for s, w in zip(students, weights):
            m = months * w / total
            advise_student(state, content, advisor, s, m)
            advised[s.id] = advised.get(s.id, 0.0) + m

    # Neglect: students with a living advisor who got too little attention this term.
    for s in state.living_characters():
        if s.position.value != "student":
            continue
        if not any(state.characters[a].alive for a in s.advisor_ids):
            continue
        if not any(a in budgets for a in s.advisor_ids):
            continue  # the advisor works once a year (the background tier, 10 M10): judged in that term
        if advised.get(s.id, 0.0) < ab.neglect_threshold:
            s.affinity_to_advisor = round(max(0.0, s.affinity_to_advisor - ab.neglect_penalty), 3)
        if s.id not in advised:
            s.advised_months_last_term = 0.0
