from dataclasses import replace

import pytest

from tutor.llm.vision_policy import VisionBudget, VisionInputs, mentions_looking, should_attach

BASE = VisionInputs(
    has_frame=True,
    frames_sent=2,
    turns_since_frame=1,
    is_lesson_start=False,
    look_requested=False,
    scene_changed=False,
    learner_text="I like cooking.",
)
ECO = VisionBudget()


@pytest.mark.parametrize(
    ("patch", "budget", "expected"),
    [
        ({}, ECO, False),  # ordinary turn: text observation only
        ({"is_lesson_start": True}, ECO, True),
        ({"learner_text": "Look at this cup"}, ECO, True),
        ({"learner_text": "Cái này tiếng Anh là gì?"}, ECO, True),
        ({"look_requested": True}, ECO, True),
        ({"scene_changed": True}, ECO, False),  # changed, but only 1 turn since last photo
        ({"scene_changed": True, "turns_since_frame": 3}, ECO, True),
        ({"scene_changed": True, "turns_since_frame": None}, ECO, True),
        ({"frames_sent": 15, "is_lesson_start": True}, ECO, False),  # budget spent
        ({"has_frame": False, "is_lesson_start": True}, ECO, False),
        ({"is_lesson_start": True}, VisionBudget(mode="off"), False),
        ({"turns_since_frame": 4}, VisionBudget(mode="rich", max_frames=40), True),
        ({"turns_since_frame": 2}, VisionBudget(mode="rich", max_frames=40), False),
    ],
)
def test_should_attach(patch, budget, expected):
    assert should_attach(budget, replace(BASE, **patch)) is expected


def test_mentions_looking_word_boundaries():
    assert not mentions_looking("I like seeds")  # 'see' inside a word
    assert not mentions_looking(None)
    assert mentions_looking("can you SEE my cat")


def test_hand_and_finger_questions_attach_a_photo():
    assert mentions_looking("and now I raise my hand, how many fingers")
    assert mentions_looking("tôi đang giơ mấy ngón tay")
    assert not mentions_looking("I like handball")  # 'hand' inside a word
