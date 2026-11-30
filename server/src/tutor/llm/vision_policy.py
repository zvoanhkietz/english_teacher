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

_LOOK_WORDS = re.compile(
    r"\b(look|see|this|that|these|those|here|show|showing|wearing|holding|camera"
    r"|hand|hands|finger|fingers|raise|raising|wave|waving|point|pointing|colou?r|how many)\b"
    r"|nhìn|xem|cái này|cái kia|đây là|giơ|ngón|mấy|màu",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class VisionBudget:
    mode: CameraMode = "eco"
    max_frames: int = 15
    min_gap_turns: int = 3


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
