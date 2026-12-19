"""Testing findings: building on them, replicating them, refuting them, and posterity.

Soundness is hidden. What everyone sees is a confidence (log-odds) that moves
as findings get tested (docs/04 "Soundness revelation", docs/08 "Testing and
confidence"):

- Building on: each new result that rests on a finding is a check. If
  everything it rests on is sound, they all gain confidence. If something is
  unsound, the new work usually fails without saying why, and everything it
  rested on loses a little.
- Replication: someone spends months repeating the work. A careless
  replicator can get the wrong answer either way.
- Refutation: below a confidence threshold a finding counts as refuted. Its
  authors lose the prestige it earned, whoever pushed it over the edge gains
  some, the problem reopens, and everything resting on it is shaken, which
  can cascade.
"""

from __future__ import annotations

from .. import formulas as F
from ..content import Content
from ..model import Character, EventHook, Finding, GameState, Position, Problem, Replication
from .research import _names, _notice

# --- shared helpers ------------------------------------------------------------------


def confidence(f: Finding) -> float:
    return F.sigmoid(f.confidence_logodds)


def _player_lineage_ids(state: GameState) -> set[str]:
    from .lineage import descendants

    return {e.character_id for e in descendants(state, state.lineage_root_id)}


def _is_players(state: GameState, f: Finding) -> bool:
    return any(a.character_id == state.player_character_id for a in f.authors)


def adjust_confidence(
    state: GameState, content: Content, f: Finding, delta: float, *, by: str | None = None, depth: int = 0
) -> None:
    """Move a published finding's confidence; refute it if it falls below the threshold."""
    if f.refuted or not f.published:
        return
    f.confidence_logodds = round(f.confidence_logodds + delta, 4)
    if confidence(f) < content.balance.testing.refuted_threshold:
        refute(state, content, f, by=by, depth=depth)


def refute(state: GameState, content: Content, f: Finding, *, by: str | None = None, depth: int = 0) -> None:
    tb = content.balance.testing
    pb = content.balance.prestige
    f.refuted = True
    f.refuted_term = state.date.index
    from . import doubt

    doubt.embarrass_supporters(state, content, f)
    for a in f.authors:
        author = state.characters[a.character_id]
        author.prestige = max(0.0, author.prestige - f.importance_estimate * a.credit_share * pb.publish_author_multiplier * tb.refuted_author_penalty)
    refuter = state.characters.get(by or "")
    if refuter is not None:
        refuter.prestige += f.importance_estimate * tb.refutation_prestige
        for a in f.authors:
            if a.character_id != refuter.id:
                rel = state.relationship(a.character_id, refuter.id)
                rel.friendship = max(-100.0, rel.friendship + tb.refutation_friendship)

    # The question is open again: someone can now do it properly.
    from . import offices
    from .paradigms import on_refuted

    on_refuted(state, content, f)
    offices.on_refuted(state, content, f)  # the journal that printed it answers for it
    p = state.problems[f.problem_id]
    if p.finding_id == f.id:
        p.closed = False
        p.finding_id = None
        p.progress_true = {}
        p.progress_rumor = {}

    how = f" by {refuter.name}" if refuter is not None else (" in a cascade" if depth else "")
    from . import stress

    if refuter is not None:
        from . import knowledge
        from .relationships import friendship

        knowledge.public_act(state, refuter, f"refuted {_names(state, f)}’s “{p.name}”, {state.date.year}",
                             ["combative"])
        feel = [friendship(state, refuter.id, a.character_id) for a in f.authors if a.character_id != refuter.id]
        rb = content.balance.relationships
        if any(x >= rb.friend_threshold for x in feel):
            stress.choice(state, content, refuter, "refute_friend")
        elif any(x <= rb.rival_threshold for x in feel):
            stress.choice(state, content, refuter, "refute_rival")
    for a in f.authors:
        author = state.characters[a.character_id]
        if refuter is not None and refuter.id == state.player_character_id and author is not refuter:
            state.add_flag(f"beaten:{author.id}")
        if author.alive and author is not refuter:
            vain = "vain" in author.traits or "vain" in author.hidden_traits
            stress.circumstance(state, content, author, "refuted", "your work refuted",
                                content.stress.circumstance["refuted_vain_multiplier"] if vain and content.stress else 1.0)
            if refuter is not None:
                from .relationships import friendship as _fr

                if _fr(state, author.id, refuter.id) <= content.balance.relationships.rival_threshold:
                    stress.circumstance(state, content, author, "rival_attack", "a rival's attack")
    lineage = _player_lineage_ids(state)
    ids = [a.character_id for a in f.authors] + ([refuter.id] if refuter else [])
    mine = _is_players(state, f)
    epigraph = None
    if mine:
        from .relationships import friendship

        rival = refuter is not None and refuter.id != state.player_character_id and friendship(
            state, state.player_character_id, refuter.id) <= content.balance.appointments.prompt_rivalry
        epigraph = "rival_attack" if rival else "refuted"
    state.add_log(f"{_names(state, f)}’s “{p.name}” is refuted{how}.", kind="refutation", character_ids=ids,
                  epigraph=epigraph)
    if mine:
        _notice(state, f"Your result “{p.name}” has been refuted{how}. You lose the prestige it earned you, "
                       f"the question is open again, and work resting on it is now in doubt.", epigraph=epigraph)
        if refuter is not None and refuter.id != state.player_character_id:
            state.event_hooks.append(EventHook(
                kind="refutation", roles={"refuter": refuter.id, "finding": f.id},
                data={"finding_importance": round(f.importance_estimate, 3)},
            ))
    elif any(a.character_id in lineage for a in f.authors) and state.player.alive:
        _notice(state, f"{_names(state, f)}’s “{p.name}”, from your lineage, has been refuted{how}.")

    # Everything resting on it is shaken.
    for gid in sorted(state.findings):
        g = state.findings[gid]
        if f.id in g.depends_on:
            adjust_confidence(state, content, g, -tb.refuted_dependent_penalty, depth=depth + 1)


# --- building on -----------------------------------------------------------------------


def dependency_findings(state: GameState, p: Problem) -> list[Finding]:
    out = []
    for req in p.requires:
        fid = state.problems[req].finding_id
        if fid and not state.findings[fid].refuted:
            out.append(state.findings[fid])
    return out


def attempt_build(state: GameState, content: Content, c: Character, p: Problem) -> bool:
    """Called when a character's progress reaches a problem's difficulty. False = an unexplained failure."""
    tb = content.balance.testing
    deps = dependency_findings(state, p)
    if not deps:
        return True
    from . import doubt

    if any(not f.sound_true for f in deps) and state.rng.bernoulli(tb.build_fail_chance):
        doubt.on_build(state, content, c, deps, failed=True)
        p.progress_true[c.id] = p.difficulty * tb.build_fail_progress_kept
        if c.id == state.player_character_id:
            names = ", ".join(f"“{state.problems[f.problem_id].name}”" for f in deps)
            _notice(state, f"Your work on “{p.name}” has failed in a way you can't explain. "
                           f"Something it rests on may be wrong: {names}. You keep about half your progress.")
        for f in deps:
            adjust_confidence(state, content, f, -tb.build_fail_penalty)
        return False
    doubt.on_build(state, content, c, deps, failed=False)
    for f in deps:
        f.built_on += 1
        f.importance_estimate = round(
            f.importance_estimate + tb.importance_drift_per_build * (f.importance_true - f.importance_estimate), 4
        )
        adjust_confidence(state, content, f, tb.build_success_boost)
    return True


# --- replication ------------------------------------------------------------------------


def can_replicate(state: GameState, c: Character, f: Finding) -> str | None:
    """None if allowed, otherwise the reason not."""
    if not f.published:
        return "it isn't published"
    if f.refuted:
        return "it has already been refuted"
    if any(a.character_id == c.id for a in f.authors):
        return "you can't replicate your own work"
    if not c.alive or c.position == Position.EMERITUS:
        return "only working scholars replicate"
    return None


def start_replication(state: GameState, content: Content, c: Character, f: Finding) -> None:
    reason = can_replicate(state, c, f)
    if reason:
        raise ValueError(f"can't replicate that: {reason}")
    tb = content.balance.testing
    c.replicating_finding_id = f.id
    c.replication_months_left = round(state.rng.uniform(tb.replication_months_min, tb.replication_months_max), 2)


def stop_replication(c: Character) -> None:
    c.replicating_finding_id = None
    c.replication_months_left = 0.0


def consume_replication_months(state: GameState, research_months: dict[str, float]) -> dict[str, float]:
    """Replications in progress take research months first. Returns what is left for problems."""
    out = dict(research_months)
    for cid in sorted(out):
        c = state.characters[cid]
        if c.replicating_finding_id is None or out[cid] <= 0:
            continue
        use = min(out[cid], c.replication_months_left)
        c.replication_months_left = round(c.replication_months_left - use, 4)
        out[cid] -= use
    return out


def resolve_replications(state: GameState, content: Content) -> None:
    tb = content.balance.testing
    for c in state.living_characters():
        if c.replicating_finding_id is None or c.replication_months_left > 1e-9:
            continue
        f = state.findings[c.replicating_finding_id]
        stop_replication(c)
        if f.refuted:
            continue
        if content.doubt is not None:  # D3: a private reading, then a choice
            from . import doubt

            doubt.complete_replication(state, content, c, f)
            continue
        careful = state.rng.bernoulli(F.soundness_probability(c.stats_true.rigor, content.balance))
        confirmed = f.sound_true if careful else not f.sound_true
        f.replications.append(Replication(character_id=c.id, term=state.date.index, confirmed=confirmed))
        c.prestige += f.importance_estimate * tb.replication_prestige
        p = state.problems[f.problem_id]
        verdict = "reproduces" if confirmed else "fails to reproduce"
        state.add_log(
            f"{c.name} {verdict} {_names(state, f)}’s “{p.name}”.",
            kind="replication",
            character_ids=[c.id] + [a.character_id for a in f.authors],
        )
        if c.id == state.player_character_id:
            _notice(state, f"Your replication of {_names(state, f)}’s “{p.name}” is done: you "
                           f"{'got the same result' if confirmed else 'could not get the same result'}.")
        elif _is_players(state, f):
            _notice(state, f"{c.name} has tried to replicate your “{p.name}” and "
                           f"{'confirmed it' if confirmed else 'could not reproduce it'}.")
        if confirmed:
            adjust_confidence(state, content, f, tb.replication_confirm)
        else:
            for a in f.authors:
                rel = state.relationship(a.character_id, c.id)
                rel.friendship = max(-100.0, rel.friendship + tb.failed_replication_friendship)
            adjust_confidence(state, content, f, -tb.replication_fail, by=c.id)


def npc_start_replications(state: GameState, content: Content) -> None:
    """Rarely volunteered: more likely when the stakes are high or they dislike the author."""
    if content.doubt is not None:  # D3: they replicate what they have reason to doubt
        from . import doubt

        doubt.npc_replications(state, content)
        return
    tb = content.balance.testing
    rng = state.rng
    by_discipline: dict[str, list[Finding]] = {}
    for fid in sorted(state.findings):
        f = state.findings[fid]
        if f.published and not f.refuted:
            by_discipline.setdefault(state.problems[f.problem_id].discipline_id, []).append(f)
    for c in state.living_characters():
        if c.id == state.player_character_id or c.replicating_finding_id is not None:
            continue
        if c.position not in (Position.PRIVATDOZENT, Position.EXTRAORDINARIUS, Position.ORDINARIUS):
            continue
        if not rng.bernoulli(tb.npc_replication_chance):
            continue
        pool = [f for f in by_discipline.get(c.discipline_id, []) if not any(a.character_id == c.id for a in f.authors)]
        if not pool:
            continue
        weights = []
        for f in pool:
            w = max(f.importance_estimate, 0.01)
            if any(
                state.relationships.get(_key(a.character_id, c.id)) is not None
                and state.relationships[_key(a.character_id, c.id)].friendship <= tb.npc_hate_threshold
                for a in f.authors
            ):
                w *= tb.npc_hate_multiplier
            weights.append(w)
        start_replication(state, content, c, rng.weighted_choice(pool, weights))


def _key(a: str, b: str) -> str:
    return "|".join(sorted((a, b)))


# --- posterity -----------------------------------------------------------------------------


def posterity_drift(state: GameState, content: Content) -> None:
    """Each decade, published importance estimates drift toward the truth."""
    rate = content.balance.testing.posterity_drift_per_decade
    for fid in sorted(state.findings):
        f = state.findings[fid]
        if f.published and not f.refuted:
            f.importance_estimate = round(f.importance_estimate + rate * (f.importance_true - f.importance_estimate), 4)


# --- contribution ---------------------------------------------------------------------------


def estimated_contribution(f: Finding, credit: float) -> float:
    """What the world believes a finding is worth to an author: nothing once refuted."""
    if not f.published or f.refuted:
        return 0.0
    return f.importance_estimate * confidence(f) * credit


def true_share(a) -> float:
    """Posterity's share for an author: who really did the work, whatever the byline says."""
    return a.work_share if a.work_share is not None else a.credit_share


def revealed_contribution(f: Finding, credit: float, unsound_weight: float = -0.5) -> float:
    """The truth (08): sound work counts in full, unsound work counts against you."""
    if not f.published:
        return 0.0
    return credit * f.importance_true * (1.0 if f.sound_true else unsound_weight)
