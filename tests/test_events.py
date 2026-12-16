"""M5: events, the ledger, shattering events, exclusion rules, prejudice."""

import pytest

from doktorvater.engine import ResolveDecision, apply_command, new_game, player_view
from doktorvater.engine.calendar import GameDate, Term
from doktorvater.engine.characters import generate_character
from doktorvater.engine.model import GameOver, Position
from doktorvater.engine.systems import events as E
from doktorvater.engine.systems import rules



def _at(state, year, term):
    state.date = GameDate(year=year, term=term)


def _person(state, content, uni_id, position, *, age=40, discipline=None, **fields):
    c = generate_character(
        state, content, university=content.universities[uni_id],
        discipline_id=discipline or state.player.discipline_id, position=position, birth_year=state.date.year - age,
    )
    for k, v in fields.items():
        setattr(c, k, v)
    state.characters[c.id] = c
    return c


def _student_of(state, content, advisor, uni_id, **fields):
    s = _person(state, content, uni_id, Position.STUDENT, age=22, **fields)
    s.advisor_ids = [advisor.id]
    s.chosen_by_player = advisor.id == state.player_character_id
    return s


def _resolve(state, content, kind, option):
    d = next(d for d in state.pending_decisions if d.kind == kind)
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id=option))
    return d


# --- content -------------------------------------------------------------------------------------------------


def test_every_event_text_formats(content):
    """Each text and option label formats with its roles filled: no unknown {placeholders}."""
    state = new_game(content, 3)
    people = sorted(c.id for c in state.characters.values() if c.alive)
    finding_id = "f-test"
    from doktorvater.engine.model import Finding  # noqa: F401  (only to show findings are role values too)
    for ev in content.events.values():
        roles = {}
        for i, (name, rd) in enumerate(ev.roles.items()):
            roles[name] = people[i % len(people)]
        data = {"vacancy_id": "v1", "university": "goettingen", "chair": "the chair of mathematics",
                "finding_importance": 1.0}
        ctx = E.Ctx(ev, roles, data, state.player_character_id)
        has_finding_role = any(rd.select == "lineage_finding" for rd in ev.roles.values())
        if has_finding_role:
            continue  # formatted against real findings in test_vindication
        E.fmt(state, content, ev.text, ctx)
        for o in ev.options:
            E.fmt(state, content, o.label, ctx)
    assert finding_id  # keeps the import note honest


def test_shattering_events_have_no_options(content):
    shattering = [ev for ev in content.events.values() if ev.shattering]
    assert {ev.id for ev in shattering} >= {"barricades_berlin_1848", "fallen_1870"}
    assert all(not ev.options for ev in shattering)


# --- the Göttingen Seven, the ledger -----------------------------------------------------------------------


def test_goettingen_seven_asks_the_player_and_records_an_omission(content):
    state = new_game(content, 5)
    p = state.player
    p.university_id, p.position = "goettingen", Position.ORDINARIUS
    _at(state, 1837, Term.VACATION)
    E.run_events(state, content)
    d = next(d for d in state.pending_decisions if d.kind == E.EVENT)
    assert d.payload["title"] == "The Göttingen Seven"
    assert {o.id for o in d.options} == {"sign", "abstain"}
    assert d.payload["npc_choice"] in {"sign", "abstain"}
    _resolve(state, content, E.EVENT, "abstain")
    mine = [e for e in state.ledger if e.character_id == p.id]
    assert [e.kind for e in mine] == ["omission"]
    assert "Göttingen Seven" in mine[0].text and "1837" in mine[0].text


def test_events_fire_once(content):
    state = new_game(content, 5)
    p = state.player
    p.university_id, p.position = "goettingen", Position.ORDINARIUS
    _at(state, 1837, Term.VACATION)
    E.run_events(state, content)
    n = len(state.pending_decisions)
    E.run_events(state, content)
    assert len(state.pending_decisions) == n


def test_ledger_reaches_the_reckoning_only_at_game_over(content):
    state = new_game(content, 5)
    p = state.player
    E.add_ledger(state, p, "act", "Signed something, 1880.", [], revealed=False)
    assert player_view(state, content).reckoning is None
    state.game_over = GameOver(reason="time", term_index=state.date.index)
    r = player_view(state, content).reckoning
    node = next(n for n in r.lineage if n.character_id == p.id)
    assert [e.text for e in node.ledger] == ["Signed something, 1880."]  # hidden entries too: posterity sees all


def test_ledger_never_nets_against_contribution(content):
    state = new_game(content, 5)
    p = state.player
    state.game_over = GameOver(reason="time", term_index=state.date.index)
    before = player_view(state, content).reckoning
    E.add_ledger(state, p, "act", "Did a terrible thing.", [], magnitude=100.0)
    after = player_view(state, content).reckoning
    assert after.lineage_score_revealed == before.lineage_score_revealed
    assert after.lineage_score_estimated == before.lineage_score_estimated


# --- shattering ------------------------------------------------------------------------------------------------


def _barricades(state, content):
    p = state.player
    p.university_id, p.position = "berlin", Position.ORDINARIUS
    _at(state, 1848, Term.SUMMER)
    victim = _student_of(state, content, p, "berlin", sex="male")
    ev = content.events["barricades_berlin_1848"]
    assert E._role_matches(state, content, ev.roles["victim"], victim.id)
    E.fire(state, content, ev, E.Ctx(ev, {"victim": victim.id, "mourner": p.id}, {}, p.id))
    return victim


def test_shattering_kills_and_interrupts(content):
    state = new_game(content, 9)
    victim = _barricades(state, content)
    assert not victim.alive
    d = next(d for d in state.pending_decisions if d.kind == E.SHATTERING)
    assert [o.id for o in d.options] == [E.SEEN, E.LOOKED_AWAY]  # the same Continue, read or not
    assert victim.name in d.prompt
    assert d.payload["looked_away_seconds"] > 0
    assert any(m.stat == "sitzfleisch" for m in state.player.modifiers)  # the advisor grieves


def test_looking_away_is_logged_and_nothing_else(content):
    state = new_game(content, 9)
    _barricades(state, content)
    ledger_before = list(state.ledger)
    _resolve(state, content, E.SHATTERING, E.LOOKED_AWAY)
    assert state.log[-1].text == "You looked away."
    assert state.ledger == ledger_before


def test_reading_it_logs_nothing(content):
    state = new_game(content, 9)
    _barricades(state, content)
    n = len(state.log)
    _resolve(state, content, E.SHATTERING, E.SEEN)
    assert len(state.log) == n


def test_investment_prefers_the_players_own(content):
    state = new_game(content, 9)
    p = state.player
    mine = _student_of(state, content, p, p.university_id)
    mine.months_advised_by_player = 12
    stranger = _person(state, content, p.university_id, Position.STUDENT, age=22)
    assert E.investment(state, content, mine) > E.investment(state, content, stranger) + 2


def test_modifiers_expire(content):
    from doktorvater.engine.systems import lifecycle

    state = new_game(content, 9)
    p = state.player
    before = p.stats_true.sitzfleisch
    E.set_stat(state, content, p, "sitzfleisch", -2, terms=2)
    assert p.stats_true.sitzfleisch == pytest.approx(before - 2)
    for _ in range(3):
        _at(state, state.date.next().year, state.date.next().term)
        lifecycle.expire_modifiers(state, content)
    assert p.stats_true.sitzfleisch == pytest.approx(before)
    assert not p.modifiers


# --- NPCs choose --------------------------------------------------------------------------------------------------


def test_antisemitism_dispute_npcs_choose_by_temperament(content):
    state = new_game(content, 11)
    _at(state, 1880, Term.VACATION)
    ev = content.events["antisemitism_dispute_1880"]
    bigot = _person(state, content, "berlin", Position.ORDINARIUS, traits=["antisemite"], ideology="conservative")
    jewish = _person(state, content, "berlin", Position.ORDINARIUS, origin="german_jewish", registered_religion="jewish",
                     traits=[], hidden_traits=[])
    assert E.npc_choose_deterministic(state, content, ev, bigot).id == "treitschke"
    available = {o.id for o in E._available(state, content, ev, jewish)}
    assert "treitschke" not in available


def test_lending_your_name_is_an_act_naming_those_affected(content):
    state = new_game(content, 11)
    p = state.player
    p.position = Position.ORDINARIUS
    p.origin = "german"
    _at(state, 1880, Term.VACATION)  # (before anyone is born for this test)
    s = _student_of(state, content, p, p.university_id, origin="german_jewish", registered_religion="jewish")
    s.affinity_to_advisor = 60
    ev = content.events["antisemitism_dispute_1880"]
    E.fire(state, content, ev, E.Ctx(ev, {}, {}, p.id))
    _resolve(state, content, E.EVENT, "treitschke")
    entry = next(e for e in state.ledger if e.character_id == p.id)
    assert entry.kind == "act"
    assert s.id in entry.affected_ids
    assert s.affinity_to_advisor < 60


# --- exclusion rules -----------------------------------------------------------------------------------------------


def test_women_barred_from_matriculation_until_the_polity_opens(content):
    state = new_game(content, 13)
    w = _person(state, content, "heidelberg", Position.NONE, age=20, sex="female")
    _at(state, 1850, Term.WINTER)
    assert rules.blocking_rule(state, content, w, "enrollment", "heidelberg") is not None
    _at(state, 1901, Term.WINTER)  # Baden admitted women in 1900
    assert rules.blocking_rule(state, content, w, "enrollment", "heidelberg") is None
    assert rules.blocking_rule(state, content, w, "enrollment", "berlin") is not None
    assert rules.blocking_rule(state, content, w, "posts", "heidelberg") is not None


def test_formal_penalty_for_jewish_professors_declines_over_time(content):
    state = new_game(content, 13)
    j = _person(state, content, "berlin", Position.PRIVATDOZENT, registered_religion="jewish", origin="german_jewish")
    _at(state, 1840, Term.WINTER)
    early = rules.formal_penalty(state, content, j, "ordinarius", "berlin")
    _at(state, 1880, Term.WINTER)
    late = rules.formal_penalty(state, content, j, "ordinarius", "berlin")
    assert early > late > 0
    j.registered_religion = "protestant"  # baptism lifts the formal penalty...
    assert rules.formal_penalty(state, content, j, "ordinarius", "berlin") == 0


def test_prejudice_follows_origin_not_religion(content):
    state = new_game(content, 13)
    bigot = _person(state, content, "berlin", Position.ORDINARIUS, traits=["antisemite"], hidden_traits=[])
    j = _person(state, content, "berlin", Position.PRIVATDOZENT, registered_religion="protestant", origin="german_jewish")
    other = _person(state, content, "berlin", Position.PRIVATDOZENT, origin="german")
    assert rules.estimate_bias(content, bigot, j) < 0  # ...but not the prejudice
    assert rules.estimate_bias(content, bigot, other) == 0
    assert rules.vote_penalty(content, [bigot], j) > 0


def test_hidden_prejudice_is_invisible_to_the_player_but_still_votes(content):
    state = new_game(content, 13)
    bigot = _person(state, content, "berlin", Position.ORDINARIUS, traits=[], hidden_traits=["antisemite"])
    j = _person(state, content, "berlin", Position.PRIVATDOZENT, origin="german_jewish")
    assert rules.vote_penalty(content, [bigot], j, visible_only=True) == 0
    assert rules.vote_penalty(content, [bigot], j) > 0


def test_petitions_spend_prestige(content):
    state = new_game(content, 13)
    p = state.player
    p.prestige = 100
    petition = next(r for r in content.exclusion_rules if r.id == "women_matriculation").petition
    rules.petition_succeeds(state, p, petition)
    assert p.prestige == pytest.approx(100 - petition.prestige)


def test_antisemite_trait_never_given_to_jewish_characters(content):
    state = new_game(content, 17)
    for _ in range(300):
        c = _person(state, content, "berlin", Position.STUDENT, age=20)
        if c.origin == "german_jewish":
            assert "antisemite" not in c.traits + c.hidden_traits


# --- world events ---------------------------------------------------------------------------------------------------


def test_annexation_moves_goettingen_to_prussia(content):
    state = new_game(content, 19)
    _at(state, 1866, Term.VACATION)
    E.run_events(state, content)
    assert state.universities["goettingen"].state == "prussia"
    assert state.universities["marburg"].state == "prussia"


def test_althoff_flag_spans_his_tenure(content):
    state = new_game(content, 19)
    _at(state, 1882, Term.WINTER)
    E.run_events(state, content)
    assert state.has_flag("althoff_era")
    _at(state, 1907, Term.WINTER)
    E.run_events(state, content)
    assert not state.has_flag("althoff_era")


# --- determinism ------------------------------------------------------------------------------------------------------


def _through_1848(content, seed):
    from .helpers import play

    state = new_game(content, seed)
    p = state.player
    p.university_id, p.position = "berlin", Position.ORDINARIUS
    _at(state, 1847, Term.WINTER)
    return play(state, content, 15)


def test_events_are_deterministic_and_saves_keep_the_ledger(content):
    from doktorvater.engine import to_json
    from doktorvater.engine.save import from_json

    a, b = _through_1848(content, 22), _through_1848(content, 22)
    assert to_json(a) == to_json(b)
    assert any(e.kind == "event" for e in a.log)
    E.add_ledger(a, a.player, "omission", "Kept quiet.", [], revealed=False)
    again = from_json(to_json(a))
    assert again.ledger == a.ledger
    assert to_json(again) == to_json(a)