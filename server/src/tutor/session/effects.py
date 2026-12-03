"""Effects requested by the reducer; the orchestrator executes them."""

from __future__ import annotations

from dataclasses import dataclass

from tutor.audio.speech_stats import SpeechStats
from tutor.llm.message_builder import TurnContext
from tutor.protocol import ServerMsg


@dataclass(frozen=True, slots=True)
class StartLlm:
    pass


@dataclass(frozen=True, slots=True)
class CloseLlm:
    pass


@dataclass(frozen=True, slots=True)
class RunStt:
    utterance_id: str


@dataclass(frozen=True, slots=True)
class ScoreTurn:
    utterance_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RunTeacherTurn:
    turn_id: int
    ctx: TurnContext
    learner_text: str | None = None
    event: str | None = None
    event_seconds: float | None = None
    started_from: float | None = None  # when the learner's last utterance arrived (metrics)
    attach_image: bool = False
    # the learner's speech in this turn, for the lesson record
    learner_seconds: float = 0.0
    learner_mean_p: float | None = None
    learner_started_at: float | None = None
    # the recordings that make up the learner's turn (for scoring a practice sentence)
    utterance_ids: tuple[str, ...] = ()
    # how fluently it was spoken, from the time of each word
    learner_speech: SpeechStats | None = None
    # words she says without Claude being asked (None: Claude answers), and why
    fixed: str | None = None
    why: str = ""


@dataclass(frozen=True, slots=True)
class CancelTeacherTurn:
    turn_id: int
    # the learner kept talking: their whole message comes again with the next request
    resend: bool = False


@dataclass(frozen=True, slots=True)
class DropAudio:
    utterance_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SendClient:
    msg: ServerMsg


@dataclass(frozen=True, slots=True)
class StartTimer:
    name: str
    seconds: float


@dataclass(frozen=True, slots=True)
class CancelTimer:
    name: str


@dataclass(frozen=True, slots=True)
class SpeakCue:
    """A short listening cue ("Go on.") while the learner is mid-thought; not a teacher turn."""

    text: str


Effect = (
    StartLlm
    | CloseLlm
    | RunStt
    | ScoreTurn
    | RunTeacherTurn
    | CancelTeacherTurn
    | DropAudio
    | SendClient
    | StartTimer
    | CancelTimer
    | SpeakCue
)

FORCE_COMMIT_TIMER = "force_commit"
SILENCE_TIMER = "silence"
SPEECH_TIMER = "speech_open"
FACE_AWAY_TIMER = "face_away"
