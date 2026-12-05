"""Events fed to the session reducer (from the client, engines and timers)."""

from __future__ import annotations

from dataclasses import dataclass

from tutor.audio.stt import SttResult


@dataclass(frozen=True, slots=True)
class LessonStarted:
    now: float
    look: str | None = None  # how the teacher's avatar looks (llm/avatar_looks.py)
    profile: str | None = None  # what the teacher remembers about this learner (learner/memory.py)
    mission: str | None = None  # today's goal, if the learner picked one
    short_answers: bool = False  # a game answered in a word or two
    name: str | None = None  # what she calls the learner in her first words


@dataclass(frozen=True, slots=True)
class LessonEndRequested:
    now: float


@dataclass(frozen=True, slots=True)
class TeacherSaidGoodbye:
    """The learner asked to stop and the teacher's reply was her goodbye (<end/>): the lesson
    closes once it has played, with no second goodbye."""

    turn_id: int
    now: float


@dataclass(frozen=True, slots=True)
class HintRequested:
    now: float


@dataclass(frozen=True, slots=True)
class UtteranceReceived:
    utterance_id: str
    duration_s: float
    now: float


@dataclass(frozen=True, slots=True)
class SttDone:
    utterance_id: str
    result: SttResult
    now: float = 0.0


@dataclass(frozen=True, slots=True)
class TurnScored:
    utterance_ids: tuple[str, ...]
    probability: float
    now: float = 0.0


@dataclass(frozen=True, slots=True)
class ForceEnd:
    """Learner pressed 'I'm done' (`by_learner`) or the force-commit timer fired."""

    by_learner: bool = False


@dataclass(frozen=True, slots=True)
class SpeechStarted:
    pass


@dataclass(frozen=True, slots=True)
class SpeechEnded:
    """An utterance's audio arrived (it is screened next)."""


@dataclass(frozen=True, slots=True)
class SpeechStale:
    """Speech started long ago and no recording came: the microphone stopped mid-word."""

    now: float = 0.0


@dataclass(frozen=True, slots=True)
class SpeechDiscarded:
    """An utterance turned out to be noise or the teacher's echo (dropped before the reducer)."""

    now: float = 0.0


@dataclass(frozen=True, slots=True)
class TeacherAudioStarted:
    turn_id: int
    now: float = 0.0


@dataclass(frozen=True, slots=True)
class TeacherTurnFinished:
    turn_id: int
    interrupted: bool
    spoken_text: str
    had_audio: bool


@dataclass(frozen=True, slots=True)
class PlaybackIdle:
    turn_id: int


@dataclass(frozen=True, slots=True)
class BargeIn:
    turn_id: int


@dataclass(frozen=True, slots=True)
class SilenceTimeout:
    now: float


@dataclass(frozen=True, slots=True)
class TimeUp:
    """The free talk's time ran out: she says goodbye at the next quiet moment."""

    now: float


@dataclass(frozen=True, slots=True)
class HoldChanged:
    """The learner pressed "wait" (on) or released it (off)."""

    on: bool
    now: float


@dataclass(frozen=True, slots=True)
class PracticeChanged:
    """She asked the learner to say a given sentence (on), or that is over (off)."""

    on: bool


@dataclass(frozen=True, slots=True)
class CameraOff:
    pass


@dataclass(frozen=True, slots=True)
class FrameReceived:
    scene_changed: bool


@dataclass(frozen=True, slots=True)
class FaceObserved:
    present: bool
    looking_at_screen: bool
    now: float


@dataclass(frozen=True, slots=True)
class FaceAwayTimeout:
    now: float


@dataclass(frozen=True, slots=True)
class LookRequested:
    pass


@dataclass(frozen=True, slots=True)
class ConnectionLost:
    """The learner's device dropped mid-lesson: the lesson waits for it (main.py ParkedLessons)."""

    now: float


@dataclass(frozen=True, slots=True)
class ConnectionBack:
    """The same learner is connected again after `away_s` seconds: she picks the lesson up."""

    now: float
    away_s: float


Event = (
    LessonStarted
    | LessonEndRequested
    | TimeUp
    | TeacherSaidGoodbye
    | HintRequested
    | CameraOff
    | UtteranceReceived
    | SttDone
    | TurnScored
    | ForceEnd
    | SpeechStarted
    | SpeechDiscarded
    | SpeechStale
    | SpeechEnded
    | TeacherAudioStarted
    | TeacherTurnFinished
    | PlaybackIdle
    | BargeIn
    | SilenceTimeout
    | HoldChanged
    | PracticeChanged
    | FrameReceived
    | FaceObserved
    | FaceAwayTimeout
    | LookRequested
    | ConnectionLost
    | ConnectionBack
)
