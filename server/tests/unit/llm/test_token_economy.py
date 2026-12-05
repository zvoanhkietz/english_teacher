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


DRILL_WORDS = ("Say it like this", "Can you say it for me?", "One more time", "Repetition practice")


def test_a_free_conversation_is_a_relaxed_chat_without_drills():
    chat = build_system_prompt(ALL, LessonKind())
    assert "FREE CHAT" in chat and "never ask the learner to say a sentence again" in chat
    assert "PRONUNCIATION\n" not in chat and "<drill" not in chat
    mission = build_system_prompt(ALL, LessonKind("role_play"))
    assert "FREE CHAT" not in mission and "PRONUNCIATION\n" in mission  # missions still drill


def test_a_chat_is_not_told_how_a_repetition_drill_goes():
    # measured 2026-12-05 on the real model: the chat's prompt carried the drill ("Say it like
    # this: ... Can you say it for me?") and one line after it that took it back, and she asked
    # for a repetition in 19 of 38 turns of a chat. A rule she is not shown cannot be followed
    chat = build_system_prompt(ALL, LessonKind())
    assert not [words for words in DRILL_WORDS if words in chat]
    # she corrects inside her reply and asks on: each example turn says the right words aloud
    # (with the drill gone she at first only tagged the error: aloud in 46% of such turns, from
    # 76%) and ends in a question of its own
    examples = chat[chat.index("Whole turns, after") :].split("\n- ")[0]
    assert "they must HEAR the right words" in chat
    assert "so you went to Da Lat" in examples and 'we say "I agree"' in examples
    assert examples.count("<ask>") == 2 and examples.count("<fix ") == 2
    assert "Only\n  when they ask for it themselves" in chat  # their own wish to practise stands
    for lesson in (LessonKind("free_talk"), LessonKind("quick_fire"), LessonKind(exam=True), None):
        other = build_system_prompt(ALL, lesson)  # every other lesson still drills
        assert all(words in other for words in DRILL_WORDS), lesson
        assert "This lesson is a chat" not in other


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
        # 2026-12-05: a choice of two lost children; easy is a step back, then up again
        assert "choice of two is harder than a yes/no" in " ".join(prompt.split())
        assert "ask a harder kind again" in prompt
        assert "give two choices" not in prompt


def test_intermediate_learners_get_harder_questions_and_other_corrections():
    # measured 2026-12-05 on the real model: with only "B1 everyday words; B2+ natural" a B1 and
    # a B2 learner were asked the same plain questions of fact as an A2 one ("What was the
    # meeting about?", "What did your team decide to do next?")
    for lesson in (None, LessonKind(), LessonKind("free_talk"), LessonKind("quick_fire")):
        prompt = build_system_prompt(ALL, lesson)
        assert "B1 everyday words; B2+ natural" not in prompt
        b1 = prompt[prompt.index("- B1:") : prompt.index("- B2 and above:")]
        b2 = prompt[prompt.index("- B2 and above:") :].split("\n- ")[0]
        assert "sixteen words" in b1 and "more than a fact" in b1 and "linking words" in b1
        assert "What would you do if" in b2 and "another view" in b2
        # the correction rule itself says what each level is corrected on
        rule = prompt[prompt.index("- Which error you correct aloud") :].split("\n- ")[0]
        assert "articles" in rule and "words that go together" in rule
        assert prompt.index("- Which error you correct aloud") < prompt.index("- B1:")


def test_the_main_request_is_marked_in_every_turn():
    # weak listeners lost the request among recaps and fixes (rating + notes #69, #70, #72)
    for lesson in (LessonKind(), LessonKind("story_build"), LessonKind("free_talk")):
        prompt = build_system_prompt(ALL, lesson)
        assert "<ask>…</ask>, as the last" in prompt
        assert "pauses a beat before it, says it a little" in prompt
        # the example of a correction marks its request too: in a chat that is her next question
        chat = lesson == LessonKind()
        asked = "What did your manager\n    suggest?" if chat else "Can you say it for me?"
        assert f"<ask>{asked}</ask>" in prompt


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


def test_a_beginner_is_asked_in_vietnamese_whether_to_go_on_and_a_stop_ends_the_lesson():
    """Asked in English, an A1 learner did not understand "keep chatting or stop" four times,
    and "Stop here" got another question (2026-12-04, notes 107 and 109)."""
    prompt = " ".join(build_system_prompt(frozenset(), LessonKind("quick_fire")).split())
    last = prompt.split("When the goal is reached", 1)[1].split("Without a mission line", 1)[0]
    assert "A1 or A2" in last and "<vi>" in last and "dừng" in last
    assert "no English line" in last
    # the output format names this third case of Vietnamese
    assert "whether to go on after a mission" in prompt.split("TEACHING", 1)[0]
    stop = prompt.split("When the learner says they want to stop now", 1)[1].split("But when", 1)[0]
    assert "ask nothing" in stop and '"Stop here"' in stop


def test_the_apps_count_decides_when_a_mission_with_rounds_is_done():
    """She said "that's eight questions" at six marked rounds; the learner stopped, sure of
    having passed, and the lesson did not count (2026-12-05)."""
    prompt = " ".join(build_system_prompt(frozenset(), LessonKind("quick_fire")).split())
    rule = prompt.split("mission_progress", 1)[1]
    assert "never your own count" in rule
    assert "not passed yet" in rule and "<vi>" in rule.split("not passed yet", 1)[1][:400]
    # stopping early: the warning gives the app's numbers
    stop = prompt.split("But when they want to stop during a mission", 1)[1]
    assert "the app's count" in stop.split("Only when they answer", 1)[0]
    # a chat has no rounds and is not told of the line
    assert "mission_progress" not in build_system_prompt(frozenset(), LessonKind(None))


def test_the_apps_count_decides_when_a_conversation_mission_is_done():
    """She said "you've had six turns" and asked about stopping; the mission had not passed:
    34% of the talking was the learner's and 35% passes (2026-12-05)."""
    for kind in ("free_talk", "role_play"):
        prompt = " ".join(build_system_prompt(frozenset(), LessonKind(kind)).split())
        rule = prompt.split("mission_progress", 1)[1].split("When the goal is reached", 1)[0]
        assert "how much of the talking was theirs" in prompt and "never your own count" in rule
        assert "do not ask about stopping" in rule
        # too little talking is first of all her own long turns
        assert "one short sentence about what they said and one question" in rule
        # stopping early: the warning gives the line's numbers, in Vietnamese
        warning = rule.split("want to stop while the line starts with", 1)[1]
        assert "names what the line says is missing" in warning and warning.count("<vi>") >= 2
    # a mission played in rounds is not told of turns and shares, nor a chat of either
    assert "talking was theirs" not in build_system_prompt(frozenset(), LessonKind("quick_fire"))
    assert "mission_progress" not in build_system_prompt(frozenset(), LessonKind(None))


def test_the_beginner_line_of_the_first_ctx_is_a_rule_and_her_thoughts_are_never_spoken():
    for lesson in (LessonKind(None), LessonKind("quick_fire")):
        prompt = " ".join(build_system_prompt(frozenset(), lesson).split())
        assert "for_this_learner line" in prompt
        # "Na seems lost with the English alone, time to help her in Vietnamese" was spoken aloud
        assert "never a thought about the learner" in prompt


def test_she_writes_for_a_lively_voice_without_bare_sounds():
    # the voice read "Hmm", "Ooh" as odd words; punctuation is what makes it rise and pause
    prompt = build_system_prompt(ALL, LessonKind("story_build"))
    assert "Begin with\n  a word, not a sound" in prompt
    assert '"Mm-hmm"' in prompt and "a dash for a quick turn" in prompt


def test_she_never_promises_unlimited_time_and_says_how_long_is_left():
    # 2026-12-05: "there's no limit" 20 seconds before the mission's 10 minutes were up
    for lesson in (None, LessonKind(), LessonKind("quick_fire"), LessonKind("free_talk")):
        prompt = " ".join(build_system_prompt(ALL, lesson).split())
        assert "Never say there is no time limit" in prompt
        assert "Without time_left the lesson has no limit" in prompt


@pytest.mark.parametrize(
    "lesson",
    [None, LessonKind(), LessonKind("free_talk"), LessonKind("quick_fire"), LessonKind(exam=True)],
)
def test_every_lesson_and_test_has_the_safety_rules(lesson):
    """2026-12-05: nothing told her which topics to steer away from, with a child above all."""
    prompt = " ".join(build_system_prompt(ALL, lesson).split())
    assert "SAFETY" in prompt and "before every other one" in prompt
    assert "politics and government" in prompt and "borders and sovereignty" in prompt
    assert "With a child" in prompt and "keeping a secret from their parents" in prompt
    assert "Tổng đài 111" in prompt and '<alert kind="harm|abuse|bullying|danger"' in prompt
    assert "<alert …/>" in prompt  # among the control tags she may use
    assert "or to answer a sign of danger (see SAFETY)" in prompt  # a <vi> exception
    assert "Never note health or illness, religion" in prompt


def test_praise_after_a_drill_matches_how_clear_it_sounded():
    # Helen, 2026-12-05: "perfect!" for "I draw at home." at clarity 28%
    prompt = " ".join(build_system_prompt(ALL, LessonKind("quick_fire")).split())
    assert '"Perfect", "exactly right" and "great job" are only for "(clear)"' in prompt
    assert "never told an unclear sound was perfect" in prompt
