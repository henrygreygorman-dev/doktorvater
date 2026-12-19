"""M3: building on findings, replication, refutation, posterity and the reckoning."""

import pytest

from doktorvater.engine import (
    CommandError,
    StartReplication,
    ResolveDecision,
    StopReplication,
    apply_command,
    load_content,
    new_game,
)
from doktorvater.engine.formulas import sigmoid
from doktorvater.engine.model import Authorship, Finding, GameOver
from doktorvater.engine.systems import research, testing
from doktorvater.engine.view import player_view

from .helpers import resolve_all


def _npc(state, discipline="physics", skip=()):
    return next(
        c for c in state.living_characters()
        if c.id != state.player_character_id and c.discipline_id == discipline and c.id not in skip
    )


def _published(state, content, author, problem_id, *, sound=True, logodds=1.0):
    p = state.problems[problem_id]
    f = Finding(
        id=state.new_id("f"), problem_id=p.id, program_id=p.program_id, type=p.type,
        authors=[Authorship(character_id=author.id, credit_share=1.0)], completed_term=state.date.index,
        held=True, sound_true=sound, importance_true=2.0, confidence_logodds=logodds, importance_estimate=1.0,
        depends_on=[state.problems[r].finding_id for r in p.requires if state.problems[r].finding_id],
    )
    state.findings[f.id] = f
    research.publish(state, content, f)
    if f.in_press:  # an editor sat on it: these tests want it in print now
        state.submissions = [s for s in state.submissions if s.finding_id != f.id]
        f.in_press = False
        research.print_finding(state, content, f)
    return f


def _em_chain(state, content, *, sound=True):
    """A published needle-deflection result and the (now open) force-law problem that rests on it."""
    state.date = state.date.model_copy(update={"year": 1820})
    author = _npc(state)
    base = _published(state, content, author, "em_needle_deflection", sound=sound)
    return author, base, state.problems["em_force_law"]


def test_building_on_sound_work_raises_confidence(content):
    state = new_game(content, 1)
    _, base, force = _em_chain(state, content)
    builder = _npc(state, skip={base.authors[0].character_id})
    before = base.confidence_logodds
    assert testing.attempt_build(state, content, builder, force)
    tb = content.balance.testing
    assert base.confidence_logodds == pytest.approx(before + tb.build_success_boost)
    assert base.built_on == 1
    assert base.importance_estimate == pytest.approx(1.0 + tb.importance_drift_per_build * (2.0 - 1.0))


def test_work_resting_on_unsound_findings_can_fail_unexplained(content):
    doomed = load_content(overrides={"balance.testing.build_fail_chance": 1.0})
    state = new_game(doomed, 1)
    _, base, force = _em_chain(state, doomed, sound=False)
    builder = _npc(state, skip={base.authors[0].character_id})
    force.progress_true[builder.id] = force.difficulty
    before = base.confidence_logodds
    assert not testing.attempt_build(state, doomed, builder, force)
    assert force.progress_true[builder.id] == pytest.approx(force.difficulty * doomed.balance.testing.build_fail_progress_kept)
    assert base.confidence_logodds == pytest.approx(before - doomed.balance.testing.build_fail_penalty)
    assert base.built_on == 0


def test_replication_by_a_careful_scholar(content, monkeypatch):
    from doktorvater.engine.systems import doubt

    monkeypatch.setattr(doubt, "draw_reading", lambda state, content, c, f: 1.0)  # a careful reader gets it right
    state = new_game(content, 1)
    resolve_all(state, content)
    _, base, _ = _em_chain(state, content, sound=True)
    p = state.player
    p.stats_true.set("rigor", 20.0)  # all but certain to get the right answer
    apply_command(state, content, StartReplication(finding_id=base.id))
    assert p.replicating_finding_id == base.id
    tb = content.balance.testing
    assert tb.replication_months_min <= p.replication_months_left <= tb.replication_months_max
    needed = p.replication_months_left
    left = testing.consume_replication_months(state, {p.id: 10.0})
    assert left[p.id] == pytest.approx(10.0 - needed)  # the rest goes to research
    assert p.replication_months_left == 0
    before = base.confidence_logodds
    testing.resolve_replications(state, content)
    assert p.replicating_finding_id is None
    # D3: the reading is private until the player acts on it
    assert base.confidence_logodds == before and not base.replications
    d = next(d for d in state.pending_decisions if d.kind == "reading")
    assert "supports" in d.prompt
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id="support"))
    assert base.replications[-1].confirmed and base.replications[-1].character_id == p.id
    assert base.confidence_logodds > before
    assert p.id in base.supporters


def test_replication_rules(content):
    state = new_game(content, 1)
    resolve_all(state, content)
    mine = _published(state, content, state.player, state.player.current_problem_id)
    with pytest.raises(CommandError, match="own work"):
        apply_command(state, content, StartReplication(finding_id=mine.id))
    with pytest.raises(CommandError):
        apply_command(state, content, StopReplication())


def test_a_refutation_reopens_the_question(content):
    state = new_game(content, 1)
    resolve_all(state, content)
    author, base, force = _em_chain(state, content, sound=False)
    replicator = _npc(state, skip={author.id})
    author_before, rep_before = author.prestige, replicator.prestige
    testing.refute(state, content, base, by=replicator.id)
    assert base.refuted
    assert author.prestige < author_before
    assert replicator.prestige > rep_before
    needle = state.problems["em_needle_deflection"]
    assert not needle.closed and needle.finding_id is None  # open again
    assert state.relationship(author.id, replicator.id).friendship < 0


def test_refutation_cascades_to_dependent_work(content):
    state = new_game(content, 1)
    _, base, _ = _em_chain(state, content)
    other = _npc(state, skip={base.authors[0].character_id})
    dependent = _published(state, content, other, "em_force_law", logodds=-1.5)
    assert dependent.depends_on == [base.id]
    base.confidence_logodds = -2.0
    testing.adjust_confidence(state, content, base, -1.0)
    assert base.refuted
    assert dependent.refuted  # -1.5 - 1.0 is below the threshold too


def test_the_player_hears_about_their_refutation(content):
    state = new_game(content, 1)
    resolve_all(state, content)
    mine = _published(state, content, state.player, state.player.current_problem_id, logodds=-2.0)
    testing.adjust_confidence(state, content, mine, -1.0)
    assert mine.refuted
    assert any("refuted" in d.prompt for d in state.pending_decisions)
    v = player_view(state, content)
    assert v.findings[mine.id].refuted


def test_posterity_drift(content):
    state = new_game(content, 1)
    _, base, _ = _em_chain(state, content)
    testing.posterity_drift(state, content)
    assert base.importance_estimate == pytest.approx(1.0 + content.balance.testing.posterity_drift_per_decade * 1.0)


def test_contribution_formulas(content):
    state = new_game(content, 1)
    _, base, _ = _em_chain(state, content, sound=False)
    assert testing.revealed_contribution(base, 1.0) == pytest.approx(-0.5 * 2.0)
    assert testing.estimated_contribution(base, 1.0) == pytest.approx(1.0 * sigmoid(base.confidence_logodds))
    base.refuted = True
    assert testing.estimated_contribution(base, 1.0) == 0.0


def test_the_reckoning_appears_only_at_the_end(content):
    state = new_game(content, 1)
    resolve_all(state, content)
    mine = _published(state, content, state.player, state.player.current_problem_id, sound=False)
    assert player_view(state, content).reckoning is None
    state.game_over = GameOver(reason="time", term_index=state.date.index)
    r = player_view(state, content).reckoning
    assert r is not None
    me = next(n for n in r.lineage if n.character_id == state.player_character_id)
    assert me.revealed_contribution == pytest.approx(-0.5 * mine.importance_true)
    assert any(f.finding_id == mine.id and not f.sound for f in r.lineage_findings)
