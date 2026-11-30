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
    assert parse_report(None, json.dumps(FAKE_REPORT)).fluency == 3
    assert parse_report({"output": FAKE_REPORT}, None).comprehension == 4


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
