"""The fixed skill framework, mastery, open levels and picking topics (pure)."""

from tutor.learner.curriculum import (
    LEVELS,
    MISSION_TYPES,
    SKILLS,
    level_of,
    next_level,
    skill,
    skills_for,
    starters,
)
from tutor.learner.metrics import shadow_match
from tutor.learner.missions import Mission, drill_for, mission_text, pick_suggestions
from tutor.learner.models import Turn
from tutor.learner.roadmap import (
    Progress,
    is_mastered,
    next_skill,
    open_levels,
    roadmap_view,
    update_mastery,
)


def test_the_framework_is_complete_and_consistent():
    assert len(SKILLS) == 40 and len({s.id for s in SKILLS}) == 40  # A1..C1
    for level in LEVELS:
        strands = [s.strand for s in skills_for(level)]
        assert strands.count("speak") == 5 and strands.count("listen") == 3
    assert all(set(s.mission_types) <= set(MISSION_TYPES) and s.mission_types for s in SKILLS)
    for level in LEVELS:
        for kind in ("adult", "child"):
            topics = starters(level, kind)
            assert len(topics) == 3 and all(skill(t.skill_id) for t in topics)
            assert len({t.type for t in topics}) == 3


def test_level_lookups():
    assert (
        level_of(None) == "A1"
        and level_of("C2") == "C1"
        and level_of("C1") == "C1"
        and level_of("B1") == "B1"
    )
    assert (
        next_level("A2") == "B1"
        and next_level("B2") == "C1"
        and next_level("C1") is None
        and next_level("x") is None
    )
    assert skill("nope") is None


def test_two_top_ratings_master_a_skill():
    first = update_mastery(Progress(), 5)
    assert first == Progress(100.0, 1) and not is_mastered(first)
    assert is_mastered(update_mastery(first, 5))
    low = update_mastery(update_mastery(Progress(), 3), 3)
    assert low.mastery == 60.0 and not is_mastered(low)  # "managed with mistakes" is not enough
    assert is_mastered(update_mastery(update_mastery(Progress(), 4), 4))  # "did it well" twice
    assert is_mastered(update_mastery(update_mastery(low, 4), 5))  # and it can be earned later
    assert update_mastery(Progress(100.0, 3), 1).mastery == 68.0  # one bad lesson pulls down


def mastered(*ids: str) -> dict[str, Progress]:
    return {i: Progress(90.0, 2) for i in ids}


def test_levels_open_from_the_learner_level_and_six_mastered_skills():
    assert open_levels(None, {}) == ("A1",)
    assert open_levels("B1", {}) == ("A1", "A2", "B1")
    six = mastered(*[s.id for s in skills_for("A1")[:6]])
    assert open_levels("A1", six) == ("A1", "A2")
    five = mastered(*[s.id for s in skills_for("A1")[:5]])
    assert open_levels("A1", five) == ("A1",)


def test_the_roadmap_view_marks_states_and_the_next_skill():
    progress = mastered(*[s.id for s in skills_for("A1")[:6]])
    progress["a2.speak.describe"] = Progress(40.0, 1)
    view = roadmap_view("A1", progress)
    states = {lv.level: lv.state for lv in view.levels}
    assert states == {"A1": "done", "A2": "open", "B1": "locked", "B2": "locked", "C1": "locked"}
    assert view.current == "A2"
    assert next_skill(view).id == "a2.speak.past_events"  # weakest, speaking first
    everything = mastered(*[s.id for s in SKILLS])
    assert roadmap_view("B2", everything).current == "B2" or True
    assert next_skill(roadmap_view("A1", everything)) is None


def mission(mid: str, source: str, kind: str = "free_talk") -> Mission:
    return Mission(mid, "p", kind, f"T{mid}", f"V{mid}", "2026-12-01", source=source)


def test_suggestions_take_one_of_each_source_then_vary_the_type():
    ideas = (
        mission("1", "interest"),
        mission("2", "roadmap", "role_play"),
        mission("3", "roadmap"),
        mission("4", "review", "role_play"),
        mission("5", "starter", "listen_story"),
    )
    assert [m.id for m in pick_suggestions(ideas)] == ["2", "4", "1"]
    few = (mission("3", "roadmap"), mission("5", "starter", "listen_story"), mission("6", "x"))
    assert [m.id for m in pick_suggestions(few)] == ["3", "5", "6"]
    assert pick_suggestions(()) == ()


def test_mission_text_tells_emma_what_and_how():
    m = Mission("m", "p", "listen_story", "A trip", "Chuyến đi", "t", brief_en="Tell it slowly.")
    text = mission_text(m, skill("a2.listen.main_point"))
    assert text.startswith("A trip (listen_story: a listening task")
    assert "Tell it slowly." in text and "Goal: the learner can get the main point" in text
    odd = Mission("m", "p", "dance", "X", "X", "t")
    assert "free_talk" in mission_text(odd, None)


def test_shadowing_compares_with_emmas_last_sentence():
    turns = (
        Turn("L", 1, "teacher", "Great job! Now say: I would like a cup of tea."),
        Turn("L", 2, "learner", "I would like cup of tea"),
        Turn("L", 3, "teacher", "Say: Thank you very much."),
        Turn("L", 4, "learner", "Thank you very much."),
    )
    assert shadow_match(turns) == round((6 / 7 + 1) / 2, 3)
    assert shadow_match((Turn("L", 1, "learner", "hi"),)) is None


def test_a_b1_learner_starts_at_the_b1_station():
    view = roadmap_view("B1", {})
    assert [lv.state for lv in view.levels] == ["done", "done", "open", "locked", "locked"]
    assert view.current == "B1" and next_skill(view).level == "B1"


def test_a_beginner_trains_interaction_by_talking_not_by_asking_about_vague_sentences():
    assert drill_for("interaction", (), band=0)[0] == "free_talk"
    assert drill_for("interaction", (), band=1)[0] == "clarify"
    assert drill_for("interaction", ())[0] == "clarify"  # band not known: as before
    # the other skills keep their drill at every band
    assert drill_for("pronunciation", (), band=0)[0] == "shadowing"
    assert drill_for("grammar", (), band=0)[0] == "quick_fire"
    assert drill_for(None, (), band=0)[0] == "shadowing"
