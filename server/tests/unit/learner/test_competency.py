"""Competency: six skills on one scale, evidence, gates and decay (pure)."""

from dataclasses import replace
from datetime import date, timedelta

import pytest

from tutor.learner import competency as c
from tutor.learner.competency import Evidence, SkillState

DAY = date(2026, 12, 1)


def ev(value: float, weight: float = 1.0, skill: str = "listening") -> Evidence:
    return Evidence(skill, value, weight, "challenge")


def measured(
    ability: float, band: int | None = None, count: int = 10, on: date = DAY
) -> SkillState:
    secured = c.band_index(ability) if band is None else band
    return SkillState(ability, ability, 0.9, count, on, secured)


def test_the_scale_reads_as_points_and_a_cefr_band():
    assert (c.points(2.35), c.band(2.35)) == (235, "B1")
    assert (c.points(0.0), c.band(0.0)) == (0, "A1")
    assert (c.points(6.0), c.band(6.0)) == (600, "C2")
    assert c.band(1.99) == "A2" and c.band(2.0) == "B1"
    assert c.level_value("B1", 0.5) == 2.5 and c.level_value("A1", 0.17) == pytest.approx(0.17)
    assert c.level_value("nonsense") == 0.5
    assert sum(c.WEIGHTS.values()) == pytest.approx(1.0) and set(c.WEIGHTS) == set(c.SKILLS)


def test_one_measurement_moves_a_skill_part_of_the_way():
    after = c.apply_evidence(measured(1.5, band=3), ev(2.5), DAY)
    assert after.ability == pytest.approx(1.8)  # 0.3 of the distance
    half = c.apply_evidence(measured(1.5, band=3), ev(2.5, weight=0.5), DAY)
    assert half.ability == pytest.approx(1.65)
    down = c.apply_evidence(measured(2.5), ev(1.5), DAY)
    assert down.ability == pytest.approx(2.2)  # it goes down as readily as up
    assert c.apply_evidence(measured(1.5), ev(2.5, weight=0.0), DAY) == measured(1.5)


def test_a_band_is_not_crossed_before_its_exam():
    stuck = c.apply_evidence(measured(1.95, band=1), ev(3.0), DAY)
    assert stuck.ability == pytest.approx(1.99) and c.band(stuck.ability) == "A2"
    assert c.at_gate(stuck, DAY)
    opened = c.apply_evidence(c.promote(stuck), ev(3.0), DAY)
    assert opened.secured_band == 2 and opened.ability > 2.0
    assert not c.at_gate(measured(1.5, band=1), DAY)
    top = SkillState(5.99, 5.99, 0.9, 10, DAY, 5)
    assert not c.at_gate(top, DAY) and c.promote(top).secured_band == 5  # C2 is the last band


def test_a_new_learner_has_no_number_until_there_is_enough_evidence():
    state = c.apply_evidence(SkillState(), ev(2.6, weight=0.4), DAY)
    assert state.ability == pytest.approx(2.6)  # somewhere to start
    assert not c.is_measured(state) and state.secured_band is None
    for _ in range(4):
        state = c.apply_evidence(state, ev(2.6), DAY)
    assert c.is_measured(state)
    assert state.secured_band == 2  # placed by the evidence itself, and gated from then on
    after = c.apply_evidence(state, ev(5.0), DAY)
    assert after.ability <= 2.99


def test_a_learner_with_a_known_level_is_not_moved_by_one_enthusiastic_measurement():
    # the profile says A1; a first lesson claims B2
    state = c.apply_evidence(SkillState(), ev(3.5, weight=0.4), DAY, prior=0.5)
    assert state.ability == pytest.approx(0.5 + 0.3 * 0.4 * 3.0)  # 0.86: still A1
    assert c.band(state.ability) == "A1" and state.evidence_count == 1
    # later measurements never use the prior again
    again = c.apply_evidence(state, ev(3.5, weight=0.4), DAY, prior=5.0)
    assert again.ability == pytest.approx(state.ability + 0.3 * 0.4 * (3.5 - state.ability))


def test_three_good_measurements_are_enough_for_a_number_weak_ones_are_not():
    strong = weak = SkillState()
    for _ in range(3):
        strong = c.apply_evidence(strong, ev(1.5, weight=1.0), DAY)
        weak = c.apply_evidence(weak, ev(1.5, weight=0.3), DAY)
    assert c.is_measured(strong) and not c.is_measured(weak)


def test_a_week_without_practice_costs_nothing_then_the_skill_sinks():
    state = measured(2.5, count=10)
    assert c.decayed(state, DAY + timedelta(days=6)) == 2.5
    assert c.decayed(state, DAY + timedelta(days=7)) == 2.5
    assert c.half_life_days(10) == 51
    assert c.decayed(state, DAY + timedelta(days=37)) == pytest.approx(2.165, abs=0.01)
    assert c.decayed(state, DAY + timedelta(days=90)) == pytest.approx(1.82, abs=0.02)
    assert not c.is_declining(state, DAY + timedelta(days=7))
    assert c.is_declining(state, DAY + timedelta(days=20))


def test_decay_stops_one_band_down_and_is_slower_for_a_well_practised_skill():
    state = measured(2.5, count=10)
    assert c.decayed(state, DAY + timedelta(days=4000)) == pytest.approx(1.5, abs=0.001)
    assert c.decayed(measured(0.4), DAY + timedelta(days=4000)) == pytest.approx(0.0, abs=0.001)
    later = DAY + timedelta(days=60)
    assert c.decayed(measured(2.5, count=30), later) > c.decayed(measured(2.5, count=2), later)
    assert c.half_life_days(0) == 21 and c.half_life_days(500) == 111
    assert c.decayed(SkillState(ability=2.0), later) == 2.0  # never measured: nothing to forget


def test_a_skill_comes_back_faster_than_it_was_learned():
    rested = c.apply_evidence(measured(2.5, count=10), ev(2.5), DAY + timedelta(days=90))
    # settled at about 1.82 first, then 0.45 of the way back (it is below its old peak)
    assert rested.ability == pytest.approx(1.82 + 0.45 * (2.5 - 1.82), abs=0.02)
    assert rested.peak == 2.5 and rested.last_evidence_on == DAY + timedelta(days=90)
    fresh = c.apply_evidence(replace(measured(1.82, band=2), peak=1.82), ev(2.5), DAY)
    assert fresh.ability < rested.ability


def test_overall_is_a_weighted_mean_held_back_by_the_weakest_skill():
    even = {s: measured(2.0) for s in c.SKILLS}
    assert c.overall(even, DAY) == pytest.approx(2.0)
    lopsided = {**{s: measured(3.0) for s in c.SKILLS}, "pronunciation": measured(1.0)}
    assert c.overall(lopsided, DAY) == pytest.approx(2.0)  # 1.0 + one band, not the mean 2.7
    mild = {**{s: measured(2.0) for s in c.SKILLS}, "listening": measured(3.0)}
    assert c.overall(mild, DAY) == pytest.approx(2.2)  # listening weighs 0.2


def test_overall_uses_only_skills_that_have_a_number_and_sees_decay():
    assert c.overall({}, DAY) is None
    assert c.overall({"listening": SkillState(2.0, 2.0, 0.2, 1, DAY, None)}, DAY) is None
    some = {"listening": measured(2.0), "fluency": SkillState(5.0, 5.0, 0.1, 1, DAY, None)}
    assert c.overall(some, DAY) == pytest.approx(2.0)
    assert c.overall({"listening": measured(2.5)}, DAY + timedelta(days=90)) < 2.0


def test_a_lessons_evidence_is_applied_in_order_and_unknown_skills_are_ignored():
    states = c.apply_all(
        {}, (ev(1.5), ev(1.5), ev(2.0, skill="grammar"), ev(3, skill="magic")), DAY
    )
    assert set(states) == {"listening", "grammar"}
    assert states["listening"].evidence_count == 2 and states["grammar"].evidence_count == 1


def test_a_placement_test_sets_the_band_at_once():
    placed = c.place(SkillState(), 2)
    assert placed.secured_band == 2 and placed.ability == 2.0
    kept = c.place(measured(2.6, band=None), 2)
    assert kept.ability == pytest.approx(2.6)
    lowered = c.place(measured(3.4), 2)
    assert lowered.ability == pytest.approx(2.99)  # the test says B1: not above it
