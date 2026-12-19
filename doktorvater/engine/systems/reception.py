"""Philosophical systems and their reception cycles (12, D6.3).

Soundness does not settle by experiment in philosophy. A published finding of type ``system`` has a public
``reception`` (0..1) that moves each year toward a target made of:

- its fit with the currents of the moment (a system that speaks to a hot debate spreads);
- chair control: the share of philosophy chairs held by its author's school or students, and the ministry's
  favor (the author's ideology among the polity's favored ones);
- the quality of its disciples (their prestige);
- a hidden coherence (soundness and true importance), which counts for little at first and dominates in the
  long run.

A system can fade and return. Its author gains prestige while it is received well and loses some while it is out
of favor; crossing into fashion, out of favor or back again is news. A critique that refutes it (D3) halves the
target. The coherence stays hidden: the player sees only the reception.
"""

from __future__ import annotations

from ..content import Content
from ..model import Character, Finding, GameState, Position


def settings(content: Content):  # type: ignore[no-untyped-def]
    return content.fields.reception


def systems(state: GameState) -> list[Finding]:
    return [f for f in state.findings.values() if f.type == "system" and f.published]


def word(r: float | None, low_before: bool = False) -> str | None:
    if r is None:
        return None
    if r >= 0.7:
        return "the fashion of the day"
    if r >= 0.5:
        return "returning to favor" if low_before else "widely read"
    if r >= 0.3:
        return "respected, little followed"
    return "out of favor"


def _followers(state: GameState, lead: Character) -> list[Character]:
    out = []
    for c in state.living_characters():
        if c.id == lead.id:
            continue
        if (lead.school_id is not None and c.school_id == lead.school_id) or lead.id in c.advisor_ids:
            out.append(c)
    return out


def target(state: GameState, content: Content, f: Finding, chairs_total: int) -> float:
    from . import currents

    s = settings(content)
    lead = state.characters[f.authors[0].character_id]
    prog = content.programs.get(f.program_id)
    fit = currents.hottest(state, content, prog.currents) if prog is not None and prog.currents else 0.3
    followers = _followers(state, lead)
    holders = [c for c in followers + ([lead] if lead.alive else [])
               if c.position == Position.ORDINARIUS and c.discipline_id in s.disciplines]
    share = min(1.0, len(holders) / max(1, chairs_total) * s.chair_scale)
    favor = 0.0
    if lead.university_id in state.universities:
        pol = content.polities.get(state.universities[lead.university_id].state)
        if pol is not None and lead.ideology in pol.favored_ideologies:
            favor = s.ministry_favor
    living = [c for c in followers if c.position != Position.STUDENT]
    disciples = min(1.0, sum(c.prestige for c in living) / max(1, len(living)) / 100.0) if living else 0.0
    coherence = (0.6 if f.sound_true else 0.0) + min(0.4, f.importance_true / 25.0)
    age = max(0, (state.date.index - (f.published_term or state.date.index)) // 3)
    w_long = min(s.coherence_max, s.coherence_base + age / s.coherence_years)
    short = s.w_fit * fit + s.w_chairs * share + s.w_disciples * disciples + favor
    t = (1.0 - w_long) * short + w_long * coherence
    if f.refuted:
        t *= 0.5
    return max(0.0, min(1.0, t))


def year_end(state: GameState, content: Content) -> None:
    sys_ = systems(state)
    if not sys_:
        return
    s = settings(content)
    rng = state.rng
    chairs_total = sum(1 for c in state.living_characters()
                       if c.position == Position.ORDINARIUS and c.discipline_id in s.disciplines)
    pid = state.player_character_id
    for f in sorted(sys_, key=lambda x: x.id):
        t = target(state, content, f, chairs_total)
        r0 = f.reception if f.reception is not None else s.start
        r = max(0.0, min(1.0, r0 + s.rate * (t - r0) + rng.normal(0.0, s.noise)))
        f.reception = round(r, 3)
        lead = state.characters[f.authors[0].character_id]
        name = state.problems[f.problem_id].name
        if lead.alive:
            for a in f.authors:
                au = state.characters[a.character_id]
                if au.alive:
                    au.prestige = max(0.0, au.prestige + s.prestige * (r - s.neutral) * f.importance_estimate * a.credit_share)
        ids = [a.character_id for a in f.authors]
        mine = pid in ids
        phase = f.reception_phase
        if phase != "fashion" and r >= 0.7:
            f.reception_phase = "fashion"
            state.tier_counts["system_fashion"] = state.tier_counts.get("system_fashion", 0) + 1
            state.add_log(f"{lead.name}'s “{name}” is the fashion of the day: lecture halls fill for it.",
                          kind="notable", character_ids=ids)
        elif phase != "low" and r < 0.3:
            f.reception_phase = "low"
            state.tier_counts["system_fall"] = state.tier_counts.get("system_fall", 0) + 1
            state.add_log(f"{lead.name}'s “{name}” has gone out of favor{' (' + lead.name + ' lectures to empty rooms)' if lead.alive else ''}.",
                          kind="notable", character_ids=ids)
        elif phase == "low" and r >= 0.5:
            f.reception_phase = ""
            state.tier_counts["system_return"] = state.tier_counts.get("system_return", 0) + 1
            state.add_log(f"A return to {lead.name}'s “{name}”: a new generation reads it again.",
                          kind="notable", character_ids=ids)
        elif phase == "fashion" and r < 0.5:
            f.reception_phase = ""
        if mine and abs(r - r0) > 0.15:
            from .research import _notice

            _notice(state, f"Your “{name}” is now {word(r, f.reception_phase == 'low')}.")
