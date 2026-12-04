"""Tiered badges: what each family measures, which tiers that reaches, and the XP each pays."""

import json

from tutor.learner.badge_tiers import (
    FAMILIES,
    TIER_BADGES,
    LessonFacts,
    badge_facts,
    tiers_reached,
)
from tutor.learner.badges import LessonResult, ProfileStats, badge, catalog, earned_badges

LONG = dict(duration_s=300.0, learner_turns=8, learner_seconds=120.0)


def lesson(at: str = "2026-12-01T10:00:00+07:00", **kw) -> LessonFacts:
    return LessonFacts(started_at=at, **{**LONG, **kw})


def facts(lessons, streak=0, qualified=0, seconds=0.0):
    return badge_facts(lessons, streak, qualified, seconds)


def test_every_family_has_one_tier_per_land_with_rising_goals():
    for f in FAMILIES:
        assert len(f.goals) == 5, f.key
        assert list(f.goals) == sorted(set(f.goals)), f.key
    chain = [TIER_BADGES[i] for i in next(f for f in FAMILIES if f.key == "all_english").tier_ids()]
    assert [(t.goal, t.tier_name, t.xp) for t in chain] == [
        (5, "A1 · Cánh đồng", 20),
        (10, "A2 · Thị trấn", 40),
        (20, "B1 · Đồi rừng", 70),
        (30, "B2 · Đèo núi", 110),
        (50, "C1 · Bầu trời", 160),
    ]


def test_old_single_badges_are_now_tiers_so_earned_ones_still_count():
    assert badge("lessons_10").tier == 0 and badge("lessons_50").tier == 2
    assert badge("streak_30").title_vi == "Lửa bền bỉ · B1 Đồi rừng"
    assert badge("talk_1h").family == "talk"
    assert badge("listening_90").title_vi == "Đôi tai vàng · C1 Bầu trời"
    ids = [b.id for b in catalog()]
    assert len(ids) == len(set(ids))


def test_all_english_counts_the_longest_run_of_counted_lessons_without_vietnamese():
    runs = [lesson(vi_turns=0)] * 6 + [lesson(vi_turns=2)] + [lesson(vi_turns=0)] * 3
    short = lesson(vi_turns=1, duration_s=60.0)  # too short to count: breaks nothing
    got = facts([*runs[:3], short, *runs[3:]])
    assert got["all_english"] == 6
    assert "all_english_5" in tiers_reached(got) and "all_english_10" not in tiers_reached(got)


def test_missions_count_by_type_excellence_comebacks_and_runs_without_quitting():
    done = dict(mission_type="vocab_guess", reasons=("mission_done",))
    history = [
        lesson(mission_id="a", **done),
        lesson(mission_id="b", mission_type="role_play", reasons=("mission_excellent",)),
        lesson(mission_id="c", mission_type="story_build", reasons=("mission_failed",)),
        lesson(
            mission_id="c", mission_type="story_build", mission_tries=1, reasons=("mission_done",)
        ),
        lesson(mission_id="d", mission_type="quick_fire", reasons=("mission_abandoned",)),
        lesson(mission_id="e", mission_source="review", **done),
        lesson(mission_id="f", **done),
    ]
    got = facts(history)
    assert got["type_vocab_guess"] == 3
    assert (got["excellent"], got["comeback"], got["review"]) == (1, 1, 1)
    assert got["all_types"] == 3  # vocab_guess, role_play, story_build
    assert got["no_quit"] == 4  # the abandoned one broke the run
    # played in full but short of the mark: a mission seen through, not a pass
    close = lesson(mission_id="g", mission_type="quick_fire", reasons=("mission_complete",))
    more = facts([*history, close, close, close])
    assert (more["no_quit"], more["type_quick_fire"], more["all_types"]) == (5, 0, 3)
    assert "type_vocab_guess_3" in tiers_reached(got)


def test_skills_take_the_best_score_of_a_graded_counted_lesson():
    parts = (("pronunciation", 83.0), ("accuracy", 71.0), ("fluency", 64.0), ("range", 90.0))
    got = facts(
        [
            lesson(overall=60.0, listening=91.0, parts=parts),
            lesson(overall=None, listening=99.0),  # not graded: does not count
            lesson(overall=70.0, listening=95.0, duration_s=60.0),  # too short
        ]
    )
    assert (got["listening"], got["pron"], got["grammar"], got["vocab"]) == (91, 83, 71, 90)
    reached = tiers_reached(got)
    assert {"listening_90", "pron_80", "grammar_70", "vocab_90", "fluency_60"} <= set(reached)
    assert "pron_85" not in reached and "fluency_70" not in reached


def test_progress_compares_a_score_with_the_one_five_graded_lessons_earlier():
    scores = [50, 52, 51, 55, 54, 62, 70]
    got = facts([lesson(overall=float(s)) for s in scores])
    assert got["progress"] == 70 - 52


def test_habits_hours_weekends_words_and_long_turns():
    history = [
        lesson("2026-12-05T06:30:00+07:00", new_words=json.dumps([{"en": "Seat"}, {"en": "fast"}])),
        lesson(
            "2026-12-06T22:15:00+07:00", new_words=json.dumps([{"en": "seat"}]), longest_turn=31
        ),
        lesson("2026-12-07T12:00:00+07:00", learner_seconds=400.0),
    ]
    got = facts(history, streak=8, qualified=12, seconds=3700.0)
    assert (got["early"], got["night"], got["weekend"]) == (1, 1, 1)  # Sat 5 + Sun 6
    assert got["words"] == 2  # "Seat" and "seat" are one word
    assert (got["long_turn"], round(got["long_lesson"], 1)) == (31, 6.7)
    reached = set(tiers_reached(got))
    assert {"streak_7", "lessons_10", "talk_1h", "long_turn_30", "long_lesson_6m"} <= reached
    assert "long_turn_40" not in reached


def test_new_badges_come_once_with_the_singles_first():
    stats = ProfileStats(lessons=1, learner_seconds=0, streak=1, roadmap_done=())
    result = LessonResult(True, hints=0, vi_turns=0, cefr_up=False, realms_reached=())
    fresh = earned_badges(stats, result, frozenset({"no_hint"}), ("early_1", "lessons_10"))
    assert fresh == ("first_lesson", "no_vietnamese", "early_1", "lessons_10")
    assert badge("early_1").xp == 20 and badge("first_lesson").xp == 20
    assert badge("realm_B1").xp == 0  # the breakthrough pays already
