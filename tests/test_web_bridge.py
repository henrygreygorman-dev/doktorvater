"""The browser bridge: JSON in and out, only the player view, incremental log, saves."""

from __future__ import annotations

import io
import json
import zipfile

import pytest

from doktorvater.web.__main__ import engine_archive
from doktorvater.web.bridge import WebGame


@pytest.fixture(scope="module")
def game(content) -> WebGame:
    g = WebGame(content)
    g.new(5)
    return g


def _keys(obj, out: set[str]) -> set[str]:
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.add(k)
            _keys(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _keys(v, out)
    return out


def _settle(g: WebGame) -> None:
    """Resolve pending decisions with their first enabled option."""
    for _ in range(50):
        v = json.loads(g.view())
        if not v["pending_decisions"]:
            return
        d = v["pending_decisions"][0]
        opt = next((o for o in d["options"] if o["enabled"]), d["options"][0])
        assert json.loads(g.command(json.dumps({"type": "resolve_decision", "decision_id": d["id"], "option_id": opt["id"]})))["ok"]


def test_view_has_no_hidden_fields(content):
    g = WebGame(content)
    g.new(11)
    _settle(g)
    g.advance(6)
    keys = _keys(json.loads(g.view()), set())
    assert not [k for k in keys if k.endswith("_true") or k.startswith("hidden_")]


def test_log_is_sent_once(content):
    g = WebGame(content)
    first = json.loads(g.new(2))
    assert first["log_from"] == 0 and first["log"]
    n = len(first["log"])
    again = json.loads(g.view())
    assert again["log_from"] == n and again["log"] == []
    _settle(g)
    g.advance(3)
    t = json.loads(g.tick())
    assert t["log_from"] >= n
    v = json.loads(g.view())
    assert v["log_from"] == t["log_from"] + len(t["log"])


def test_bad_commands_report_errors(game):
    r = json.loads(game.command(json.dumps({"type": "choose_problem", "problem_id": "no_such_problem"})))
    assert r["ok"] is False and r["error"]
    r = json.loads(game.command(json.dumps({"type": "not_a_command"})))
    assert r["ok"] is False
    r = json.loads(game.command("not json"))
    assert r["ok"] is False


def test_allocation_command(game):
    alloc = {"research": 50, "read": 10, "advise": 20, "lecture": 0, "fundraise": 5, "cultivate": 5,
             "correspond": 5, "administration": 5}
    assert json.loads(game.command(json.dumps({"type": "set_allocation", "allocation": alloc})))["ok"]
    v = json.loads(game.view())
    assert v["player"]["allocation"]["research"] == pytest.approx(0.5)


def test_save_and_load_round_trip(content):
    g = WebGame(content)
    g.new(4)
    _settle(g)
    g.advance(4)
    before = json.loads(g.view())
    text = g.save()
    h = WebGame(content)
    r = json.loads(h.load(text))
    assert r["warning"] is None
    after = r["view"]
    assert after["date_label"] == before["date_label"]
    assert after["log_from"] == 0 and after["log"]
    assert after["player"]["name"] == before["player"]["name"]


def test_load_adopts_older_content_with_a_warning(content):
    g = WebGame(content)
    g.new(4)
    data = json.loads(g.save())
    data["content_fingerprint"] = "something-older"
    r = json.loads(WebGame(content).load(json.dumps(data)))
    assert r["warning"]


def test_engine_archive_holds_engine_content_and_bridge_only():
    names = zipfile.ZipFile(io.BytesIO(engine_archive())).namelist()
    assert "doktorvater/web/bridge.py" in names
    assert any(n.startswith("doktorvater/engine/") for n in names)
    assert any(n.startswith("doktorvater/content/") and n.endswith(".yaml") for n in names)
    assert not any(n.startswith("doktorvater/ui/") for n in names)
    assert "doktorvater/bookmarks.py" in names and "doktorvater/sim/runner.py" in names  # later starts pre-run (M11)
    assert not any("__pycache__" in n or n.endswith((".js", ".css", ".html")) for n in names)
