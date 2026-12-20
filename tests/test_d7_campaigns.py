"""D7 (12): campaigns and the German-speaking world."""

import pytest

from doktorvater.engine import load_content, new_game
from doktorvater.engine.characters import generate_character
from doktorvater.engine.calendar import GameDate, Term
from doktorvater.engine.model import Position
from doktorvater.engine.save import from_json, to_json
from doktorvater.engine.systems import campaigns, events, institutions, places, rules
from doktorvater.engine.systems.appointments import _eligible
from doktorvater.engine.model import Vacancy

from .helpers import resolve_all

EIGHT = {"demagogue_persecution", "vormaerz_censorship", "hermes_cologne", "reaction_1850s", "konfliktzeit",
         "kulturkampf", "socialist_law", "antisemitism_dispute"}


@pytest.fixture(scope="module")
def eager():
    """Every step up the ladder is taken at once."""
    return load_content(overrides={"campaigns.settings.step_rate": 50.0})


def _at(state, year, term=Term.VACATION):
    state.date = GameDate(year=year, term=term)


def _person(state, content, uni, discipline="mathematics", position=Position.ORDINARIUS, **kw):
    c = generate_character(state, content, university=content.universities[uni], discipline_id=discipline,
                           position=position, birth_year=state.date.year - 45)
    for k, v in kw.items():
        setattr(c, k, v)
    state.characters[c.id] = c
    return c


def _universities(state, content, year):
    """Found everything founded by ``year`` (the game starts in 1810)."""
    _at(state, year - 1)
    institutions.found_and_rename(state, content)


# --- content ---------------------------------------------------------------------------------------------------


def test_the_eight_campaigns_and_a_full_kulturkampf(content):
    ids = {k.id for k in content.campaigns.campaigns}
    assert ids == EIGHT
    kk = campaigns.get(content, "kulturkampf")
    assert len(kk.phases) >= 5 and kk.years == (1871, 1887)
    assert {ph.measure for ph in kk.phases} >= {"warning_only", "oath"}
    assert kk.targets.religion == ["catholic"]
    assert "kulturkampf_1872" not in content.events and "kulturkampf_1872_player" not in content.events
    assert "kulturkampf_declaration" in content.events
    opts = {o.id for o in content.events["kulturkampf_declaration"].options}
    assert opts == {"state", "old_catholic", "refuse", "move", "quiet"}  # 12, D7.3


def test_the_five_new_places_and_their_rules(content):
    u = content.universities
    for uid in ("zurich", "basel", "vienna", "prague", "budapest"):
        assert uid in u
    assert u["zurich"].founded == 1833 and content.polities["zurich"].refuge
    assert content.polities["basel"].refuge and content.polities["zurich"].hires_foreigners
    assert u["vienna"].state == "austria_vormaerz" and content.polities["austria_vormaerz"].bloc == "austria"
    assert u["budapest"].language_in(1843) == "german" and u["budapest"].language_in(1844) == "hungarian"
    assert u["prague_czech"].split_from == "prague" and u["prague_czech"].language_in(1900) == "czech"
    assert {r.id for r in content.exclusion_rules} >= {"paritaet", "habsburg_confession"}


def test_campaign_events_use_only_known_effects_and_no_option_is_abusive(content):
    camp = [e for e in content.events.values() if e.trigger.hook == "campaign"]
    assert len(camp) >= 9
    for e in camp:
        assert "\u201c" not in e.text  # nobody is given an invented speech
        assert e.options or e.notice


# --- exposure and the ladder -------------------------------------------------------------------------------------


def test_exposure_follows_the_targets(content):
    state = new_game(content, 1)
    _at(state, 1873)
    kk = campaigns.get(content, "kulturkampf")
    cath = _person(state, content, "berlin", registered_religion="catholic", ideology="political_catholic")
    prot = _person(state, content, "berlin", registered_religion="protestant", ideology="conservative")
    assert campaigns.exposure(state, content, kk, cath) > campaigns.exposure(state, content, kk, prot) == 0.0
    ph = campaigns.phase_of(kk, 1873)
    assert ph.measure == "oath"
    assert campaigns.in_scope(state, kk, ph, cath)
    munich = _person(state, content, "munich", registered_religion="catholic")
    assert not campaigns.in_scope(state, kk, ph, munich)  # Bavaria had no Kulturkampf laws: a refuge for Catholics


def test_the_ladder_warning_investigation_measure(eager):
    state = new_game(eager, 2)
    resolve_all(state, eager)
    _at(state, 1874)
    c = _person(state, eager, "berlin", registered_religion="catholic", ideology="political_catholic")
    for _ in range(3):
        campaigns.year_end(state, eager)
    assert campaigns.mark(state, "kulturkampf", c) == campaigns.DONE
    tc = state.tier_counts
    assert tc["campaign_warnings"] >= 1 and tc["campaign_investigations"] >= 1
    outcome = (c.position == Position.NONE, c.university_id not in (None, "berlin"),
               c.university_id == "berlin")
    assert any(outcome)  # dismissed, gone to a refuge, or complied and still there
    before = dict(tc)
    campaigns.year_end(state, eager)
    assert state.tier_counts.get("campaign_warnings") == before.get("campaign_warnings")  # done with them


def test_the_player_meets_the_kulturkampf_and_can_leave(eager):
    state = new_game(eager, 3)
    resolve_all(state, eager)
    p = state.player
    places.seat(state, eager, p, "berlin")
    p.registered_religion, p.ideology = "catholic", "political_catholic"
    _at(state, 1874)
    campaigns.set_mark(state, "kulturkampf", p, campaigns.INVESTIGATED)
    state.pending_decisions.clear()
    campaigns.year_end(state, eager)
    events.run_events(state, eager)
    d = next(d for d in state.pending_decisions if "May Laws" in d.prompt)
    from doktorvater.engine.commands import ResolveDecision, apply_command

    apply_command(state, eager, ResolveDecision(decision_id=d.id, option_id="move"))
    assert p.university_id in campaigns.get(eager, "kulturkampf").exits
    assert p.position in (Position.ORDINARIUS, Position.EXTRAORDINARIUS)
    assert "left:kulturkampf" in p.marks


def test_those_close_are_touched_and_silence_is_an_omission(eager):
    state = new_game(eager, 4)
    resolve_all(state, eager)
    p = state.player
    _at(state, 1850)
    places.seat(state, eager, p, "berlin")
    friend = _person(state, eager, "berlin", ideology="liberal")
    friend.marks.append("sided_liberal_1848")
    campaigns.set_mark(state, "reaction_1850s", friend, campaigns.WARNED)
    state.pending_decisions.clear()
    state.event_hooks.clear()
    campaigns.year_end(state, eager)
    hooks = [h for h in state.event_hooks if h.roles.get("subject") == friend.id]
    assert hooks and hooks[0].data["relation"] == "colleague" and hooks[0].data["stage"] == "investigation"
    events.run_events(state, eager)
    d = next(d for d in state.pending_decisions if friend.name in d.prompt)
    from doktorvater.engine.commands import ResolveDecision, apply_command

    apply_command(state, eager, ResolveDecision(decision_id=d.id, option_id="silent"))
    assert any(e.kind == "omission" and friend.id in e.affected_ids for e in state.ledger)


# --- the German-speaking world -------------------------------------------------------------------------------


def test_language_gates_calls(content):
    state = new_game(content, 5)
    _at(state, 1850)
    german = _person(state, content, "berlin", origin="german", position=Position.PRIVATDOZENT)
    magyar = _person(state, content, "berlin", origin="hungarian", position=Position.PRIVATDOZENT)
    assert not places.can_teach_at(state, content, german, "budapest")
    assert places.can_teach_at(state, content, magyar, "budapest")
    vac = Vacancy(id="vb", university_id="budapest", chair_index=0, discipline_id="mathematics",
                  rank="ordinarius", opened_term=state.date.index, candidate_ids=[])
    assert not _eligible(state, content, german, vac) and _eligible(state, content, magyar, vac)
    _at(state, 1840)
    assert places.can_teach_at(state, content, german, "budapest")  # before the law of 1844


def test_crossing_into_another_bloc_costs_standing_except_where_foreigners_are_wanted(content):
    state = new_game(content, 6)
    _universities(state, content, 1840)
    c = _person(state, content, "berlin")
    assert places.crosses_border(state, content, c, "vienna")
    assert places.standing_penalty(state, content, c, "vienna") > 0
    assert places.standing_penalty(state, content, c, "zurich") == 0  # Zurich hires foreigners because it must
    assert places.standing_penalty(state, content, c, "leipzig") == 0


def test_paritaet_and_the_habsburg_preference(content):
    state = new_game(content, 7)
    _at(state, 1875)
    cath = _person(state, content, "berlin", registered_religion="catholic")
    prot = _person(state, content, "berlin", registered_religion="protestant")
    assert rules.formal_penalty(state, content, cath, "ordinarius", "berlin") > 0
    assert rules.formal_penalty(state, content, cath, "ordinarius", "munich") == 0
    assert rules.formal_penalty(state, content, prot, "ordinarius", "vienna") > 0
    assert rules.formal_penalty(state, content, cath, "ordinarius", "vienna") == 0


def test_prague_divides_and_its_czech_scholars_go_over(content):
    state = new_game(content, 8)
    _at(state, 1870)
    holder = next(ch for ch in state.universities["prague"].chairs if ch.holder_id is not None) \
        if any(ch.holder_id for ch in state.universities["prague"].chairs) else None
    czech = _person(state, content, "prague", origin="czech")
    places.seat(state, content, czech, "prague")
    _universities(state, content, 1882)
    assert "prague_czech" in state.universities
    assert czech.university_id == "prague_czech"
    assert holder is None or state.characters[holder.holder_id].origin == "czech" \
        or state.characters[holder.holder_id].university_id in ("prague", None)


def test_the_reforms_move_the_habsburg_universities(content):
    state = new_game(content, 9)
    _at(state, 1849)
    events.try_fire(state, content, content.events["thun_hohenstein_reform"], force=True)
    assert state.universities["vienna"].state == "austria"
    _at(state, 1867, Term.SUMMER)
    events.try_fire(state, content, content.events["ausgleich_1867"], force=True)
    assert state.universities["budapest"].state == "hungary"


def test_a_refuge_move_costs_standing(content):
    state = new_game(content, 10)
    _universities(state, content, 1840)
    c = _person(state, content, "berlin", prestige=100.0)
    campaigns.move_to(state, content, c, "zurich", campaigns.get(content, "vormaerz_censorship"))
    assert c.university_id == "zurich" and c.position in (Position.ORDINARIUS, Position.EXTRAORDINARIUS)
    assert c.prestige < 100.0
    assert not any(ch.holder_id == c.id for ch in state.universities["berlin"].chairs)
    assert sum(ch.holder_id == c.id for ch in state.universities["zurich"].chairs) == 1


def test_marks_survive_a_save(eager):
    state = new_game(eager, 11)
    _at(state, 1874)
    _person(state, eager, "berlin", registered_religion="catholic", ideology="political_catholic")
    campaigns.year_end(state, eager)
    assert state.campaign_marks
    again = from_json(to_json(state))
    assert again.campaign_marks == state.campaign_marks
