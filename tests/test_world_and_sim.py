import ast
from pathlib import Path

from doktorvater.engine import load_game, new_game, save_game
from doktorvater.engine.calendar import GameDate, Term
from doktorvater.engine.model import Position
from doktorvater.sim.__main__ import main as sim_main

ENGINE_DIR = Path(__file__).resolve().parent.parent / "doktorvater" / "engine"


def test_calendar_cycles_through_three_terms():
    d = GameDate(year=1810, term=Term.WINTER)
    seen = [d := d.next() for _ in range(3)]
    assert [x.term for x in seen] == [Term.SUMMER, Term.VACATION, Term.WINTER]
    assert seen[-1].year == 1811
    assert not seen[1].is_teaching


def test_new_game_fills_every_chair(content):
    state = new_game(content, 1)
    for u in state.universities.values():
        for chair in u.chairs:
            holder = state.characters[chair.holder_id]
            assert holder.position == Position.ORDINARIUS
            assert holder.discipline_id == chair.discipline_id
            assert holder.university_id == u.id
    assert state.player.name == content.scenario.founder.name


def test_generated_characters_respect_background_constraints(content):
    for seed in range(20):
        state = new_game(content, seed)
        for c in state.characters.values():
            bg = content.backgrounds[c.background]
            assert bg.religions is None or c.registered_religion in bg.religions
            assert c.registered_religion in content.name_groups[c.origin].religions
            traits = set(c.traits) | set(c.hidden_traits)
            for t in traits:
                assert content.traits[t].opposite not in traits


def test_save_and_load_file(content, tmp_path):
    state = new_game(content, 4)
    path = tmp_path / "game.json"
    save_game(state, path)
    loaded = load_game(path, content)
    assert loaded.model_dump() == state.model_dump()


def test_engine_has_no_ui_or_sim_imports():
    for py in ENGINE_DIR.glob("*.py"):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for n in names:
                assert not n.startswith(("doktorvater.ui", "doktorvater.sim", "textual")), f"{py.name}: {n}"


def test_sim_runner_writes_csv(tmp_path):
    out = tmp_path / "runs.csv"
    assert sim_main(["--games", "2", "--policy", "school_builder", "--max-terms", "6", "--out", str(out)]) == 0
    lines = out.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 3
    assert lines[0].startswith("seed,policy")
