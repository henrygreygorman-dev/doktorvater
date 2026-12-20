"""Exclusion rules and prejudice (08 "Exclusion rules", 05 "Bigotry as a relationship mechanic").

The rules are content (``rules.yaml``): who may not matriculate, who may not
hold a post, and the informal penalties faculties applied "given the
climate". They depend on the state a university belongs to and the year.

Prejudice lives in traits (``traits.yaml``: ``bigotry``). It acts only
through institutions and perception: a biased estimate, a vote on a
faculty, colleagues drifting apart.
"""

from __future__ import annotations

import math

from ..content import Bigotry, Content, ExclusionRule, Petition
from ..model import Character, GameState


def _who(c: Character, who: dict[str, list[str]]) -> bool:
    for key, values in who.items():
        v = {"sex": c.sex, "religion": c.registered_religion, "origin": c.origin}.get(key)
        if v not in values:
            return False
    return True


def rule_applies(state: GameState, rule: ExclusionRule, c: Character, university_id: str | None) -> bool:
    if not _who(c, rule.who):
        return False
    year = state.date.year
    if year < rule.from_year:
        return False
    polity = state.universities[university_id].state if university_id in state.universities else None
    if rule.polities is not None and polity not in rule.polities:
        return False
    if rule.until:
        last = rule.until.get(polity or "", rule.until.get("default", 9999))
        if year > last:
            return False
    return True


def blocking_rule(state: GameState, content: Content, c: Character, what: str,
                  university_id: str | None) -> ExclusionRule | None:
    """The rule that bars this character from ``what`` (enrollment, posts) at that university, if any."""
    for rule in content.exclusion_rules:
        if rule.blocks == what and rule_applies(state, rule, c, university_id):
            return rule
    return None


def formal_penalty(state: GameState, content: Content, c: Character, rank: str, university_id: str) -> float:
    """The informal penalty a faculty applies to this candidate, by period (rules.yaml ``penalties``)."""
    total = 0.0
    year = state.date.year
    for rule in content.exclusion_rules:
        if not rule.penalties or not rule_applies(state, rule, c, university_id):
            continue
        period = next((p for p in rule.penalties if year <= p.until), None)
        if period is not None:
            total += getattr(period, rank, 0.0)
    return total


def bigotry(content: Content, observer: Character, subject: Character) -> list[Bigotry]:
    """The prejudices ``observer`` holds that apply to ``subject`` (hidden ones too: they act unseen)."""
    out = []
    for t in (*observer.traits, *observer.hidden_traits):
        b = content.traits[t].bigotry if t in content.traits else None
        if b is not None and _who(subject, b.against):
            out.append(b)
    return out


def estimate_bias(content: Content, observer: Character, subject: Character) -> float:
    return sum(b.estimate_bias for b in bigotry(content, observer, subject))


def vote_penalty(content: Content, faculty: list[Character], subject: Character, visible_only: bool = False) -> float:
    total = 0.0
    for f in faculty:
        for t in (f.traits if visible_only else (*f.traits, *f.hidden_traits)):
            b = content.traits[t].bigotry if t in content.traits else None
            if b is not None and _who(subject, b.against):
                total += b.vote_penalty
    return total


def female_candidate_chance(content: Content, year: int) -> float:
    pts = sorted(content.balance.exclusion.female_candidate_chance.items())
    if year <= pts[0][0]:
        return pts[0][1]
    for (y0, p0), (y1, p1) in zip(pts, pts[1:]):
        if year <= y1:
            return p0 + (p1 - p0) * (year - y0) / (y1 - y0)
    return pts[-1][1]


def petition_succeeds(state: GameState, petitioner: Character, petition: Petition) -> bool:
    """Spend the prestige, then a Respectability (or other) check."""
    petitioner.prestige -= petition.prestige
    value = petitioner.stats_true.get(petition.stat)
    p = 1.0 / (1.0 + math.exp(-(value - petition.difficulty) / 2.0))
    return state.rng.bernoulli(p)
