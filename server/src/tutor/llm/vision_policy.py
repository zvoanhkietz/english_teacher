"""When to attach a webcam photo to the teacher's next turn (pure; token-saving by default).

Between photos the teacher only gets a one-line text observation computed locally by
MediaPipe in the browser, so photos are reserved for moments that need real sight.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

CameraMode = Literal["off", "eco", "rich"]
RICH_EVERY_N_TURNS = 4

# Words that ask her to look. Until 2026-12-03 "this", "that", "here", "see", "how many" and
# "colour" alone did too: a quarter of all learner turns carried a photo nobody had asked her to
# look at ("I think that is good"), and each photo is read again on every later turn.
_LOOK_WORDS = re.compile(
    r"\b(?:look|camera|wearing|holding|hand|hands|finger|fingers|raising|waving|pointing"
    r"|raise my|wave my|show(?:ing)? (?:you|me|this|that|it|my)"
    r"|(?:can|do|did) you see|see (?:this|that|it|my|me)"
    r"|what(?:'s| is| are) (?:this|that|these|those|it)|what colou?r is|how many fingers)\b"
    r"|nhìn|xem này|xem nè|cái này|cái kia|đây là|giơ|ngón|màu gì",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class VisionBudget:
    mode: CameraMode = "eco"
    max_frames: int = 8
    min_gap_turns: int = 5


@dataclass(frozen=True, slots=True)
class VisionInputs:
    has_frame: bool
    frames_sent: int
    turns_since_frame: int | None  # None = no photo sent yet this lesson
    is_lesson_start: bool
    look_requested: bool
    scene_changed: bool
    learner_text: str | None


def mentions_looking(text: str | None) -> bool:
    return bool(text and _LOOK_WORDS.search(text))


def should_attach(budget: VisionBudget, v: VisionInputs) -> bool:
    if budget.mode == "off" or not v.has_frame or v.frames_sent >= budget.max_frames:
        return False
    if v.is_lesson_start or v.look_requested or mentions_looking(v.learner_text):
        return True
    gap_ok = v.turns_since_frame is None or v.turns_since_frame >= budget.min_gap_turns
    if v.scene_changed and gap_ok:
        return True
    return budget.mode == "rich" and (
        v.turns_since_frame is None or v.turns_since_frame >= RICH_EVERY_N_TURNS
    )
