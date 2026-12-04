"""What a call to Claude is not asked to carry: the wrong cache, rules of other lessons."""

import pytest

from tutor.learner.evaluator import ClaudeEvaluator, EvaluatorConfig
from tutor.llm.claude_session import ClaudeConfig, build_options
from tutor.llm.oneshot import ClaudeJson
from tutor.llm.prompts import (
    MISSION_RULES,
    ROUND_KIND,
    Feature,
    LessonKind,
    build_system_prompt,
)
from tutor.llm.sdk_env import lesson_env, one_question_env

ALL = frozenset(Feature)


# ---------- the environment of a call ----------
def test_a_lesson_uses_the_short_cache_and_drops_the_token_reminder():
    env = lesson_env("tok")
    assert env["FORCE_PROMPT_CACHING_5M"] == "1"
    assert env["CLAUDE_CODE_TOTAL_TOKENS_REMINDER"] == "off"
    assert env["CLAUDE_CODE_OAUTH_TOKEN"] == "tok" and "DISABLE_PROMPT_CACHING" not in env
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in lesson_env()


def test_one_question_is_not_written_to_the_cache():
    env = one_question_env()
    assert env["DISABLE_PROMPT_CACHING"] == "1" and "FORCE_PROMPT_CACHING_5M" not in env
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in env


def test_every_caller_runs_with_its_own_environment(tmp_path):
    teacher = build_options(ClaudeConfig("p", "m", None, tmp_path, "tok"))
    assert teacher.env == lesson_env("tok")
    grader = ClaudeEvaluator(EvaluatorConfig("m", tmp_path, "tok")).options()
    assert grader.env == one_question_env("tok")
    analyst = ClaudeJson("m", tmp_path)._options("system", {"type": "object"})
    assert analyst.env == one_question_env()


# ---------- the prompt of one lesson ----------
@pytest.mark.parametrize("kind", sorted(MISSION_RULES))
def test_a_mission_lesson_carries_its_own_rules_and_no_other(kind):
    prompt = build_system_prompt(ALL, LessonKind(kind))
    assert MISSION_RULES[kind] in prompt
    for other, rules in MISSION_RULES.items():
        if other != kind:
            assert rules not in prompt
    assert "EXAMS\n" not in prompt and "MISSIONS\n" in prompt


def test_a_free_conversation_carries_no_game_rules_and_no_exam():
    prompt = build_system_prompt(ALL, LessonKind())
    assert not any(rules in prompt for rules in MISSION_RULES.values())
    assert "EXAMS\n" not in prompt
    assert "- Without a mission line, just have a good conversation." in prompt


def test_a_free_conversation_is_a_relaxed_chat_without_drills():
    chat = build_system_prompt(ALL, LessonKind())
    assert "FREE CHAT" in chat and "never ask the learner to say a sentence again" in chat
    assert "PRONUNCIATION\n" not in chat and "<drill" not in chat
    mission = build_system_prompt(ALL, LessonKind("role_play"))
    assert "FREE CHAT" not in mission and "PRONUNCIATION\n" in mission  # missions still drill


def test_an_exam_and_an_unknown_lesson_carry_everything():
    for lesson in (LessonKind("free_talk", exam=True), None):
        prompt = build_system_prompt(ALL, lesson)
        assert all(rules in prompt for rules in MISSION_RULES.values())
        assert "EXAMS\n" in prompt


def test_an_unknown_kind_of_mission_is_run_as_a_conversation():
    prompt = build_system_prompt(ALL, LessonKind("brand_new_game"))
    assert MISSION_RULES["free_talk"] in prompt and MISSION_RULES["quick_fire"] not in prompt


def test_the_teaching_rules_are_in_every_lesson():
    everything = build_system_prompt(ALL)
    for lesson in (LessonKind(), LessonKind("vocab_guess"), LessonKind("clarify", exam=True)):
        prompt = build_system_prompt(ALL, lesson)
        for section in ("SPEAKING STYLE", "OUTPUT FORMAT", "TEACHING", "MEMORY", "VIETNAMESE"):
            assert section + "\n" in prompt
        for part in ("LEVEL ADAPTATION", "YOUR FACE AND BODY", "CAMERA"):
            assert part + "\n" in prompt
        # a free chat has no drills (see the test above); every mission and exam has them
        assert ("PRONUNCIATION\n" in prompt) == (lesson != LessonKind())
        assert len(prompt) <= len(everything)


def test_a_fitted_prompt_is_clearly_shorter():
    everything = len(build_system_prompt(ALL))
    assert len(build_system_prompt(ALL, LessonKind())) < everything - 3500
    assert len(build_system_prompt(ALL, LessonKind("quick_fire"))) < everything - 3000


def test_listening_questions_are_marked_in_the_story_rules():
    rules = MISSION_RULES["listen_story"]
    assert '<round kind="question"' in rules and rules.count("- listen_story:") == 1


# A lesson is told of the round tag only when it scores rounds: told that the tag exists "in
# scored missions", Emma marked rounds in a shadowing lesson and a role play (2026-12-03).
@pytest.mark.parametrize("kind", [None, "free_talk", "role_play", "shadowing"])
def test_a_lesson_that_scores_no_rounds_is_not_told_of_the_round_tag(kind):
    prompt = build_system_prompt(ALL, LessonKind(kind))
    assert "<round" not in prompt and "<word" not in prompt
    assert "Never announce points" not in prompt


@pytest.mark.parametrize(("kind", "marks"), sorted(ROUND_KIND.items()))
def test_a_scored_lesson_is_told_of_its_own_kind_of_round_only(kind, marks):
    prompt = build_system_prompt(ALL, LessonKind(kind))
    assert f'- <round kind="{marks}" item="…" …/> once per round, when that round has' in prompt
    assert "vocab|quick|question|story|clarify" not in prompt
    assert "<round …/>" in prompt and "- Never announce points" in prompt
    for other in set(ROUND_KIND.values()) - {marks}:
        assert f'<round kind="{other}"' not in prompt
    assert ("<word …/>" in prompt) == (kind == "vocab_guess")


def test_an_exam_is_told_of_every_kind_of_round():
    prompt = build_system_prompt(ALL, LessonKind("quick_fire", exam=True))
    assert '<round kind="vocab|quick|question|story|clarify"' in prompt
    assert "<word …/>" in prompt and "- Never announce points" in prompt


def test_beginners_get_concrete_rules_for_her_english():
    # A1 learners missed whole questions (admin notes 2026-12-03): "simple" was not enough
    for lesson in (LessonKind(), LessonKind("listen_story")):
        prompt = build_system_prompt(ALL, lesson)
        assert "eight words at most" in prompt and "twelve words at most" in prompt
        assert "unless they said the word first" in prompt  # no "code" for a beginner
        assert "give two choices" in prompt


def test_the_main_request_is_marked_in_every_turn():
    # weak listeners lost the request among recaps and fixes (rating + notes #69, #70, #72)
    for lesson in (LessonKind(), LessonKind("story_build"), LessonKind("free_talk")):
        prompt = build_system_prompt(ALL, lesson)
        assert "<ask>…</ask>, as the last" in prompt
        assert "pauses a beat before it, says it a little" in prompt
        assert "<ask>Can you say it for me?</ask>" in prompt


def test_a_story_for_beginners_asks_concrete_questions():
    # the airport story was too complex for A1-A2 (note #71, 2026-12-04)
    prompt = build_system_prompt(ALL, LessonKind("story_build"))
    assert "For A1-A2 learners the scene is two sentences" in prompt


def test_stopping_an_unfinished_mission_is_warned_about_first():
    # the learner said "stop" at 1 of 4 parts and lost XP unwarned (2026-12-04)
    for lesson in (LessonKind("story_build"), LessonKind("quick_fire"), LessonKind(exam=True)):
        prompt = build_system_prompt(ALL, lesson)
        assert "do not end yet: leaving now costs them XP" in prompt
        assert "Only when they answer that they still want to" in prompt


def test_she_writes_for_a_lively_voice_without_bare_sounds():
    # the voice read "Hmm", "Ooh" as odd words; punctuation is what makes it rise and pause
    prompt = build_system_prompt(ALL, LessonKind("story_build"))
    assert "Begin with\n  a word, not a sound" in prompt
    assert '"Mm-hmm"' in prompt and "a dash for a quick turn" in prompt
