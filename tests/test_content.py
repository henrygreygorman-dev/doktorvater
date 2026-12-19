import pytest
from pydantic import ValidationError

from doktorvater.engine.content import Content, apply_overrides, fingerprint, load_content, load_raw_content


def test_content_loads(content):
    assert set(content.disciplines) == {"mathematics", "physics", "chemistry", "philology",
                                        "history", "physiology", "physical_chemistry", "psychology",  # M11
                                        "natural_history", "philosophy", "political_economy", "engineering"}  # D6
    unis = [u for u in content.universities.values() if u.kind == "university"]
    assert len(unis) >= 15  # 10, M10.1 (and D7's German-speaking world)
    assert sum(u.kind == "technische_hochschule" for u in content.universities.values()) == 4  # D6.5
    assert content.scenario.founder.university_id == "goettingen"
    assert content.fingerprint


def test_overrides_change_values_and_fingerprint(content):
    tuned = load_content(overrides={"balance.research.noise_sd": 0.5})
    assert tuned.balance.research.noise_sd == 0.5
    assert tuned.fingerprint != content.fingerprint


def test_unknown_override_path_is_an_error():
    with pytest.raises(KeyError):
        load_content(overrides={"balance.research.no_such_thing": 1})


def test_fingerprint_is_stable():
    assert fingerprint(load_raw_content()) == fingerprint(load_raw_content())


def test_cross_reference_errors_are_reported():
    raw = load_raw_content()
    raw = apply_overrides(raw, {"universities.marburg.chairs": ["mathematics", "astrology"]})
    raw["fingerprint"] = "x"
    with pytest.raises(ValidationError, match="unknown discipline astrology"):
        Content.model_validate(raw)


def test_traits_have_mutual_opposites(content):
    for t in content.traits.values():
        if t.opposite:
            assert content.traits[t.opposite].opposite == t.id
