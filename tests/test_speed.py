"""Speed machinery (docs/09 "Performance"): the world index, cheap constructors and parallel balance runs give
exactly what the slow ways give."""

from doktorvater.engine import new_game
from doktorvater.engine.model import Position, Relationship, _new_relationship
from doktorvater.engine.save import to_json
from doktorvater.engine.turn import advance_term
from doktorvater.sim.parallel import rows

from .helpers import resolve_all


def _brute_living(state):
    return [state.characters[k] for k in sorted(state.characters) if state.characters[k].alive]


def test_world_index_matches_a_full_scan(content):
    state = new_game(content, 5)
    for _ in range(30):
        resolve_all(state, content)
        advance_term(state, content)
        living = _brute_living(state)
        assert state.living_characters() == living
        for uid in sorted(state.universities)[:4]:
            want = [c for c in living if c.university_id == uid
                    and c.position in (Position.ORDINARIUS, Position.EXTRAORDINARIUS)]
            assert state.living_at(uid, Position.ORDINARIUS, Position.EXTRAORDINARIUS) == want
        assert state.living_in(Position.PRIVATDOZENT) == [c for c in living if c.position == Position.PRIVATDOZENT]


def test_world_index_follows_removals_and_moves(content):
    state = new_game(content, 2)
    resolve_all(state, content)
    state.living_characters()  # build the index
    some = [c for c in state.living_characters() if c.position == Position.ORDINARIUS][:3]
    del state.characters[some[0].id]
    some[1].university_id = "leipzig" if some[1].university_id != "leipzig" else "berlin"
    some[2].death_year = state.date.year
    assert state.living_characters() == _brute_living(state)
    assert some[1] in state.living_at(some[1].university_id, Position.ORDINARIUS)


def test_fast_relationship_is_a_default_relationship():
    a, b = _new_relationship(), Relationship()
    assert a == b and a.model_dump() == b.model_dump() and a.model_fields_set == b.model_fields_set
    assert set(a.__dict__) == set(Relationship.model_fields)
    a.history.append("x")
    assert _new_relationship().history == []


def test_index_reset_does_not_change_the_game(content):
    a, b = new_game(content, 4), new_game(content, 4)
    for _ in range(16):
        for st in (a, b):
            resolve_all(st, content)
        b._world = None
        advance_term(a, content)
        advance_term(b, content)
    assert to_json(a) == to_json(b)


def test_parallel_balance_runs_match_sequential():
    seq = list(rows({}, [1, 2], "cautious", 6, jobs=1))
    par = list(rows({}, [1, 2], "cautious", 6, jobs=2))
    assert seq == par
