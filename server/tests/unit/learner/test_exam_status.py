"""What an exam's mission becomes once judged (roadmap_service._exam_status)."""

from types import SimpleNamespace

from tutor.learner.checkpoint import BREAKTHROUGH, CHECKPOINT, FINAL
from tutor.learner.criteria import MissionResult, void_if_dropped
from tutor.learner.roadmap_service import _exam_status


def outcome(result, seconds=600.0, turns=12):
    return SimpleNamespace(
        mission=SimpleNamespace(result=result),
        lesson=SimpleNamespace(duration_s=seconds),
        metrics=SimpleNamespace(learner_turns=turns),
    )


def test_an_exam_cut_off_by_the_connection_can_be_taken_again():
    failing = MissionResult(False, 30, 60)
    dropped = void_if_dropped(failing, dropped=True)
    for kind in (CHECKPOINT, FINAL, BREAKTHROUGH):
        assert _exam_status(kind, outcome(failing)) == "failed"
        assert _exam_status(kind, outcome(dropped)) == "suggested"


def test_an_exam_passed_before_the_drop_stays_passed():
    passed = void_if_dropped(MissionResult(True, 80, 60), dropped=True)
    assert _exam_status(CHECKPOINT, outcome(passed)) == "done"
