"""D3 (12): flaw types, noticing, readings, the five choices, attacks in two stages, NPC rarity, programs."""

import statistics

import pytest

from doktorvater.engine import ResolveDecision, StartReplication, apply_command, new_game
from doktorvater.engine.model import Authorship, Finding
from doktorvater.engine.save import from_json, to_json
from doktorvater.engine.systems import doubt, paradigms, research, testing
from doktorvater.engine.view import player_view

from .helpers import resolve_all


def _npc(state, discipline="physics", skip=()):
    return next(c for c in state.living_characters()
                if c.id != state.player_character_id and c.discipline_id == discipline and c.id not in skip)


def _published(state, content, author, problem_id, *, sound=True, importance=8.0, flaw="calculation"):
    p = state.problems[problem_id]
    f = Finding(
        id=state.new_id("f"), problem_id=p.id, program_id=p.program_id, type=p.type,
        authors=[Authorship(character_id=author.id, credit_share=1.0)], completed_term=state.date.index,
        held=True, sound_true=sound, importance_true=importance, confidence_logodds=1.0,
        importance_estimate=importance, flaw=None if sound else flaw,
    )
    state.findings[f.id] = f
    research.publish(state, content, f)
    if f.in_press:  # an editor sat on it: these tests want it in print now
        state.submissions = [s for s in state.submissions if s.finding_id != f.id]
        f.in_press = False
        research.print_finding(state, content, f)
    return f


def _setup(content, sound=True, seed=1, **kw):
    state = new_game(content, seed)
    resolve_all(state, content)
    state.date = state.date.model_copy(update={"year": 1820})
    author = _npc(state)
    f = _published(state, content, author, "em_needle_deflection", sound=sound, **kw)
    return state, author, f


def test_unsound_findings_get_a_flaw_and_programs_a_core(content):
    state = new_game(content, 3)
    resolve_all(state, content)
    from tests.helpers import play

    play(state, content, 30)
    fs = list(state.findings.values())
    assert fs
    assert all((f.flaw is None) == f.sound_true for f in fs)
    assert all(f.flaw in content.doubt.sensitivity for f in fs if f.flaw)
    assert any(f.core for f in fs) and any(not f.core for f in fs)


def test_rigor_catches_calculation_errors_and_insight_without_rigor_raises_false_alarms(content):
    hits = {"careful": 0, "sloppy": 0}
    false = {"careful": 0, "paranoid": 0}
    for seed in range(100):
        state, author, bad = _setup(content, sound=False, seed=seed, flaw="calculation")
        reader = _npc(state, skip={author.id})
        for kind, rig, ins in (("careful", 18, 8), ("sloppy", 6, 8)):
            reader.stats_true.set("rigor", rig)
            reader.stats_true.set("insight", ins)
            state.doubts.clear()
            if doubt.notice(state, content, reader, bad, "read", 0.5):
                hits[kind] += 1
        bad.sound_true, bad.flaw = True, None
        for kind, rig, ins in (("careful", 18, 6), ("paranoid", 6, 18)):
            reader.stats_true.set("rigor", rig)
            reader.stats_true.set("insight", ins)
            state.doubts.clear()
            if doubt.notice(state, content, reader, bad, "read", 0.5):
                false[kind] += 1
    assert hits["careful"] > hits["sloppy"] * 1.5
    assert false["paranoid"] > false["careful"]
    assert hits["careful"] > false["careful"] * 3


def test_readings_are_consistent_and_biased(content):
    state, author, f = _setup(content, sound=True)
    reader = _npc(state, skip={author.id})
    reader.stats_true.set("rigor", 14)
    sound = [doubt.draw_reading(state, content, reader, f) for _ in range(400)]
    f.sound_true = False
    unsound = [doubt.draw_reading(state, content, reader, f) for _ in range(400)]
    b = doubt.bias(state, content, reader, f)
    assert statistics.mean(sound) == pytest.approx(1.0 + b, abs=0.15)
    assert statistics.mean(unsound) == pytest.approx(-1.0 + b, abs=0.15)
    assert statistics.stdev(sound) == pytest.approx(doubt.reading_sigma(state, content, reader, f), rel=0.15)
    # hostility pulls toward "against"
    state.relationship(author.id, reader.id).friendship = -80
    assert doubt.bias(state, content, reader, f) < b
    assert doubt.band(1.5) == "strongly supports" and doubt.band(-1.5) == "strongly against"


def test_no_attack_without_a_reason_to_doubt(content):
    state, author, f = _setup(content, sound=False)
    npc = _npc(state, skip={author.id})
    assert doubt.can_attack(content, None) is not None
    d = doubt.add_doubt(state, content, npc, f, 0.1, "read")
    assert doubt.can_attack(content, d) is not None
    n = len(state.attacks)
    doubt.act(state, content, npc, f, "attack_full")  # refused: the flag is too weak
    assert len(state.attacks) == n
    d.reading_sum, d.reading_n = -0.2, 1  # a reading that is no reason either
    doubt.npc_decide(state, content, npc, f, d)
    assert len(state.attacks) == n
    d.strength = 1.0
    assert doubt.can_attack(content, d) is None


def test_the_players_replication_gives_a_band_and_five_choices(content):
    state, author, f = _setup(content, sound=False)
    p = state.player
    p.discipline_id = "physics"
    apply_command(state, content, StartReplication(finding_id=f.id))
    p.replication_months_left = 0
    testing.resolve_replications(state, content)
    dec = next(d for d in state.pending_decisions if d.kind == doubt.READING)
    assert any(w in dec.prompt for _, w in doubt.BANDS)
    ids = {o.id for o in dec.options}
    assert {"sit", "support", "qualified", "letter", "hand", "attack_query", "attack_correction", "attack_full"} <= ids
    assert player_view(state, content).findings[f.id].my_doubt.startswith("Your replication")
    apply_command(state, content, ResolveDecision(decision_id=dec.id, option_id="sit"))
    assert doubt.doubt_of(state, f, p).acted == "sit"


def test_support_has_diminishing_returns_and_shares_the_fall(content):
    state, author, f = _setup(content, sound=False)
    a, b = _npc(state, skip={author.id}), None
    b = _npc(state, skip={author.id, a.id})
    pa, pb = a.prestige, b.prestige
    doubt.support(state, content, a, f)
    doubt.support(state, content, b, f)
    assert a.prestige - pa > b.prestige - pb > 0
    before = a.prestige
    testing.refute(state, content, f, by=None)
    assert a.prestige < before


def test_sitting_on_a_clear_failure_is_an_omission(content):
    state, author, f = _setup(content, sound=False, importance=9.0)
    d = doubt.add_doubt(state, content, state.player, f, 1.0, "replication")
    d.reading_sum, d.reading_n = -1.5, 1
    doubt.sit(state, content, state.player, f, d)
    assert any(e.source_event_id == "sat_on_reading" for e in state.ledger)


def test_attacks_resolve_in_two_stages(content, monkeypatch):
    state, author, f = _setup(content, sound=True)
    atk = _npc(state, skip={author.id})
    monkeypatch.setattr(doubt, "persuasion", lambda *a, **k: 10.0)  # the field is persuaded...
    doubt.attack(state, content, atk, f, "full", strength=1.0)
    assert f.refuted and state.attacks[-1].persuaded
    # ... wrongly: years later the question is answered again, soundly, and the result comes back
    g = _published(state, content, _npc(state, skip={author.id, atk.id}), "em_needle_deflection", sound=True)
    state.problems[f.problem_id].finding_id = g.id
    state.date = state.date.model_copy(update={"year": 1840})
    content_rehab = content.doubt.settings.model_copy(update={"rehab_chance": 1.0})
    monkeypatch.setattr(doubt, "settings", lambda c: content_rehab)
    before = atk.prestige
    doubt._rehabilitate(state, content)
    assert f.rehabilitated and atk.prestige < before
    assert any(e.source_event_id == "wrong_attack" and e.character_id == atk.id for e in state.ledger)


def test_the_unheeded_are_credited_when_the_finding_falls(content, monkeypatch):
    state, author, f = _setup(content, sound=False)
    atk = _npc(state, skip={author.id})
    monkeypatch.setattr(doubt, "persuasion", lambda *a, **k: -10.0)
    before = atk.prestige
    doubt.attack(state, content, atk, f, "correction", strength=1.0)
    assert atk.prestige < before and not state.attacks[-1].persuaded
    state.date = state.date.model_copy(update={"year": 1825})
    testing.refute(state, content, f, by=None)
    low = atk.prestige
    doubt._vindicate(state, content)
    assert atk.prestige > low and state.attacks[-1].settled


def test_the_player_answers_an_attack_on_their_work(content, monkeypatch):
    state = new_game(content, 1)
    resolve_all(state, content)
    p = state.player
    pid = next(k for k, q in state.problems.items() if q.discipline_id == p.discipline_id and not q.requires)
    f = _published(state, content, p, pid, sound=True)
    atk = _npc(state, discipline=p.discipline_id)
    monkeypatch.setattr(doubt, "persuasion", lambda *a, **k: -10.0)
    doubt.attack(state, content, atk, f, "query", strength=0.8)
    dec = next(d for d in state.pending_decisions if d.kind == doubt.ATTACKED)
    assert {o.id for o in dec.options} == {"concede", "reply", "patch", "counter", "ignore"}
    apply_command(state, content, ResolveDecision(decision_id=dec.id, option_id="patch"))
    assert f.patched == 1


def test_a_private_letter_to_the_player(content):
    state = new_game(content, 1)
    resolve_all(state, content)
    p = state.player
    pid = next(k for k, q in state.problems.items() if q.discipline_id == p.discipline_id and not q.requires)
    f = _published(state, content, p, pid, sound=False)
    w = _npc(state, discipline=p.discipline_id)
    doubt.letter(state, content, w, f)
    dec = next(d for d in state.pending_decisions if d.kind == doubt.LETTER)
    apply_command(state, content, ResolveDecision(decision_id=dec.id, option_id="concede"))
    assert f.refuted


def test_latent_doubt_comes_out_in_a_wave(content):
    state, author, f = _setup(content, sound=False)
    holders = [c for c in state.living_characters() if c.discipline_id == "physics" and c.id != author.id
               and c.id != state.player_character_id and c.position.value in ("privatdozent", "extraordinarius", "ordinarius")]
    for c in holders[:6]:
        doubt.add_doubt(state, content, c, f, 1.0, "read").acted = "sit"
    assert doubt.latent_doubt(state, f.program_id) >= content.doubt.settings.cascade_latent
    n = 0
    for _ in range(20):
        n = doubt.release(state, content, f.program_id, "a test")
        if n:
            break
    assert n >= 1 and all(a.cascade for a in state.attacks)
    assert any(e.kind == "cascade" for e in state.log)
    assert doubt.release(state, content, f.program_id, "again") == 0  # not twice in a decade


def test_anomalies_feed_the_strain(content):
    state, author, f = _setup(content, sound=False)
    pd = next(pd for pd in content.paradigms.values() if f.program_id in paradigms.programs_of(content, pd.id))
    before = paradigms.compute_strain(state, content, pd)
    doubt.add_anomaly(state, content, f.program_id, 10.0)
    assert paradigms.compute_strain(state, content, pd) > before


def test_doubts_survive_a_save(content):
    state, author, f = _setup(content, sound=False)
    doubt.add_doubt(state, content, state.player, f, 0.8, "read")
    again = from_json(to_json(state))
    assert again.doubts == state.doubts


def test_a_careful_scholar_catches_their_own_error(content):
    from doktorvater.engine.systems.research import open_publish_or_hold

    caught = 0
    for seed in range(20):
        state = new_game(content, seed)
        resolve_all(state, content)
        p = state.player
        p.stats_true.set("rigor", 20)
        pid = next(k for k, q in state.problems.items() if q.discipline_id == p.discipline_id and not q.requires)
        q = state.problems[pid]
        f = Finding(id=state.new_id("f"), problem_id=pid, program_id=q.program_id, type=q.type,
                    authors=[Authorship(character_id=p.id, credit_share=1.0)], completed_term=state.date.index,
                    held=True, sound_true=False, importance_true=3.0, confidence_logodds=1.0, importance_estimate=3.0,
                    flaw="calculation")
        state.findings[f.id] = f
        open_publish_or_hold(state, content, f)
        dec = state.pending_decisions[-1]
        if any(o.id == "rework" for o in dec.options):
            caught += 1
            apply_command(state, content, ResolveDecision(decision_id=dec.id, option_id="rework"))
            assert f.withdrawn and not f.held and q.progress_true[p.id] > 0
    assert caught >= 12
