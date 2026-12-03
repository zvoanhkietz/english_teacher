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
        ({"scene_changed": True, "turns_since_frame": 4}, ECO, False),  # still too soon
        ({"scene_changed": True, "turns_since_frame": 5}, ECO, True),
        ({"scene_changed": True, "turns_since_frame": None}, ECO, True),
        ({"frames_sent": 8, "is_lesson_start": True}, ECO, False),  # budget spent
        ({"frames_sent": 7, "is_lesson_start": True}, ECO, True),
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


@pytest.mark.parametrize(
    "said",
    [
        "I think that is a good idea",
        "this morning I went to school",
        "here is my answer",
        "I see what you mean",
        "how many people are in your family",
        "my favourite colour is blue",
        "I watch a show on TV",
        "con xem phim hoạt hình",
        "mấy giờ rồi",
    ],
)
def test_everyday_words_do_not_send_a_photo(said):
    assert not mentions_looking(said)


@pytest.mark.parametrize(
    "said",
    [
        "What is this?",
        "what's that",
        "Can you see it?",
        "do you see my drawing",
        "let me show you my cat",
        "what color is my shirt",
        "look!",
        "I am holding a book",
        "cô nhìn nè",
        "cái này màu gì",
    ],
)
def test_asking_her_to_look_sends_a_photo(said):
    assert mentions_looking(said)
