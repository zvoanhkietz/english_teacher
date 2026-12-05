"""WebSocket protocol.

Text frames are JSON; binary frames are `u32 LE header_len | header JSON | payload`.
"""

from __future__ import annotations

import json
import struct
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
)
from pydantic.alias_generators import to_camel

from tutor.errors import ProtocolError

MAX_HEADER_BYTES = 64 * 1024
MAX_PAYLOAD_BYTES = 8 * 1024 * 1024
_HEADER_LEN = struct.Struct("<I")
DIAG_DETAIL_MAX = 400


def _cut_detail(value: object) -> object:
    return value[:DIAG_DETAIL_MAX] if isinstance(value, str) else value


class _Msg(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, frozen=True)

    def to_wire(self) -> dict[str, Any]:
        return self.model_dump(by_alias=True, mode="json")


# ---------- client -> server ----------
class Hello(_Msg):
    type: Literal["hello"]
    client_version: str
    token: str
    headphones: bool = False
    # the app can open a direct path to this Mac for what it sends (see direct_link.py)
    direct: bool = False
    # its connection dropped in mid-lesson: put it back into that lesson (session/parking.py).
    # False with a lesson still waiting for this account: that lesson closes now
    resume: bool = False


class LessonStart(_Msg):
    type: Literal["lesson.start"]
    # which character the learner sees (web/src/config.ts AVATARS key), for llm/avatar_looks.py
    avatar: str | None = Field(default=None, max_length=32)
    # who is learning (a profile id from /api/profiles); without it the lesson is not saved
    profile_id: str | None = Field(default=None, max_length=64)
    mission_id: str | None = Field(default=None, max_length=64)


class LessonEnd(_Msg):
    type: Literal["lesson.end"]


class UtteranceAudioHeader(_Msg):
    type: Literal["utterance.audio"]
    utterance_id: str
    sample_rate: Literal[16000]
    # the learner started speaking while the teacher's audio was playing
    overlap: bool = False
    # "f32": raw float32 samples; "opus": an Ogg Opus file (much smaller on a weak connection)
    codec: Literal["f32", "opus"] = "f32"
    # what the learner said so far, sent while the device still waits to be sure they finished:
    # transcribed ahead (session/early_stt.py), never a recording of its own
    preview: bool = False
    # the preview this recording only added silence to: its transcript may be used
    early_id: str | None = Field(default=None, max_length=64)


class SpeechStarted(_Msg):
    type: Literal["speech.started"]


class BargeIn(_Msg):
    type: Literal["barge_in"]
    turn_id: int
    segment_id: int
    played_ms: int = Field(ge=0)


class TurnForceEnd(_Msg):
    type: Literal["turn.force_end"]


class TurnHold(_Msg):
    """The learner pressed "Đợi đã" (on) or released it (off): they are thinking."""

    type: Literal["turn.hold"]
    on: bool


class RtcAnswer(_Msg):
    """The device's answer to `rtc.offer`: its side of the direct path."""

    type: Literal["rtc.answer"]
    sdp: str = Field(max_length=20_000)


class RtcRelay(_Msg):
    """The socket is slow and the direct path did not open: offer it again with the TURN relay
    (only then: the relay is the one road that costs, turn.py)."""

    type: Literal["rtc.relay"]


class VisionOff(_Msg):
    """The learner turned the camera off: forget the last photo."""

    type: Literal["vision.off"]


class HintRequest(_Msg):
    """The learner pressed 'Gợi ý': they do not know what to say."""

    type: Literal["hint.request"]


class ClientDiag(_Msg):
    """What the learner's device did with the microphone (kept in the local lesson journal
    only), to see why a phone loses or delays speech."""

    type: Literal["diag"]
    what: str = Field(max_length=40)
    # cut, not refused: a refused line came back to the learner as a red error that covered the
    # call's buttons, every 10 s (2026-12-03, once the microphone line grew past 200)
    detail: Annotated[str, BeforeValidator(_cut_detail)] = ""


class UiChat(_Msg):
    """The conversation panel was opened or closed: with it open the learner can read what
    Emma says, so listening is not what answers her."""

    type: Literal["ui.chat"]
    open: bool


class PlaybackSegmentEnd(_Msg):
    type: Literal["playback.segment_end"]
    turn_id: int
    segment_id: int


class PlaybackIdle(_Msg):
    type: Literal["playback.idle"]
    turn_id: int


class VisionObservation(_Msg):
    """Computed locally by MediaPipe in the browser; costs ~20 tokens instead of a photo."""

    type: Literal["vision.observation"]
    face_present: bool
    looking_at_screen: bool = False


class Pong(_Msg):
    """The answer to the server's ping: this device still hears the server."""

    type: Literal["pong"]


class VisionFrameHeader(_Msg):
    type: Literal["vision.frame"]
    width: int = Field(gt=0, le=1920)
    height: int = Field(gt=0, le=1920)
    scene_changed: bool = False


ClientJson = Annotated[
    Hello
    | LessonStart
    | LessonEnd
    | SpeechStarted
    | BargeIn
    | TurnForceEnd
    | TurnHold
    | ClientDiag
    | HintRequest
    | UiChat
    | VisionOff
    | RtcAnswer
    | RtcRelay
    | Pong
    | PlaybackSegmentEnd
    | PlaybackIdle
    | VisionObservation,
    Field(discriminator="type"),
]
_client_json = TypeAdapter(ClientJson)


# ---------- server -> client ----------
class LessonGoal(_Msg):
    """When a lesson counts (for XP and the streak): shown as progress on the call screen."""

    seconds: int
    turns: int
    rounds: int


class Ready(_Msg):
    type: Literal["ready"] = "ready"
    models: dict[str, str]
    lesson_goal: LessonGoal | None = None
    # this server reads recordings sent as Ogg Opus (an app talking to an older server that
    # does not say so keeps sending raw samples)
    opus: bool = True
    # this server transcribes previews ahead (an older one would take them for recordings)
    early: bool = False


class LessonInfo(_Msg):
    """Sent when a lesson begins: what it asks, and whether it is an exam (the screen then
    keeps the chat closed and the hint button off)."""

    type: Literal["lesson.info"] = "lesson.info"
    exam: bool = False
    mission_type: str | None = None
    turns: int = 0  # learner turns the mission asks for (0: it does not count turns)
    rounds: int = 0
    # a free talk ends by itself after this long (0: no limit; learner/free_talk.py)
    time_limit_s: int = 0


class LessonWait(_Msg):
    """What Emma is waiting for, shown next to her: "ready" (she asked if they are ready),
    "answer" (she asked if they are still there), "bye" (she is leaving); None: nothing."""

    type: Literal["lesson.wait"] = "lesson.wait"
    what: Literal["ready", "answer", "bye"] | None = None


class StateMsg(_Msg):
    type: Literal["state"] = "state"
    state: Literal["idle", "listening", "thinking", "speaking"]


class WordOut(_Msg):
    w: str
    start: float
    end: float
    p: float


class SttResult(_Msg):
    type: Literal["stt.result"] = "stt.result"
    utterance_id: str
    text: str
    language: str
    words: tuple[WordOut, ...]


class TurnPending(_Msg):
    type: Literal["turn.pending"] = "turn.pending"


class SpeechSegment(_Msg):
    type: Literal["speech.segment"] = "speech.segment"
    turn_id: int
    segment_id: int
    lang: Literal["en", "vi"]
    text: str
    # a gesture the teacher makes as this segment starts playing (in time with her words)
    gesture: str | None = None
    # the feeling her face shows from this segment on (same timing as the gesture)
    mood: str | None = None
    # the turn's main request: highlighted on screen (said after a beat, a little slower)
    ask: bool = False


class SpeechAudioHeader(_Msg):
    type: Literal["speech.audio"] = "speech.audio"
    turn_id: int
    segment_id: int
    seq: int
    sample_rate: int
    last: bool
    lang: Literal["en", "vi"] = "en"
    words: tuple[str, ...] = ()
    wtimes: tuple[int, ...] = ()
    wdurations: tuple[int, ...] = ()
    # a short listening cue ("Go on.") while the learner thinks: played aside from her turns
    cue: bool = False
    # this piece's place in her turn (0, 1, 2…): it may come by two roads (the socket and the
    # direct path), and the device plays each once, in this order (None: a cue)
    order: int | None = None


class AvatarMood(_Msg):
    type: Literal["avatar.mood"] = "avatar.mood"
    name: str


class AvatarGesture(_Msg):
    type: Literal["avatar.gesture"] = "avatar.gesture"
    name: str


class VisionRequest(_Msg):
    """The teacher asked to look (<look/>): client sends a fresh frame now."""

    type: Literal["vision.request"] = "vision.request"


class Correction(_Msg):
    type: Literal["correction"] = "correction"
    kind: str
    said: str
    better: str
    why_vi: str


class Level(_Msg):
    type: Literal["level"] = "level"
    cefr: str
    confidence: float


class BargeConfirm(_Msg):
    """Real learner words were heard over the teacher: stop her audio for this turn."""

    type: Literal["barge.confirm"] = "barge.confirm"
    turn_id: int


class LessonSaved(_Msg):
    """The lesson that just ended is stored; the client may show it."""

    type: Literal["lesson.saved"] = "lesson.saved"
    lesson_id: str


class LessonResumed(_Msg):
    """The answer to `hello.resume`: ok, the lesson goes on (she speaks next); not ok, it is
    over (it waited too long, or ended meanwhile) and the app ends it on its side too."""

    type: Literal["lesson.resumed"] = "lesson.resumed"
    ok: bool
    away_s: int = 0


class LessonReportReady(_Msg):
    """Grading of a lesson finished (or failed): the client may reload its report."""

    type: Literal["lesson.report_ready"] = "lesson.report_ready"
    lesson_id: str


class PronPhoneOut(_Msg):
    ipa: str
    score: float
    heard: str  # "" when the sound was left out


class PronWordOut(_Msg):
    word: str
    score: float  # 0..1
    phones: tuple[PronPhoneOut, ...]


class PronTipOut(_Msg):
    word: str
    ipa: str
    heard: str
    kind: str  # swap | final | missing | unclear
    tip_vi: str


class PronResultMsg(_Msg):
    """How clearly the learner said the sentence they were asked to say (a hint, not a mark)."""

    type: Literal["pron.result"] = "pron.result"
    text: str
    percent: int
    words: tuple[PronWordOut, ...]
    tip: PronTipOut | None = None


class TalkProgress(_Msg):
    """How a conversation mission stands (learner/mission_progress.py): shown next to the
    clock, so the screen never says "reached" while the mission would not pass."""

    type: Literal["talk.progress"] = "talk.progress"
    share: int  # the learner's share of the talking so far, in percent
    need_share: int  # the share that passes
    reached: bool  # turns, share and the other numbers are all there
    missing_vi: str = ""  # what is still missing, for the learner


class RoundResult(_Msg):
    """One challenge round was scored: show it to the learner."""

    type: Literal["round.result"] = "round.result"
    kind: str
    item: str
    points: int
    max_points: int
    meaning_vi: str = ""
    hints: int = 0
    solved: bool = True
    percent: int | None = None
    said: str = ""


class TurnEnd(_Msg):
    type: Literal["turn.end"] = "turn.end"
    turn_id: int
    interrupted: bool


class Metrics(_Msg):
    type: Literal["metrics"] = "metrics"
    turn_id: int
    stt_ms: int | None = None
    ttft_ms: int | None = None
    tts_first_ms: int | None = None
    e2e_ms: int | None = Field(default=None, alias="e2eMs")


class IceServerOut(_Msg):
    urls: tuple[str, ...]
    username: str | None = None
    credential: str | None = None


class RtcOffer(_Msg):
    """An invitation to send straight to this Mac instead of through the socket: the server's
    side of a peer connection, and the servers that tell a device its public address."""

    type: Literal["rtc.offer"] = "rtc.offer"
    sdp: str
    stun: tuple[str, ...] = ()
    # a relay to meet on when the device is away from home (short-lived credentials: turn.py)
    ice: tuple[IceServerOut, ...] = ()


class UtteranceArrived(_Msg):
    """A recording reached the server: the app measures how long its upload took. `ok` false:
    it could not be read, send it again as raw samples."""

    type: Literal["utterance.received"] = "utterance.received"
    utterance_id: str
    ok: bool = True


class Ping(_Msg):
    """Sent every few seconds on an open socket: a device that stops hearing these knows its
    connection died without closing (main.py keep_alive)."""

    type: Literal["ping"] = "ping"


class ErrorMsg(_Msg):
    type: Literal["error"] = "error"
    code: str
    message_vi: str
    recoverable: bool


ServerMsg = (
    BargeConfirm
    | RtcOffer
    | UtteranceArrived
    | AvatarMood
    | AvatarGesture
    | VisionRequest
    | Ready
    | LessonInfo
    | StateMsg
    | LessonWait
    | SttResult
    | TurnPending
    | SpeechSegment
    | Correction
    | Level
    | TurnEnd
    | LessonSaved
    | LessonResumed
    | LessonReportReady
    | RoundResult
    | TalkProgress
    | PronResultMsg
    | Metrics
    | Ping
    | ErrorMsg
)


# ---------- codecs ----------
def parse_client_json(raw: str) -> ClientJson:
    try:
        return _client_json.validate_json(raw)
    except ValidationError as exc:
        raise ProtocolError(f"bad client message: {exc.errors()[:1]}") from exc


def encode_binary(header: dict[str, Any], payload: bytes) -> bytes:
    head = json.dumps(header, ensure_ascii=False, separators=(",", ":")).encode()
    if len(head) > MAX_HEADER_BYTES or len(payload) > MAX_PAYLOAD_BYTES:
        raise ProtocolError("binary frame too large")
    return _HEADER_LEN.pack(len(head)) + head + payload


def decode_binary(frame: bytes) -> tuple[dict[str, Any], bytes]:
    if len(frame) < _HEADER_LEN.size:
        raise ProtocolError("binary frame too short")
    (head_len,) = _HEADER_LEN.unpack_from(frame)
    if head_len > MAX_HEADER_BYTES or _HEADER_LEN.size + head_len > len(frame):
        raise ProtocolError("bad binary header length")
    payload = frame[_HEADER_LEN.size + head_len :]
    if len(payload) > MAX_PAYLOAD_BYTES:
        raise ProtocolError("binary payload too large")
    try:
        header = json.loads(frame[_HEADER_LEN.size : _HEADER_LEN.size + head_len])
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProtocolError("binary header is not JSON") from exc
    if not isinstance(header, dict):
        raise ProtocolError("binary header must be an object")
    return header, payload


def parse_binary_header(header: dict[str, Any]) -> UtteranceAudioHeader | VisionFrameHeader:
    try:
        if header.get("type") == "vision.frame":
            return VisionFrameHeader.model_validate(header)
        return UtteranceAudioHeader.model_validate(header)
    except ValidationError as exc:
        raise ProtocolError("bad binary header") from exc
