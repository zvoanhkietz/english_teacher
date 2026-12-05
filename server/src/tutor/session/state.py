"""Immutable session state."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from tutor.audio.stt import SttResult
from tutor.llm.vision_policy import VisionBudget

Phase = Literal["idle", "listening", "thinking", "speaking"]
Waiting = Literal["ready", "answer", "bye"]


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
    # A whole sentence (more than short_turn_words words, not dangling): Smart Turn barely told
    # these learners' finished sentences from paused ones (2026-12-01..03, 352 sentences: 8% went on
    # after a score under 0.1, 5% after one over 0.8, none between 0.3 and 0.65), so it is
    # trusted from a lower score, and a low score waits less: a learner who goes on after
    # that is still merged (her reply is cancelled and asked again with all of it).
    normal_complete_threshold: float = 0.30
    low_score_wait_s: float = 0.6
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
    # the longest she waits in silence for a learner who usually pauses long mid-thought (4 s
    # felt slow: with family talking in between, every learned pause reached it, 2026-12-02)
    max_wait_s: float = 2.5
    # added to the learner's own usual mid-turn pause (their 75th percentile)
    patience_margin_s: float = 0.4
    # after "Go on." for a half-finished sentence, this much more time to carry on
    cue_wait_s: float = 2.0
    # the learner starts talking this soon after her reply was first heard: she stops and
    # answers the whole message instead (they had not finished)
    yield_window_s: float = 1.5
    # "speech started" with no recording after this long: the microphone stopped mid-word (a
    # phone suspended it): stop waiting for that speech
    # (15 s cut into a real 19 s answer, 2026-12-02; the phone now ends recordings itself)
    speech_open_max_s: float = 30.0
    # she opens with "Are you ready to start?" in fixed words and Claude is asked nothing until
    # the learner answers (off: Claude greets at once, as before 2026-12-03)
    ready_check: bool = False
    ready_wait_s: float = 15.0  # how long she waits for that answer before asking once more
    # after her last "are you there?", this much more silence and she says goodbye and the
    # lesson closes by itself (None: a silent lesson stays open)
    leave_after_s: float | None = None


@dataclass(frozen=True, slots=True)
class SessionState:
    rules: TurnRules = TurnRules()
    lesson_active: bool = False
    ending: bool = False
    ending_since: float = 0.0  # when stop was pressed (a second press later ends at once)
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
    # she asked "Are you ready to start?" and nobody has answered yet
    awaiting_ready: bool = False
    # her fixed opening words, told to Claude with the first turn she is asked for
    greeted: str | None = None
    # Claude has been told who the learner is and what the lesson is about (her first turn)
    briefed: bool = False
    # what the learner is shown she is waiting for: "ready", "answer", "bye" (see LessonWait)
    waiting: Waiting | None = None
    interrupted_after: str | None = None
    # the learner kept talking before the teacher replied: the next request replaces that one
    resumed: bool = False
    # the learner is mid-utterance (speech.started seen, its audio not arrived yet)
    speech_open: bool = False
    # the learner's silences inside a turn (s), most recent last: how long they usually pause
    pauses: tuple[float, ...] = ()
    # "Go on." was said for the turn being spoken: the next quiet commits it, cut short
    cued: bool = False
    # the learner pressed "wait": no reply and no silence nudge until they speak or release
    holding: bool = False
    # the learner's device dropped mid-lesson and the lesson waits for it (she says nothing)
    disconnected: bool = False
    # a game where one-word answers are normal: no "Go on." after a one-word answer
    short_answers: bool = False
    # she asked the learner to say a given sentence or word: saying just that is a whole answer
    practicing: bool = False
    teacher_audio_at: float | None = None  # when her current reply was first heard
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
