"""Executes reducer effects against real (or fake) engines for one client connection."""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import structlog

from tutor.audio.pcm import Audio, concat, f32_from_bytes, opus_from_bytes
from tutor.audio.pron_engine import PronScorer
from tutor.audio.pron_feedback import focus, teacher_line
from tutor.audio.pronunciation import PronResult
from tutor.audio.stt import EMPTY, SttEngine
from tutor.audio.stt import SttResult as Transcript
from tutor.audio.turn_detector import TurnDetector
from tutor.errors import LlmError, ProtocolError, TutorError
from tutor.learner.challenges import Round, attempted, model_sentence
from tutor.learner.criteria import Criteria, beginner_talk, criteria_for, is_scored
from tutor.learner.mission_progress import Talk, rounds_line, talk_line, talk_missing_vi
from tutor.learner.practice import asked_sentence, asks_again, times_said
from tutor.learner.recorder import LearnerTurnStats, LessonRecorder, LessonStartInfo, NullRecorder
from tutor.llm.avatar_looks import avatar_look
from tutor.llm.base import LlmSession, UserTurn
from tutor.llm.fixed_reply import FixedReply
from tutor.llm.message_builder import event_turn, learner_turn
from tutor.llm.prompts import LessonKind
from tutor.llm.tutor_script import Control
from tutor.llm.usage import Usage
from tutor.llm.vision_policy import VisionBudget
from tutor.protocol import (
    BargeIn,
    ClientDiag,
    ErrorMsg,
    HintRequest,
    LessonEnd,
    LessonInfo,
    LessonReportReady,
    LessonResumed,
    LessonSaved,
    LessonStart,
    Metrics,
    PlaybackIdle,
    PlaybackSegmentEnd,
    PronPhoneOut,
    PronResultMsg,
    PronTipOut,
    PronWordOut,
    RoundResult,
    ServerMsg,
    SpeechAudioHeader,
    SpeechStarted,
    StateMsg,
    SttResult,
    TalkProgress,
    TurnForceEnd,
    TurnHold,
    UiChat,
    UtteranceArrived,
    UtteranceAudioHeader,
    VisionFrameHeader,
    VisionObservation,
    VisionOff,
    WordOut,
    encode_binary,
    parse_binary_header,
)
from tutor.session import effects as fx
from tutor.session import events as ev
from tutor.session.early_stt import EarlyStt, SttArgs
from tutor.session.held_output import HeldOutput
from tutor.session.journal import Journal, NullJournal
from tutor.session.playback import (
    Playback,
    audio_sent,
    heard_by,
    idle_is_early,
    segment_played,
    segment_sent,
)
from tutor.session.reducer import reduce
from tutor.session.screening import is_backchannel, is_echo, is_unclear, save_wav
from tutor.session.state import SessionState, TurnRules
from tutor.session.teacher_turn import TeacherTurn, TurnIO, TurnOutcome
from tutor.tts.base import TtsChunk, pace_for
from tutor.tts.phrase_cache import CachedTts
from tutor.tts.router import TtsRouter
from tutor.tts.sentence_chunker import Segment

log = structlog.get_logger(__name__)
# games where the learner answers in a word or two: such answers are never dropped as noise
SHORT_ANSWER_GAMES = ("vocab_guess", "quick_fire", "listen_story", "clarify")
MAX_EXPECTED_CHARS = 60
MAX_UTTERANCE_S = 60
# After all the audio of a turn has had time to play, a device that still has not said it
# finished is waited for this much longer, then the turn counts as heard.
HEARD_GRACE_S = 2.0
MAX_PENDING_UTTERANCES = 20
STT_CONTEXT_CHARS = 400  # Whisper's prompt holds ~224 tokens; keep the most recent words
JPEG_MAGIC = b"\xff\xd8\xff"
CUE_SEGMENT = 9999  # a listening cue's audio: not one of her turn's segments
CUE_ECHO_S = 4.0  # the microphone may still hear a cue this long after it began
MAX_FRAME_BYTES = 2 * 1024 * 1024
# a free talk past its time waits this long for a quiet moment, then ends anyway
TIME_UP_GRACE_S = 60.0
MAX_LATENCY_S = 60.0  # a longer gap is the learner being away, not their reaction time
MAX_PRACTICE_CHARS = 160  # a practice sentence, not a paragraph
LEFT_BECAUSE = ("not ready", "away")  # why she closed a lesson nobody was answering in
PRON_TIMEOUT_S = 2.0  # her answer never waits longer than this for a measurement


@dataclass(frozen=True)
class Engines:
    stt: SttEngine
    turn: TurnDetector
    tts: TtsRouter
    llm_factory: Callable[[], LlmSession]
    pron: PronScorer | None = None  # None: pronunciation is not measured
    # a teacher fitted to the lesson (her prompt holds that lesson's rules only); None: the
    # same teacher for every lesson, from `llm_factory`
    llm_for: Callable[[LessonKind], LlmSession] | None = None


Outgoing = tuple[str, Any]  # ("json", dict) | ("bytes", bytes)


def turn_tokens(usage: Usage) -> dict[str, int | float] | None:
    """What one reply used, for the lesson journal (None: Claude was never asked)."""
    if usage.empty:
        return None
    return {
        "in": usage.input_tokens,
        "out": usage.output_tokens,
        "cache_read": usage.cache_read_tokens,
        "cache_write": usage.cache_write_tokens,
        "usd": round(usage.cost_usd, 5),
    }


def weak_sounds(result: PronResult) -> tuple[str, ...]:
    """The sounds that were plainly off, as "θ→t" (or "t→∅" when left out), for the record."""
    return tuple(
        f"{p.ipa}→{p.heard or '∅'}" for w in result.words for p in w.phones if p.credit == 0
    )


def pron_message(result: PronResult) -> PronResultMsg:
    """A scored practice sentence as the client shows it: word by word, with one tip."""
    tip = focus(result)
    return PronResultMsg(
        text=result.text,
        percent=result.percent,
        words=tuple(
            PronWordOut(
                word=w.word,
                score=round(w.score, 2),
                phones=tuple(
                    PronPhoneOut(ipa=p.ipa, score=p.score, heard=p.heard) for p in w.phones
                ),
            )
            for w in result.words
        ),
        tip=PronTipOut(
            word=tip.word, ipa=tip.ipa, heard=tip.heard, kind=tip.kind, tip_vi=tip.tip_vi
        )
        if tip
        else None,
    )


def _pass_score(info: LessonStartInfo) -> int | None:
    """The score that passes the lesson's mission, when it is an everyday mission played in
    rounds (an exam brings its own demands, and Emma is not told how it is going)."""
    if info.exam or info.band is None or not is_scored(info.mission_type):
        return None
    return criteria_for(info.mission_type, info.band).pass_score


def _talk_goal(info: LessonStartInfo) -> Criteria | None:
    """What an everyday conversation mission asks (turns, a share of the talking). None for
    an exam (Emma is not told how it is going), a mission played in rounds, or no mission."""
    if info.exam or info.band is None or info.goal_turns <= 0 or is_scored(info.mission_type):
        return None
    return criteria_for(info.mission_type, info.band)


def _confidence(raw: str) -> float:
    try:
        return min(1.0, max(0.0, float(raw)))
    except ValueError:
        return 0.5


class Orchestrator:
    def __init__(
        self,
        engines: Engines,
        rules: TurnRules,
        profile: str | None = None,
        vision: VisionBudget | None = None,
        journal: Journal | None = None,
        debug_audio_dir: Path | None = None,
        recorder: LessonRecorder | None = None,
    ) -> None:
        self._engines = engines
        self._journal: Journal = journal or NullJournal()
        self.state = SessionState(rules=rules, profile=profile, vision=vision or VisionBudget())
        self._frame: bytes | None = None  # latest webcam JPEG, RAM only, never written to disk
        self.outbox: asyncio.Queue[Outgoing] = asyncio.Queue()
        self._audio: dict[str, Audio] = {}
        self._tasks: set[asyncio.Task[Any]] = set()
        self._timers: dict[str, asyncio.Task[None]] = {}
        self._llm: asyncio.Future[LlmSession] | None = None
        self._teacher: tuple[int, asyncio.Task[None]] | None = None
        self._level: str | None = None  # the learner's level: it sets how fast she speaks
        self._slow = False  # she was asked to slow down (<pace value="slow"/>)
        self._debug_audio_dir = debug_audio_dir
        self._keep_audio = True  # the learner allows debug recordings (profile setting)
        self._short_answers = False  # a game where one-word answers are normal
        self._expected: tuple[str, ...] = ()  # the word(s) being guessed right now
        self._shadowing = False  # a lesson where every "Say: …" sentence is practice
        self._exam = False  # exam conditions: hint requests are ignored
        self._lesson_kind = LessonKind()  # what the lesson does: picks the teacher's prompt
        self._practice = ""  # the sentence the learner is asked to say now
        self._drill = ""  # a <drill/> in the turn being spoken: the practice once she is done
        self._practice_audio: dict[str, Audio] = {}  # recordings kept while practice is on
        # the conversation panel: unknown counts as open (reading is assumed until told otherwise)
        self._chat_open = True
        self._saw_text = True  # it was open at some point since her current turn began
        self._heard: dict[str, Transcript] = {}  # screened transcripts waiting for RunStt
        self._speaking: TeacherTurn | None = None  # latest teacher turn (for the echo check)
        self._earlier_english: tuple[TeacherTurn, ...] = ()  # the turn before (STT context)
        self._recorder: LessonRecorder = recorder or NullRecorder()
        self._recorder.on_graded(
            lambda lesson_id: self.send(LessonReportReady(lesson_id=lesson_id))
        )
        self._recorder.on_round(self._round_kept)
        self._rounds: tuple[Round, ...] = ()  # the running lesson's rounds, as the app has them
        self._goal_rounds = 0  # rounds its mission asks for (0: not played in rounds)
        self._pass_score: int | None = None  # the score that passes it (None: an exam, a talk)
        self._how: str | None = None  # how to talk to this learner (a beginner), told once
        self._talk = Talk()  # the running lesson's talking, as its report will count it
        self._talk_goal: Criteria | None = None  # what a conversation mission asks of it
        self._band = 0  # the band the mission is pitched at
        self._starting = False  # a recorded lesson is being opened (async)
        self._idle_at: float | None = None  # when the teacher's audio last finished playing
        self._end_while_opening = False  # "end" pressed before the lesson record was open
        # whose lesson this is and since when (ISO), for the admin page's "live" mark
        self._live: tuple[str | None, str] | None = None
        self._cue: tuple[str, float] | None = None  # the last listening cue and when it began
        self._screening = 0  # recordings being checked for real words right now
        self._early = EarlyStt(engines.stt)  # a preview transcribed ahead (early_stt.py)
        self._goodbye = False  # this reply closes the lesson (the teacher's <end/>)
        self._held: tuple[int, HeldOutput] | None = None  # the current reply's output gate
        self._playback = Playback()  # how far the device is with playing her words
        self._cue_audio: dict[tuple[str, str], tuple[TtsChunk, ...]] = {}  # synthesized once
        # how long the next lesson may last (a free talk: learner/free_talk.py), set by the gate
        self._next_limit: float | None = None
        self._ends_at: float | None = None  # when the app ends this lesson (monotonic)
        self._lesson_no = 0  # counts lessons: a time limit belongs to the one it was set for
        self._away_since: float | None = None  # the device dropped then (session/parking.py)

    # ---------- inbound ----------
    def dispatch(self, event: ev.Event) -> None:
        self.state, effects = reduce(self.state, event)
        for effect in effects:
            self._apply(effect)

    def on_json(self, msg: Any) -> None:
        now = time.monotonic()
        match msg:
            case LessonStart(avatar=avatar, profile_id=profile_id, mission_id=mission_id):
                if self.state.lesson_active or self._starting:
                    return
                self._live = (profile_id, datetime.now(UTC).isoformat(timespec="seconds"))
                if profile_id is None:
                    self._begin_lesson(now, avatar, LessonStartInfo())
                else:
                    self._starting = True
                    self._spawn(self._open_lesson(avatar, profile_id, mission_id), "lesson-open")
            case LessonEnd():
                if self._starting:
                    self._end_while_opening = True
                    return
                self._journal.write("lesson.end")
                self._early.drop()
                self.dispatch(ev.LessonEndRequested(now=now))
            case SpeechStarted():
                self.dispatch(ev.SpeechStarted())
            case BargeIn(turn_id=turn_id, played_ms=played):
                self._journal.write("barge_in", turn=turn_id, played_ms=played)
                self._recorder.event("barge_in")
                self.dispatch(ev.BargeIn(turn_id))
            case TurnForceEnd():
                self.dispatch(ev.ForceEnd(by_learner=True))
            case TurnHold(on=on):
                if self._exam:
                    return  # no time out in an exam: fluency is measured
                self._journal.write("turn.hold", on=on)
                self.dispatch(ev.HoldChanged(on, now))
            case VisionOff():
                self._frame = None  # never send a stale photo after the camera is off
                self.dispatch(ev.CameraOff())
            case ClientDiag(what=what, detail=detail):
                self._journal.write("client", what=what, detail=detail)
            case UiChat(open=is_open):
                self._chat_open = is_open
                self._saw_text = self._saw_text or is_open
            case HintRequest():
                if self._exam:
                    return  # no help in an exam, whatever the screen shows
                self._journal.write("hint.request")
                self._recorder.event("hint")
                self.dispatch(ev.HintRequested(now=now))
            case PlaybackSegmentEnd(turn_id=turn_id, segment_id=segment_id):
                self._playback = segment_played(self._playback, turn_id, segment_id)
            case PlaybackIdle(turn_id=turn_id):
                if idle_is_early(self._playback, turn_id):
                    # its queue ran empty between two sentences: she is still talking
                    self._journal.write("idle.early", turn=turn_id)
                    self._spawn(self._heard_later(turn_id), f"heard-{turn_id}")
                    return
                self._idle_at = now
                self.dispatch(ev.PlaybackIdle(turn_id))
            case VisionObservation(face_present=present, looking_at_screen=looking):
                self.dispatch(ev.FaceObserved(present, looking, now))
            case _:
                log.debug("ws.ignored", type=getattr(msg, "type", "?"))

    async def _open_lesson(
        self, avatar: str | None, profile_id: str, mission_id: str | None
    ) -> None:
        """Open the lesson record and fetch what the teacher remembers about this learner."""
        try:
            info = await self._recorder.begin(profile_id, mission_id)
        except TutorError as exc:  # unknown profile, storage down: teach anyway, unrecorded
            self.send_error(exc)
            info = LessonStartInfo(keep_audio=False)  # unknown learner: keep nothing
        finally:
            self._starting = False
        if self._end_while_opening:  # they changed their mind before it began
            self._end_while_opening = False
            await self._recorder.finish()
            self.send(StateMsg(state="idle"))
            return
        self._begin_lesson(time.monotonic(), avatar, info)

    def limit_next_lesson(self, seconds: float | None) -> None:
        """The lesson about to start ends after `seconds` (None: no limit)."""
        self._next_limit = seconds

    def _begin_lesson(self, now: float, avatar: str | None, info: LessonStartInfo) -> None:
        limit, self._next_limit = self._next_limit, None
        self._ends_at = now + limit if limit else None
        self._lesson_no += 1
        self._journal.start_lesson()
        self._journal.write(
            "lesson.start",
            avatar=avatar,
            lesson=info.lesson_id,
            mission=info.mission_type,
            exam=info.exam,
        )
        self._keep_audio = info.keep_audio
        self._level, self._slow = info.cefr, False
        self._short_answers = info.mission_type in SHORT_ANSWER_GAMES
        self._expected = ()
        self._shadowing = info.mission_type == "shadowing"
        self._exam = info.exam
        self._lesson_kind = LessonKind(info.mission_type, info.exam)
        self._rounds, self._goal_rounds = (), info.goal_rounds
        self._pass_score = _pass_score(info)
        self._talk, self._talk_goal, self._band = Talk(), _talk_goal(info), info.band or 0
        self._how = None if info.exam else beginner_talk(info.cefr)  # an exam is not made easier
        if info.exam:  # the screen keeps the chat closed; opening it is reported and counted
            self._chat_open = self._saw_text = False
        if info.lesson_id is not None:
            self.send(
                LessonInfo(
                    exam=info.exam,
                    mission_type=info.mission_type,
                    turns=info.goal_turns,
                    rounds=info.goal_rounds,
                    time_limit_s=round(limit) if limit else 0,
                )
            )
        if limit is not None:
            self._journal.write("lesson.limit", seconds=round(limit))
            self._spawn(self._end_when_time_is_up(limit, self._lesson_no), "time-limit")
        self._practice = self._drill = ""
        self._practice_audio.clear()
        self._idle_at = None
        self._playback = Playback()
        self._spawn(self._warm_models(), "warm-models")
        self.dispatch(
            ev.LessonStarted(
                now=now,
                look=avatar_look(avatar),
                profile=info.profile_text,
                mission=info.mission_text,
                short_answers=self._short_answers,
                name=info.name,
            )
        )

    async def _end_when_time_is_up(self, seconds: float, lesson_no: int) -> None:
        """The free talk's time is up: she says goodbye at the next quiet moment, and after a
        grace period the lesson ends whatever is going on."""
        await asyncio.sleep(seconds)
        deadline = time.monotonic() + TIME_UP_GRACE_S
        if self._lesson_no == lesson_no and self.state.lesson_active:
            self._journal.write("lesson.time_up")
        while self._lesson_no == lesson_no and self.state.lesson_active and not self.state.ending:
            if time.monotonic() >= deadline:
                self.dispatch(ev.LessonEndRequested(now=time.monotonic()))
                return
            self.dispatch(ev.TimeUp(now=time.monotonic()))
            await asyncio.sleep(1.0)

    async def _warm_models(self) -> None:
        """Models unused for hours answer slowly the first time: wake them while Emma greets."""
        started = time.monotonic()
        await self._engines.stt.warm()
        if self._engines.pron is not None:
            await self._engines.pron.warm()
        self._journal.write("models.warm", ms=round((time.monotonic() - started) * 1000))

    @property
    def _pace(self) -> str:
        """How fast she speaks now: set by the learner's level, slower when asked."""
        return pace_for(self._level, self._slow)

    async def _finish_lesson(self) -> None:
        lesson_id = await self._recorder.finish()
        if lesson_id is not None:
            self.send(LessonSaved(lesson_id=lesson_id))

    def on_binary(self, header: dict[str, Any], payload: bytes, via: str = "socket") -> None:
        """`via`: the road it came by, "socket" or "direct" (written in the journal)."""
        head = parse_binary_header(header)
        if isinstance(head, VisionFrameHeader):
            self._on_frame(head, payload)
            return
        audio = self._recording(head, payload)
        if audio is None:
            return
        if head.preview:
            self._on_preview(head, audio)
            return
        if head.utterance_id in self._audio or len(self._audio) >= MAX_PENDING_UTTERANCES:
            raise ProtocolError("duplicate or too many pending utterances")
        self.send(UtteranceArrived(utterance_id=head.utterance_id))
        self._audio[head.utterance_id] = audio
        if self._engines.pron is not None:
            self._keep_for_practice(head.utterance_id, audio)
        seconds = len(audio) / head.sample_rate
        self._journal.write(
            "utterance",
            id=head.utterance_id[:8],
            seconds=round(seconds, 2),
            overlap=head.overlap,
            codec=head.codec,
            kb=round(len(payload) / 1024, 1),
            via=via,
        )
        if self._debug_audio_dir is not None and self._keep_audio:
            save_wav(self._debug_audio_dir, head.utterance_id, audio, head.sample_rate)
        received_at = time.monotonic()
        self.dispatch(ev.SpeechEnded())
        self._screening += 1
        self._spawn(
            self._screened(head.utterance_id, seconds, received_at, head.overlap, head.early_id),
            f"screen-{head.utterance_id}",
        )

    def _on_preview(self, head: UtteranceAudioHeader, audio: Audio) -> None:
        """What the learner said so far: transcribed ahead while their device waits to be
        sure they finished. Only in a lesson, and never in place of a real recording's turn."""
        if not self.state.lesson_active:
            return
        args = self._stt_args(head.overlap)
        what = self._early.start(head.utterance_id, audio, args, busy=self._screening > 0)
        self._journal.write(
            "stt.ahead",
            id=head.utterance_id[:8],
            seconds=round(len(audio) / head.sample_rate, 2),
            started=what,
        )

    def _recording(self, head: UtteranceAudioHeader, payload: bytes) -> Audio | None:
        """The learner's voice as samples. A compressed recording that cannot be read is asked
        for again as raw samples (None): the lesson goes on."""
        if head.codec == "f32":
            audio = f32_from_bytes(payload)
            if len(audio) > MAX_UTTERANCE_S * head.sample_rate:
                raise ProtocolError("utterance too long")
            return audio
        try:
            return opus_from_bytes(payload, MAX_UTTERANCE_S)
        except ValueError as exc:
            self._journal.write("utterance.unreadable", id=head.utterance_id[:8], why=str(exc)[:80])
            self.send(UtteranceArrived(utterance_id=head.utterance_id, ok=False))
            return None

    async def _screened(
        self, uid: str, seconds: float, received_at: float, overlap: bool, early_id: str | None
    ) -> None:
        try:
            await self._screen(uid, seconds, received_at, overlap, early_id)
        finally:
            self._screening -= 1
            self._release_held()  # noise: her held words go out (real words cancelled them)

    def _learner_may_be_speaking(self) -> bool:
        """A "speech started" not yet resolved into words or noise."""
        return self.state.speech_open or self._screening > 0

    def _release_held(self) -> None:
        if self._held is not None:
            self._held[1].release()

    async def _screen(
        self,
        uid: str,
        seconds: float,
        received_at: float,
        overlap: bool,
        early_id: str | None = None,
    ) -> None:
        """Transcribe first: only real words (not noise, not the teacher's echo) join the turn,
        so a cough or the teacher's own voice can never interrupt her or cancel a reply."""
        audio = self._audio.get(uid)
        if audio is None:
            return
        result = await self._transcribe(uid, audio, overlap, early_id)
        teacher_text = "".join(self._speaking.outcome.spoken) if self._speaking else ""
        echo = (overlap and not result.is_empty and is_echo(result.text, teacher_text)) or (
            self._cue_echo(result.text, received_at)
        )
        # also when the learner started just before her audio began (not flagged as overlap),
        # and while her very first words are still on their way: a noise as the lesson opens
        # ("I have to go.", p 0.22, journal 2026-12-02 21:49) must not cost her greeting
        opening = self.state.turn_id <= 1 and self.state.phase == "thinking"
        over_teacher = overlap or self.state.phase == "speaking" or opening
        heard = not result.is_empty and not echo
        backchannel = over_teacher and heard and is_backchannel(result.text)
        unclear = over_teacher and heard and is_unclear([w.p for w in result.words])
        ignored = "echo" if echo else "backchannel" if backchannel else "unclear" if unclear else ""
        if ignored:
            self._journal.write(ignored, id=uid[:8], text=result.text)
        if result.is_empty or ignored:
            self._audio.pop(uid, None)
            self._practice_audio.pop(uid, None)
            self.dispatch(ev.SpeechDiscarded(now=time.monotonic()))
            return
        self._heard[uid] = result
        self.dispatch(ev.UtteranceReceived(uid, seconds, received_at))

    def _cue_echo(self, heard: str, received_at: float) -> bool:
        """Her own "Go on." picked up by the microphone (it plays outside her turns)."""
        if self._cue is None or not heard.strip():
            return False
        text, at = self._cue
        return received_at - at < CUE_ECHO_S and is_echo(heard, text)

    def _on_frame(self, head: VisionFrameHeader, jpeg: bytes) -> None:
        if not jpeg.startswith(JPEG_MAGIC) or len(jpeg) > MAX_FRAME_BYTES:
            raise ProtocolError("vision frame must be a JPEG under 2 MB")
        self._frame = jpeg
        self.dispatch(ev.FrameReceived(head.scene_changed))

    def note_silent(self, seconds: float) -> None:
        """The device went silent on a connection that never closed (keep_alive.py)."""
        if self.in_lesson:
            self._journal.write("socket.silent", seconds=round(seconds))

    # ---------- the device drops and comes back (session/parking.py) ----------
    def pause_for_reconnect(self) -> None:
        """Its socket closed mid-lesson: the lesson waits. Her reply in progress and what the
        learner was saying are lost with the connection; she says nothing meanwhile."""
        self._early.drop()
        self._away_since = time.monotonic()
        self._journal.write("socket.lost")
        self.dispatch(ev.ConnectionLost(now=self._away_since))

    def resume_after_reconnect(self) -> int:
        """The same learner's new socket took this lesson back (its outbox already emptied of
        what was meant for the old one, and `ready` sent): the app is told, then she welcomes
        them back. Returns how long they were away (s)."""
        now = time.monotonic()
        away = round(now - (self._away_since or now))
        self._away_since = None
        self._playback = Playback()
        self._journal.write("socket.back", seconds=away)
        self._recorder.event("reconnected")
        self.send(LessonResumed(ok=True, away_s=away))
        self.dispatch(ev.ConnectionBack(now=now, away_s=float(away)))
        return away

    def drop_queued_output(self) -> None:
        """Nothing written for a socket that is gone reaches the next one."""
        while not self.outbox.empty():
            self.outbox.get_nowait()

    def note_dropped(self) -> None:
        """Nobody came back for it: it closes as dropped, not as given up (learner/grading.py)."""
        self._journal.write("socket.gave_up")
        self._recorder.event("dropped")

    async def close(self) -> None:
        self._early.drop()
        if self.in_lesson:
            self._journal.write("socket.closed")  # the connection dropped in mid-lesson
        tasks = [*self._tasks, *self._timers.values()]
        for task in tasks:
            task.cancel()
        # cancelled teacher turns still record what was said; wait for them before closing
        await asyncio.gather(*tasks, return_exceptions=True)
        with contextlib.suppress(Exception):  # tab closed mid-lesson: keep the lesson
            await self._recorder.finish()
        self._journal.close()
        if self._llm is not None and self._llm.done() and not self._llm.exception():
            with contextlib.suppress(Exception):
                await self._llm.result().close()

    # ---------- outbound ----------
    def send(self, msg: ServerMsg) -> None:
        self.outbox.put_nowait(("json", msg.to_wire()))

    def send_audio(self, header: SpeechAudioHeader, pcm: bytes) -> None:
        self.outbox.put_nowait(("bytes", encode_binary(header.to_wire(), pcm)))

    @property
    def in_lesson(self) -> bool:
        """In a lesson with Emma, or opening one."""
        return self.state.lesson_active or self._starting

    @property
    def live_profile(self) -> tuple[str, str] | None:
        """(profile id, since when) of the lesson going on now; None between lessons."""
        if not self.in_lesson or self._live is None or self._live[0] is None:
            return None
        return (self._live[0], self._live[1])

    def send_error(self, exc: TutorError) -> None:
        self._journal.write("error", code=exc.code, detail=str(exc)[:200])
        self.send(ErrorMsg(code=exc.code, message_vi=exc.message_vi, recoverable=exc.recoverable))

    # ---------- effects ----------
    def _apply(self, effect: fx.Effect) -> None:
        match effect:
            case fx.SendClient(msg=msg):
                self.send(msg)
            case fx.StartLlm():
                self._llm = asyncio.get_running_loop().create_future()
                self._spawn(self._start_llm(self._llm), "llm-start")
            case fx.CloseLlm():
                self._journal.write("lesson.closed")  # her last words were heard: it is over
                self._spawn(self._close_llm(), "llm-close")
                self._spawn(self._finish_lesson(), "lesson-finish")
            case fx.RunStt(utterance_id=uid):
                # already transcribed by _screen; dispatch after this reduction finishes
                asyncio.get_running_loop().call_soon(self._stt, uid)
            case fx.ScoreTurn(utterance_ids=ids):
                self._spawn(self._score(ids), "score")
            case fx.DropAudio(utterance_ids=ids):
                for uid in ids:
                    self._audio.pop(uid, None)
                    self._heard.pop(uid, None)
            case fx.RunTeacherTurn():
                self._journal.write(
                    "teacher.request",
                    turn=effect.turn_id,
                    learner=effect.learner_text,
                    trigger=effect.event,
                    image=effect.attach_image,
                    unclear=[w for w, _ in effect.ctx.unclear_words],
                    interrupted_after=effect.ctx.interrupted_after,
                )
                self._start_teacher(effect)
            case fx.CancelTeacherTurn(turn_id=tid, resend=resend):
                self._journal.write("teacher.cancel", turn=tid)
                if resend:
                    self._recorder.retract_learner_turn()
                    self._talk_now(self._talk.taken_back())
                if self._held and self._held[0] == tid:
                    self._held[1].drop()  # held words of a cancelled reply are never heard
                if self._teacher and self._teacher[0] == tid:
                    self._teacher[1].cancel()
            case fx.StartTimer(name=name, seconds=seconds):
                self._start_timer(name, seconds)
            case fx.CancelTimer(name=name):
                timer = self._timers.pop(name, None)
                if timer:
                    timer.cancel()
            case fx.SpeakCue(text=text):
                self._journal.write("cue", text=text)
                self._spawn(self._speak_cue(text, self.state.turn_id), "cue")

    def _spawn(self, coro: Any, name: str) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro, name=name)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def _start_llm(self, fut: asyncio.Future[LlmSession]) -> None:
        fitted = self._engines.llm_for
        session = fitted(self._lesson_kind) if fitted else self._engines.llm_factory()
        try:
            await session.start()
            fut.set_result(session)
        except TutorError as exc:
            self.send_error(exc)
            fut.set_exception(exc)
        except Exception as exc:
            log.exception("llm.start_failed")
            wrapped = LlmError(str(exc))
            self.send_error(wrapped)
            fut.set_exception(wrapped)

    async def _close_llm(self) -> None:
        fut, self._llm = self._llm, None
        if fut is not None and fut.done() and not fut.exception():
            await fut.result().close()

    def _stt_context(self) -> str:
        """The teacher's English words from her last two turns: a learner repeating a model
        sentence ("One more time!") is heard correctly even a turn after she modelled it."""
        turns = [*self._earlier_english, self._speaking] if self._speaking else []
        text = " ".join("".join(t.outcome.spoken_en).strip() for t in turns if t is not None)
        return text.strip()[-STT_CONTEXT_CHARS:]

    def _stt_args(self, overlap: bool) -> SttArgs:
        return SttArgs(self._stt_context(), self._expected, self._short_answers and not overlap)

    async def _transcribe(
        self, uid: str, audio: Audio, overlap: bool, early_id: str | None = None
    ) -> Transcript:
        t0 = time.monotonic()
        args = self._stt_args(overlap)
        # the preview's transcript when this recording only added silence to it (early_stt.py)
        ahead = await self._early.take(early_id, args)
        result = ahead
        if result is None:
            try:
                result = await self._engines.stt.transcribe(
                    audio, args.context, args.expected, args.short_answers
                )
            except TutorError as exc:
                self.send_error(exc)
                result = EMPTY
        ms = round((time.monotonic() - t0) * 1000)
        log.info("turn.stt_done", utterance=uid, ms=ms, chars=len(result.text))
        probs = [w.p for w in result.words]
        self._journal.write(
            "stt",
            id=uid[:8],
            ms=ms,
            text=result.text,
            lang=result.language,
            mean_p=round(sum(probs) / len(probs), 2) if probs else None,
            dropped=result.is_empty,
            reason=result.drop_reason or None,
            raw=result.raw_text if result.is_empty or result.raw_text != result.text else None,
            no_speech=result.no_speech_prob,
            logprob=result.avg_logprob,
            overlap=overlap,
            early=True if ahead is not None else None,  # ms: what was left to wait for
        )
        return result

    def _stt(self, uid: str) -> None:
        result = self._heard.pop(uid, EMPTY)
        if not result.is_empty:
            self.send(
                SttResult(
                    utterance_id=uid,
                    text=result.text,
                    language=result.language,
                    words=tuple(
                        WordOut(w=w.w, start=w.start, end=w.end, p=w.p) for w in result.words
                    ),
                )
            )
        self.dispatch(ev.SttDone(uid, result, time.monotonic()))

    async def _score(self, ids: tuple[str, ...]) -> None:
        audio = concat(tuple(self._audio[i] for i in ids if i in self._audio))
        try:
            prob = await self._engines.turn.completion_probability(audio)
        except Exception:
            log.exception("turn.score_failed")
            prob = 1.0  # fail open: answer rather than hang
        log.info("turn.scored", utterances=len(ids), probability=round(prob, 3))
        self._journal.write("turn.score", utterances=len(ids), p=round(prob, 3))
        self.dispatch(ev.TurnScored(ids, prob, time.monotonic()))

    def _start_timer(self, name: str, seconds: float) -> None:
        old = self._timers.pop(name, None)
        if old:
            old.cancel()

        async def fire() -> None:
            await asyncio.sleep(seconds)
            self._timers.pop(name, None)
            if name == fx.FORCE_COMMIT_TIMER:
                self.dispatch(ev.ForceEnd())
            elif name == fx.SILENCE_TIMER:
                self.dispatch(ev.SilenceTimeout(now=time.monotonic()))
            elif name == fx.SPEECH_TIMER:
                self._journal.write("speech.stale")
                self.dispatch(ev.SpeechStale(now=time.monotonic()))
                self._release_held()
            elif name == fx.FACE_AWAY_TIMER:
                self.dispatch(ev.FaceAwayTimeout(now=time.monotonic()))

        self._timers[name] = asyncio.create_task(fire(), name=f"timer-{name}")

    async def _speak_cue(self, text: str, turn_id: int) -> None:
        """A short "Go on." while the learner thinks, played outside her turns (no caption)."""
        key = (text, self._pace)
        try:
            if key not in self._cue_audio:
                segment = Segment("en", text)
                self._cue_audio[key] = tuple(
                    [c async for c in self._engines.tts.synthesize(segment, self._pace)]
                )
        except TutorError as exc:
            log.warning("cue.failed", code=exc.code)
            return
        if self.state.turn_id != turn_id or not self.state.utterances or self.state.speech_open:
            return  # they started talking again (or she answered) while it was made
        self._cue = (text, time.monotonic())
        chunks = self._cue_audio[key]
        for seq, chunk in enumerate(chunks):
            header = SpeechAudioHeader(
                turn_id=turn_id,
                segment_id=CUE_SEGMENT,
                seq=seq,
                sample_rate=self._engines.tts.sample_rate,
                last=seq == len(chunks) - 1,
                cue=True,
            )
            self.send_audio(header, chunk.pcm16)

    # ---------- teacher turn ----------
    def _start_teacher(self, effect: fx.RunTeacherTurn) -> None:
        self._record_learner(effect)
        if self._llm is None:
            self.send_error(LlmError("no session"))
            self.dispatch(ev.TeacherTurnFinished(effect.turn_id, False, "", False))
            return
        turn_id = effect.turn_id
        held = HeldOutput(self._learner_may_be_speaking)
        self._held = (turn_id, held)

        def first_audio() -> None:
            self.dispatch(ev.TeacherAudioStarted(turn_id, time.monotonic()))

        io = TurnIO(
            send_json=lambda msg: held.send(lambda: self.send(msg)),
            send_audio=lambda header, pcm: held.send(
                lambda: self._send_speech(header, pcm), audio=bool(pcm)
            ),
            on_first_audio=lambda: held.send(first_audio),
            on_control=self._on_control,
            pace=lambda: self._pace,
        )
        # her fixed words (hello, "still there?", goodbyes) are read once and kept: phrase_cache
        tts = self._engines.tts if effect.fixed is None else CachedTts(self._engines.tts)
        turn = TeacherTurn(turn_id, self._teacher_for(effect, self._llm), tts, io)
        jpeg = self._frame if effect.attach_image else None
        run = self._run_teacher(effect, turn, jpeg, self._practice, held)
        self._teacher = (turn_id, self._spawn(run, f"teacher-{turn_id}"))

    def _teacher_for(
        self, effect: fx.RunTeacherTurn, claude: Awaitable[LlmSession]
    ) -> Awaitable[LlmSession]:
        """Who answers this turn: Claude, or nobody when the session logic gave her fixed
        words to say (the question whether they are ready, a goodbye to an empty room)."""
        if effect.fixed is None:
            return claude
        self._journal.write("teacher.fixed", turn=effect.turn_id, why=effect.why)
        if effect.why in LEFT_BECAUSE:  # nobody pressed stop: she closes the lesson herself
            self._journal.write("lesson.end", by="teacher", why=effect.why)
        fixed: asyncio.Future[LlmSession] = asyncio.get_running_loop().create_future()
        fixed.set_result(FixedReply(effect.fixed))
        return fixed

    async def _heard_later(self, turn_id: int) -> None:
        """An "idle" was taken as early. If the device never says more, the turn counts as
        heard once all the audio sent for it has had time to play (see playback.py)."""
        while self._playback.turn_id == turn_id and idle_is_early(self._playback, turn_id):
            due = heard_by(self._playback)
            wait = HEARD_GRACE_S if due is None else due + HEARD_GRACE_S - time.monotonic()
            if wait <= 0 and not self.state.teacher_busy:
                self._journal.write("idle.assumed", turn=turn_id)
                self._idle_at = time.monotonic()
                self.dispatch(ev.PlaybackIdle(turn_id))
                return
            await asyncio.sleep(max(wait, 0.2))

    def _send_speech(self, header: SpeechAudioHeader, pcm: bytes) -> None:
        self._playback = audio_sent(
            self._playback,
            header.turn_id,
            len(pcm) / 2 / header.sample_rate,
            time.monotonic(),
        )
        """Her words go out; the last chunk of a segment is noted (see playback.py)."""
        if header.last:
            self._playback = segment_sent(self._playback, header.turn_id, header.segment_id)
        self.send_audio(header, pcm)

    async def _run_teacher(
        self,
        effect: fx.RunTeacherTurn,
        turn: TeacherTurn,
        jpeg: bytes | None,
        practice: str,
        held: HeldOutput,
    ) -> None:
        try:
            fixed = effect.fixed is not None  # nothing is sent to Claude: nothing to build
            user = UserTurn("") if fixed else await self._user_turn(effect, jpeg, practice)
        except asyncio.CancelledError:
            # the learner kept talking while their sentence was being measured: like a turn
            # interrupted before its first word (the sentence and its recordings are kept)
            self.dispatch(ev.TeacherTurnFinished(effect.turn_id, True, "", False))
            return
        self._earlier_english = (self._speaking,) if self._speaking else ()
        self._speaking = turn
        self._saw_text = self._chat_open  # from here on, for the learner's next turn
        outcome = await turn.run(user)
        try:
            await held.settled()  # her words may be waiting for the learner to stop speaking
        except asyncio.CancelledError:
            outcome.interrupted = True  # the learner went on: this reply is dropped unheard
        if outcome.interrupted and not held.heard:
            held.drop()
            outcome = replace(outcome, spoken=[], spoken_en=[], had_audio=False)
            self._journal.write("teacher.unheard", turn=effect.turn_id)
        self._log_reply(effect, turn, outcome)
        self._record_reply(effect, outcome)
        said = "".join(outcome.spoken)
        if self._goodbye and not outcome.interrupted and effect.event != "lesson_end":
            # she closed the lesson herself (<end/>): no "stop" needed, no second goodbye
            self._journal.write("lesson.end", by="teacher")
            self.dispatch(ev.TeacherSaidGoodbye(effect.turn_id, time.monotonic()))
        self._goodbye = False
        self.dispatch(
            ev.TeacherTurnFinished(effect.turn_id, outcome.interrupted, said, outcome.had_audio)
        )

    def _time_left(self) -> float | None:
        """How long the lesson still has (seconds), told to her each turn: without it she once
        promised "no limit" just before the app ended the lesson."""
        if self._ends_at is None:
            return None
        return max(0.0, self._ends_at - time.monotonic())

    async def _user_turn(
        self, effect: fx.RunTeacherTurn, jpeg: bytes | None, practice: str
    ) -> UserTurn:
        """What she is sent: an event, or the learner's words (with how a practice sentence
        sounded, measured first so that she answers knowing it)."""
        progress = rounds_line(self._rounds, self._goal_rounds, self._pass_score) or talk_line(
            self._talk, self._talk_goal, self._band
        )
        # the turn that briefs her (it carries the profile) also says how to talk to them
        how = self._how if effect.ctx.profile else None
        told = replace(effect.ctx, progress=progress, how=how, time_left_s=self._time_left())
        if effect.learner_text is None:
            return event_turn(told, effect.event or "silence", effect.event_seconds, jpeg)
        measured = await self._measure(effect, practice)
        ctx = replace(told, pron=teacher_line(measured)) if measured else told
        return learner_turn(ctx, effect.learner_text, jpeg)

    def _talk_now(self, talk: Talk) -> None:
        """The talking changed: counted for Emma's next turn, and for a conversation mission
        shown on the screen."""
        self._talk, asked = talk, self._talk_goal
        if asked is None:
            return
        missing = talk_missing_vi(talk, asked, self._band)
        self.send(
            TalkProgress(
                share=round(talk.share * 100),
                need_share=round(asked.talk_share * 100),
                reached=not missing,
                missing_vi=missing,
            )
        )

    def _round_kept(self, scored: Round) -> None:
        """A round the recorder kept: counted for Emma's next turn, and shown on the screen."""
        self._rounds = (*self._rounds, scored)
        self.send(RoundResult(**asdict(scored)))

    def _log_reply(
        self, effect: fx.RunTeacherTurn, turn: TeacherTurn, outcome: TurnOutcome
    ) -> None:
        e2e = commit = None
        if effect.started_from:
            commit = round((turn.started_at - effect.started_from) * 1000)
            if outcome.first_audio_at:
                e2e = round((outcome.first_audio_at - effect.started_from) * 1000)
        self.send(Metrics(turn_id=effect.turn_id, ttft_ms=outcome.ttft_ms, e2e_ms=e2e))
        timing = {
            "ttft_ms": outcome.ttft_ms,
            "first_segment_ms": outcome.first_segment_ms,
            "first_tts_ms": outcome.first_tts_ms,
            "first_audio_ms": outcome.first_audio_ms,
            "commit_ms": commit,
            "e2e_ms": e2e,
        }
        log.info(
            "turn.teacher_done", turn_id=effect.turn_id, interrupted=outcome.interrupted, **timing
        )
        self._journal.write(
            "teacher.reply",
            turn=effect.turn_id,
            said="".join(outcome.spoken).strip(),
            raw="".join(outcome.raw),
            controls=outcome.controls,
            interrupted=outcome.interrupted,
            tokens=turn_tokens(outcome.usage),
            audio_kb=round(outcome.audio_bytes / 1024, 1),
            first_kb=(
                round(outcome.first_chunk_bytes / 1024, 1)
                if outcome.first_chunk_bytes is not None
                else None
            ),
            **timing,
        )

    async def _measure(self, effect: fx.RunTeacherTurn, practice: str) -> PronResult | None:
        """How clearly the learner said the sentence they were asked to say, if they said it."""
        scorer = self._engines.pron
        if scorer is None or not practice:
            return None
        held = self._practice_audio
        audio = concat(tuple(held[i] for i in effect.utterance_ids if i in held))
        if len(audio) == 0:
            return None
        t0 = time.monotonic()
        try:
            # "say it two or three times" comes as one recording: compare it that many times
            target = " ".join([practice] * times_said(practice, effect.learner_text or ""))
            result = await asyncio.wait_for(scorer.score(audio, target), PRON_TIMEOUT_S)
        except TimeoutError:  # the scorer is busy or still loading: answer without it
            log.warning("turn.pron_timeout")
            result = None
        ms = round((time.monotonic() - t0) * 1000)
        if result is None or not attempted(practice, effect.learner_text or "", result.percent):
            # they said something else: their sounds against this sentence would mean nothing
            self._journal.write("pron", turn=effect.turn_id, ms=ms, skipped=True)
            return None
        line = teacher_line(result)
        log.info("turn.pron_done", ms=ms, percent=result.percent)
        self._journal.write("pron", turn=effect.turn_id, ms=ms, percent=result.percent, line=line)
        self.send(pron_message(result))
        self._recorder.pronounced(result.percent, practice, weak_sounds(result))
        return result

    def _keep_for_practice(self, uid: str, audio: Audio) -> None:
        """Hold a recording until her next whole turn: the audio of a committed turn is
        dropped before her answer starts, and a practice sentence is measured after that."""
        if len(self._practice_audio) >= MAX_PENDING_UTTERANCES:
            self._practice_audio.pop(next(iter(self._practice_audio)))  # the oldest goes
        self._practice_audio[uid] = audio

    def _next_practice(self, effect: fx.RunTeacherTurn, english: str, interrupted: bool) -> None:
        """What the learner is asked to say after this turn of hers: the sentence of her
        <drill/> tag, or the one she asks for in her own words ("Say it like this: …")."""
        drill, self._drill = self._drill, ""
        if interrupted:
            # she was cut off (the learner kept talking, or spoke over her): half a sentence
            # is not a new sentence, and the recordings so far belong to the turn that comes
            return
        said = model_sentence(english) if self._shadowing else asked_sentence(english)
        nudge = effect.learner_text is None and effect.event != "lesson_start"
        # a nudge, a hint or "One more time!" names no new sentence: the one she asked for
        # before still stands
        keep = self._practice if (nudge or self._shadowing or asks_again(english)) else ""
        self._practice = (drill or said or keep)[:MAX_PRACTICE_CHARS]
        self._practice_audio.clear()
        if bool(self._practice) != self.state.practicing:
            self.dispatch(ev.PracticeChanged(bool(self._practice)))

    def _latency_ms(self, effect: fx.RunTeacherTurn) -> int | None:
        """How long the learner took to start answering after the teacher stopped talking."""
        if self._idle_at is None or effect.learner_started_at is None:
            return None
        gap = effect.learner_started_at - self._idle_at
        return round(gap * 1000) if 0 <= gap <= MAX_LATENCY_S else None

    def _record_learner(self, effect: fx.RunTeacherTurn) -> None:
        """Record what the learner said as soon as their turn is committed, so it is kept
        whatever happens to the reply (lesson ended, tab closed, barge-in)."""
        latency_ms = self._latency_ms(effect)
        self._idle_at = None  # consumed: the next reaction time starts when she finishes again
        if effect.learner_text is None:
            return
        speech = effect.learner_speech
        stats = LearnerTurnStats(
            effect.ctx.learner_lang or "en",
            effect.learner_seconds,
            effect.learner_mean_p,
            latency_ms,
            speech.speech_s if speech else None,
            speech.pauses if speech else None,
            speech.runs if speech else None,
            self._saw_text,
        )
        self._recorder.learner_turn(effect.learner_text, stats)
        self._talk_now(self._talk.heard(effect.learner_text, stats.seconds, stats.lang))

    def _record_reply(self, effect: fx.RunTeacherTurn, outcome: TurnOutcome) -> None:
        english = "".join(outcome.spoken_en).strip()
        spoken_en = set(outcome.spoken_en)
        vietnamese = "".join(s for s in outcome.spoken if s not in spoken_en).strip()
        if effect.fixed is None:  # fixed words ask for no sentence and leave the asked one be
            self._next_practice(effect, english, outcome.interrupted)
        self._recorder.ai_usage(outcome.usage)
        if effect.event == "silence":
            self._recorder.event("silence")
        if english or vietnamese:
            # her goodbye is the lesson's recap, unless it was fixed words to an empty room
            closing = effect.event == "lesson_end" and effect.fixed is None
            # help in Vietnamese opens the turn (llm/prompts.py OUTPUT FORMAT): keep that order
            vi_first = bool(vietnamese) and outcome.spoken[0] not in spoken_en
            self._recorder.teacher_turn(
                english,
                outcome.interrupted,
                closing=closing,
                text_vi=vietnamese,
                vi_first=vi_first,
            )
            self._talk_now(self._talk.answered(english, vietnamese))

    def _on_control(self, control: Control) -> None:
        if control.name == "pace":
            self._slow = control.get("value", "normal") == "slow"
        elif control.name == "look":
            self.dispatch(ev.LookRequested())
        elif control.name == "fix":
            self._recorder.mistake(
                control.get("kind"),
                control.get("said"),
                control.get("better"),
                control.get("why_vi"),
            )
        elif control.name == "note":
            self._recorder.note(control.get("text"))
        elif control.name == "alert":
            self._recorder.alert(control.get("kind"), control.get("why_vi"))
        elif control.name == "round":
            self._expected = ()
            self._recorder.round(dict(control.attrs))
        elif control.name == "drill":
            self._drill = " ".join(control.get("text").split())
        elif control.name == "word":
            self._expected = (control.get("text")[:MAX_EXPECTED_CHARS],)
        elif control.name == "end":
            self._goodbye = True
        elif control.name == "level":
            self._level = control.get("cefr") or self._level  # her pace follows her estimate
            self._recorder.level(control.get("cefr"), _confidence(control.get("confidence", "0.5")))
