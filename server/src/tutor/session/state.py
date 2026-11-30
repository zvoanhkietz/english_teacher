"""Immutable session state."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from tutor.audio.stt import SttResult
from tutor.llm.vision_policy import VisionBudget

Phase = Literal["idle", "listening", "thinking", "speaking"]


@dataclass(frozen=True, slots=True)
class Utterance:
    utterance_id: str
    duration_s: float
    received_at: float
    stt: SttResult | None = None


@dataclass(frozen=True, slots=True)
class TurnRules:
    complete_threshold: float = 0.65
    force_commit_s: float = 1.2
    silence_nudge_s: float = 10.0
    max_silence_nudges: int = 2
    min_utterance_s: float = 0.3
    unclear_probability: float = 0.6
    face_away_s: float = 5.0
    # very short turns ("and", "so I") are usually a pause, not an answer: wait a bit longer
    short_turn_words: int = 3
    short_turn_wait_s: float = 1.5
    # a turn ending on "and", "the", "because"... is a mid-sentence pause, whatever Smart Turn says
    unfinished_wait_s: float = 2.5


@dataclass(frozen=True, slots=True)
class SessionState:
    rules: TurnRules = TurnRules()
    lesson_active: bool = False
    ending: bool = False
    phase: Phase = "idle"
    started_at: float = 0.0
    turn_id: int = 0
    teacher_busy: bool = False  # LLM/TTS still producing for turn_id
    teacher_had_audio: bool = False
    utterances: tuple[Utterance, ...] = ()
    score: float | None = None
    forced: bool = False
    learner_turns: int = 0
    silence_nudges: int = 0
    interrupted_after: str | None = None
    # the learner kept talking before the teacher replied: the next request replaces that one
    resumed: bool = False
    # the learner is mid-utterance (speech.started seen, its audio not arrived yet)
    speech_open: bool = False
    look: str | None = None
    profile: str | None = None
    mission: str | None = None
    # the learner turn the teacher is currently answering (to merge if the learner keeps talking)
    answering: tuple[Utterance, ...] = ()
    # camera (kept across lessons; photos are only attached when vision_policy allows)
    vision: VisionBudget = field(default_factory=VisionBudget)
    has_frame: bool = False
    frame_scene_changed: bool = False
    frames_sent: int = 0
    last_frame_turn: int | None = None
    look_requested: bool = False
    face_present: bool | None = None  # None = no observation yet (camera off / starting)
    looking_at_screen: bool = False
    face_left_reported: bool = False
