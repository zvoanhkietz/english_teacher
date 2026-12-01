"""The learner's dragon: one stage per band (pure)."""

from tutor.learner.badges import realm_badge
from tutor.learner.dragon import stage_name


def test_each_band_is_a_stage_of_the_dragon_from_egg_to_adult():
    assert [stage_name(c) for c in ("A1", "A2", "B1", "B2", "C1")] == [
        "Hatchling",
        "Fledgling",
        "Flyer",
        "Soarer",
        "Legend",
    ]
    assert stage_name("C2") == "Legend" and stage_name(None) == "Hatchling"
    assert stage_name(2) == "Flyer" and stage_name(9) == "Legend"


def test_growing_into_a_stage_earns_its_badge():
    badge = realm_badge("B1")
    assert (badge.id, badge.title_vi) == ("realm_B1", "Flyer")
    assert "Flyer (B1)" in badge.description_vi
