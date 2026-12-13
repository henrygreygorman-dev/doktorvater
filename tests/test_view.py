"""Hidden information stays hidden: the player view never carries true values."""

from doktorvater.engine import new_game, player_view
from doktorvater.engine.model import Authorship, Finding


def _all_keys(obj, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield f"{path}.{k}", str(k)
            yield from _all_keys(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _all_keys(v, f"{path}[{i}]")


def _add_finding(state, fid, author, held):
    state.findings[fid] = Finding(
        id=fid, problem_id="nt_quadratic_forms", program_id="higher_arithmetic", type="result",
        authors=[Authorship(character_id=author, credit_share=1.0)],
        completed_term=0, held=held, sound_true=False, importance_true=9.0,
        confidence_logodds=0.0, importance_estimate=3.0,
    )


def test_no_true_or_hidden_fields_in_view(content):
    state = new_game(content, 1)
    _add_finding(state, "f1", state.player_character_id, held=False)
    dumped = player_view(state, content).model_dump(mode="json")
    for path, key in _all_keys(dumped):
        assert not key.endswith("_true"), path
        assert not key.startswith("hidden"), path
        assert key not in ("rng_state", "sound", "importance"), path


def test_npc_insight_and_rigor_are_estimates_only(content):
    state = new_game(content, 1)
    view = player_view(state, content)
    npc_id = next(cid for cid in view.characters if cid != state.player_character_id)
    npc = view.characters[npc_id]
    assert "insight" not in npc.stats_visible and "rigor" not in npc.stats_visible
    assert set(npc.estimates) == {"insight", "rigor"}


def test_player_sees_own_true_stats(content):
    state = new_game(content, 1)
    view = player_view(state, content)
    assert view.player.stats["insight"] == state.player.stats_true.insight
    assert view.player.stats["rigor"] == state.player.stats_true.rigor


def test_held_findings_are_visible_only_to_authors(content):
    state = new_game(content, 1)
    npc_id = next(cid for cid in sorted(state.characters) if cid != state.player_character_id)
    _add_finding(state, "f_mine", state.player_character_id, held=True)
    _add_finding(state, "f_theirs", npc_id, held=True)
    view = player_view(state, content)
    assert "f_mine" in view.findings
    assert "f_theirs" not in view.findings
