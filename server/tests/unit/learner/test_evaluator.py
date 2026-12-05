"""The grader's prompt and how its answer is read."""

import pytest

from tutor.errors import EvaluationError
from tutor.fakes import FAKE_REPORT
from tutor.learner.evaluator import (
    MAX_TRANSCRIPT_CHARS,
    ClaudeEvaluator,
    EvalInput,
    EvaluatorConfig,
    build_eval_prompt,
    parse_report,
    transcript_lines,
)
from tutor.learner.metrics import LessonMetrics
from tutor.learner.models import Mistake, Turn
from tutor.learner.report import AiReport, json_schema


def data(**changes) -> EvalInput:
    turns = (
        Turn("L", 1, "teacher", "How are you?"),
        Turn("L", 2, "learner", "I am <b>fine</b>"),
        Turn("L", 3, "learner", "Tôi mệt", lang="vi"),
    )
    base = {
        "name": "Kiet",
        "kind": "adult",
        "cefr": "B1",
        "turns": turns,
        "mistakes": (Mistake("L", "P", "grammar", "I went", "t", "I go"),),
        "metrics": LessonMetrics(duration_s=300, learner_turns=2, words=5),
    }
    return EvalInput(**{**base, **changes})


def test_the_prompt_carries_the_lesson_as_escaped_data():
    prompt = build_eval_prompt(data(mission="Talk about work", skills=(("b1.x", "can x"),)))
    assert prompt.startswith("<lesson>\n") and prompt.endswith("\n</lesson>")
    assert "L: I am ‹b›fine‹/b›" in prompt and "L [vi]: Tôi mệt" in prompt
    assert "'I go' → 'I went'" in prompt and "mission: Talk about work" in prompt
    assert "b1.x = can x" in prompt and "level before: B1" in prompt


def test_long_transcripts_keep_the_end():
    turns = tuple(Turn("L", i, "learner", f"sentence number {i} " * 5) for i in range(800))
    text = transcript_lines(turns)
    assert len(text) <= MAX_TRANSCRIPT_CHARS + 2 and "799" in text and text.startswith("…")


def test_reads_structured_output_plain_json_and_the_wrapped_form():
    import json

    assert parse_report(FAKE_REPORT, None).cefr == "A2"
    plain = parse_report(None, json.dumps(FAKE_REPORT))
    assert [e.skill for e in plain.estimates][:2] == ["listening", "fluency"]
    wrapped = parse_report({"output": FAKE_REPORT}, None)
    assert wrapped.estimates[0].level == "A2" and wrapped.estimates[0].within == "high"


def test_estimates_are_absolute_values_and_malformed_ones_are_dropped_not_fatal():
    report = parse_report(
        {
            **FAKE_REPORT,
            "estimates": [
                {"skill": "listening", "level": "B1", "within": "low", "confidence": 0.9},
                {"skill": "listening", "level": "C2"},  # a second opinion on the same skill
                {"skill": "pronunciation", "level": "B1"},  # she cannot hear it
                {"skill": "grammar", "level": "Z9"},
                "nonsense",
                {"skill": "vocabulary", "level": "A2", "evidence_vi": "x" * 500},
            ],
        },
        None,
    )
    assert [(e.skill, e.level) for e in report.estimates] == [
        ("listening", "B1"),
        ("vocabulary", "A2"),
    ]
    assert report.estimates[0].value == pytest.approx(2.17)  # B1 is band 2, "low" is 0.17 in
    assert report.estimates[1].within == "mid" and len(report.estimates[1].evidence_vi) == 160


def test_an_old_report_with_relative_ratings_still_reads():
    old = {k: v for k, v in FAKE_REPORT.items() if k != "estimates"}
    report = parse_report(
        {
            **old,
            "range": 3,
            "accuracy": 2,
            "fluency": 4,
            "interaction": 4,
            "coherence": 3,
            "comprehension": 5,
        },
        None,
    )
    assert report.estimates == [] and report.accuracy == 2 and report.comprehension == 5


def test_the_schema_asks_for_estimates_and_never_for_the_old_ratings():
    import json

    from tutor.learner.report import json_schema

    schema = json_schema()
    assert "estimates" in schema["properties"] and "estimates" in schema["required"]
    assert not {"range", "accuracy", "coherence", "comprehension"} & set(schema["properties"])
    assert "$ref" not in json.dumps(schema) and "$defs" not in schema
    skill = schema["properties"]["estimates"]["items"]["properties"]["skill"]
    assert "pronunciation" not in skill["enum"] and "listening" in skill["enum"]


@pytest.mark.parametrize(
    ("structured", "result"),
    [(None, "not json"), (None, None), ({"cefr": "B1"}, None), ([1, 2], None)],
)
def test_a_broken_answer_is_an_evaluation_error(structured, result):
    with pytest.raises(EvaluationError):
        parse_report(structured, result)


def test_claude_output_is_clipped_not_rejected():
    long = {**FAKE_REPORT, "summary_vi": "x" * 5000, "focus_vi": ["a", "b", "c", "d", "e"]}
    report = AiReport.model_validate(long)
    assert len(report.summary_vi) == 600 and len(report.focus_vi) == 3


def test_the_schema_has_no_references_left():
    schema = json_schema()
    assert "$defs" not in schema and "$ref" not in str(schema)
    assert schema["properties"]["mistakes"]["items"]["properties"]["better"]["type"] == "string"


def test_grader_options_are_isolated_and_ask_for_json(tmp_path):
    opts = ClaudeEvaluator(EvaluatorConfig("m", tmp_path, "tok")).options()
    assert opts.tools == [] and opts.setting_sources == [] and opts.thinking == {"type": "disabled"}
    assert opts.output_format["type"] == "json_schema"
    assert opts.env["CLAUDE_CODE_OAUTH_TOKEN"] == "tok"
    # the report is asked for as one object, never as fourteen separate values
    asked = opts.output_format["schema"]
    assert list(asked["properties"]) == ["report"] and asked["required"] == ["report"]
    assert "estimates" in asked["properties"]["report"]["properties"]
    assert opts.max_turns == 3  # the answer and one second try, never five


def test_the_report_is_read_out_of_its_wrapper():
    import json

    plain = parse_report(FAKE_REPORT, None)
    assert parse_report({"report": FAKE_REPORT}, None) == plain
    assert parse_report({"output": {"report": FAKE_REPORT}}, None) == plain
    assert parse_report({"report": json.dumps(FAKE_REPORT)}, None) == plain  # sent as a text
    assert parse_report(None, json.dumps({"report": FAKE_REPORT})) == plain
    with pytest.raises(EvaluationError):
        parse_report({"report": "{not json"}, None)


def test_a_report_keeps_three_topic_ideas_and_two_notes_for_the_builders():
    idea = {"title_en": "Talk about food", "title_vi": "Nói về đồ ăn"}
    note = {"kind": "issue", "text_vi": "Học viên không hiểu câu hỏi."}
    report = AiReport.model_validate(
        {**FAKE_REPORT, "next_topics": [idea] * 5, "app_feedback": [note] * 5}
    )
    assert len(report.next_topics) == 3 and len(report.app_feedback) == 2


def test_the_grader_is_asked_for_three_topics_and_two_notes():
    from tutor.learner.evaluator import EVAL_SYSTEM

    assert "next_topics: exactly 3 ideas" in EVAL_SYSTEM
    assert "app_feedback: notes for the people who build this app" in EVAL_SYSTEM
    assert "At most 2" in EVAL_SYSTEM
    # a placement test is hard on purpose: not a note for the admin (2026-12-04)
    assert "placement test" in EVAL_SYSTEM and "hard on purpose" in EVAL_SYSTEM
    assert '"report" object' in EVAL_SYSTEM


def test_the_grader_notes_what_the_builders_can_change_not_what_the_learner_cannot_do():
    """90 of 112 notes on the admin page came from the grader, more than a third of them about
    the learner's English, answers read from the screen or the room (2026-12-05)."""
    from tutor.learner.evaluator import EVAL_SYSTEM

    notes = EVAL_SYSTEM.split("app_feedback:", 1)[1]
    never = notes.split("Never a note", 1)[1].split("Speech heard wrongly", 1)[0]
    for subject in ("how good the learner's English is", "[read]", "the room", "how short"):
        assert subject in never
    # words heard wrongly: one note a lesson, and only when it really shows
    assert "one note at most" in notes.split("Speech heard wrongly", 1)[1]
