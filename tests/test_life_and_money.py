"""M1: the time budget, money, aging and death."""

import pytest

from doktorvater.engine import new_game
from doktorvater.engine.calendar import Term
from doktorvater.engine.model import ActionType, Position
from doktorvater.engine.systems import economy, lifecycle, students
from doktorvater.engine.systems.budget import compute_budget

from .helpers import play, resolve_all

A = ActionType


def test_founder_budget(content):
    state = new_game(content, 1)
    p = state.player  # Sitzfleisch 14, Forbearance 5, ordinarius, teaching term
    b = compute_budget(p, content, state.date, has_students=False)
    assert b.total_months == pytest.approx(2 + 0.2 * 14)
    assert b.scutwork_multiplier == pytest.approx(1.5 - 0.05 * 5)
    assert b.teaching_months == pytest.approx(1.0)
    remaining = b.total_months - 1.0 * b.scutwork_multiplier
    scut_budget = remaining * sum(p.allocation[a] for a in (A.LECTURE, A.FUNDRAISE, A.CULTIVATE, A.CORRESPOND, A.ADMINISTRATION))
    assert b.slipped_months == pytest.approx(scut_budget * 0.15)
    # No students: advising time goes to research.
    assert b.months[A.ADVISE] == 0.0
    total_budget = b.months[A.RESEARCH] + b.months[A.READ] + sum(
        b.months[a] * b.scutwork_multiplier for a in (A.LECTURE, A.FUNDRAISE, A.CULTIVATE, A.CORRESPOND, A.ADMINISTRATION)
    )
    assert total_budget == pytest.approx(remaining)


def test_vacation_has_no_teaching(content):
    state = new_game(content, 1)
    vacation = state.date.model_copy(update={"term": Term.VACATION})
    b = compute_budget(state.player, content, vacation, has_students=False)
    assert b.teaching_months == 0.0


def test_debt_costs_work_months(content):
    state = new_game(content, 1)
    p = state.player
    normal = compute_budget(p, content, state.date, has_students=False).total_months
    p.money = -100
    worried = compute_budget(p, content, state.date, has_students=False).total_months
    assert worried == pytest.approx(normal * (1 - content.balance.money.debt_work_penalty))


def test_money_moves_by_income_minus_need(content):
    state = new_game(content, 1)
    p = state.player
    b = compute_budget(p, content, state.date, has_students=False)
    income, need = economy.term_income_and_need(state, content, p, b)
    before = p.money
    economy.apply_actions_and_money(state, content, {p.id: b})
    assert p.money == pytest.approx(before + income - need, abs=0.01)
    # Ordinarius aged 35: the family part has ramped 7/12 of the way from 28 to 40.
    assert need == pytest.approx((3200 + 1500 * 7 / 12) / 3)
    assert income > (4000 / 3)  # salary plus lecture fees


def test_aging_happens_at_year_end(content):
    state = new_game(content, 1)
    p = state.player  # age 35: rigor grows, insight flat
    rigor0, insight0 = p.stats_true.rigor, p.stats_true.insight
    lifecycle.year_end(state, content)  # winter term: nothing
    assert p.stats_true.rigor == rigor0
    state.date = state.date.model_copy(update={"term": Term.VACATION})
    lifecycle.year_end(state, content)
    assert p.stats_true.rigor == pytest.approx(rigor0 + 0.2)
    assert p.stats_true.insight == insight0


def test_very_old_characters_die(content):
    state = new_game(content, 1)
    npc = next(c for c in state.living_characters() if c.id != state.player_character_id)
    npc.birth_year = 1600
    lifecycle.mortality(state, content)
    assert not npc.alive


def test_player_death_without_heirs_ends_the_game(content):
    state = new_game(content, 1)
    resolve_all(state, content)
    state.player.birth_year = 1600
    play(state, content, 1)
    assert state.game_over is not None and state.game_over.reason == "extinction"
    assert not state.player.alive


def test_old_ordinarii_retire(content):
    state = new_game(content, 1)
    olds = [c for c in state.living_characters() if c.id != state.player_character_id][:3]
    for c in olds:
        c.birth_year = 1810 - 80
    state.date = state.date.model_copy(update={"term": Term.VACATION})
    for _ in range(40):
        lifecycle.year_end(state, content)
    assert all(c.position == Position.EMERITUS for c in olds if c.alive)


def test_an_ended_game_leaves_nothing_to_decide(content, monkeypatch):
    """A decision opened in the term the game ends could never be answered (every command is refused after the
    end), so it would sit over the Reckoning for good."""
    from doktorvater.engine import turn
    from doktorvater.engine.decisions import open_decision
    from doktorvater.engine.model import DecisionOption, GameOver
    from doktorvater.engine.view import player_view

    state = new_game(content, 1)
    resolve_all(state, content)

    def last_phase(ctx):
        open_decision(ctx.state, "recruit", "Candidates for doctoral work", [DecisionOption(id="none", label="None")],
                      character_id=ctx.state.player_character_id)
        ctx.state.game_over = GameOver(reason="extinction", term_index=ctx.state.date.index)

    monkeypatch.setattr(turn, "PHASES", (last_phase,))
    turn.advance_term(state, content)
    assert state.game_over is not None and not state.pending_decisions
    # an older save that still holds one: the view shows none
    open_decision(state, "recruit", "Candidates", [DecisionOption(id="none", label="None")],
                  character_id=state.player_character_id)
    assert player_view(state, content).pending_decisions == []
