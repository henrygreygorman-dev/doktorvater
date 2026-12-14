"""Drive the Textual UI headlessly through a few turns."""

import ast
import asyncio
from pathlib import Path

from textual.widgets import Button, DataTable

from doktorvater.engine import Session
from doktorvater.ui.app import DecisionScreen, DoktorvaterApp

UI_DIR = Path(__file__).resolve().parent.parent / "doktorvater" / "ui"
ALLOWED_ENGINE_IMPORTS = {"doktorvater.engine", "doktorvater.engine.view", "doktorvater.engine.model"}
FORBIDDEN_NAMES = {"GameState", "new_game", "advance_term", "load_game", "save_game", "player_view"}


def test_ui_only_talks_to_session_view_and_commands():
    for py in UI_DIR.glob("*.py"):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("doktorvater.engine"):
                assert node.module in ALLOWED_ENGINE_IMPORTS, f"{py.name}: {node.module}"
                for alias in node.names:
                    assert alias.name not in FORBIDDEN_NAMES, f"{py.name}: {alias.name}"
            if isinstance(node, ast.Attribute):
                assert node.attr != "_state", f"{py.name} reaches into the session's state"


def test_play_a_few_terms(tmp_path, content):
    async def run():
        session = Session.new(1, content)
        app = DoktorvaterApp(session, save_path=tmp_path / "save.json")
        async with app.run_test(size=(160, 50)) as pilot:
            await pilot.pause(0.3)
            # The game opens by asking the founder to pick a problem.
            assert isinstance(app.screen, DecisionScreen)
            await pilot.click("#opt-0")
            await pilot.pause()
            assert not isinstance(app.screen, DecisionScreen)
            assert session.view().player.current_problem_id is not None

            for _ in range(6):
                if isinstance(app.screen, DecisionScreen):
                    await pilot.click("#opt-0")
                else:
                    await pilot.press("n")
                await pilot.pause()
            assert session.view().date.index > content.scenario.start_year * 3

            problems = app.query_one("#problems", DataTable)
            assert problems.row_count > 0

            while isinstance(app.screen, DecisionScreen):
                await pilot.click("#opt-0")
                await pilot.pause()
            await pilot.press("s")
            await pilot.pause()
            assert (tmp_path / "save.json").exists()
            assert app.query_one("#rush", Button) is not None

    asyncio.run(run())
