"""Executes reducer effects against real (or fake) engines for one client connection."""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import structlog

from tutor.audio.pcm import Audio, concat, f32_from_bytes
from tutor.audio.stt import EMPTY, SttEngine
from tutor.audio.stt import SttResult as Transcript
from tutor.audio.turn_detector import TurnDetector
from tutor.errors import LlmError, ProtocolError, TutorError
from tutor.learner.recorder import LearnerTurnStats, LessonRecorder, LessonStartInfo, NullRecorder
from tutor.llm.avatar_looks import avatar_look
from tutor.llm.base import LlmSession
from tutor.llm.message_builder import event_turn, learner_turn
from tutor.llm.tutor_script import Control
from tutor.llm.vision_policy import VisionBudget
from tutor.protocol import (
    BargeIn,
    ErrorMsg,
    HintRequest,
    LessonEnd,
    LessonReportReady,
    LessonSaved,
    LessonStart,
    Metrics,
    PlaybackIdle,
    RoundResult,
    ServerMsg,
    SpeechAudioHeader,
    SpeechStarted,
    StateMsg,
    SttResult,
    TurnForceEnd,
    VisionFrameHeader,
    VisionObservation,
    VisionOff,
    WordOut,
    encode_binary,
    parse_binary_header,
)
from tutor.session import effects as fx
from tutor.session import events as ev
from tutor.session.journal import Journal, NullJournal
from tutor.session.reducer import reduce
from tutor.session.screening import is_backchannel, is_echo, is_unclear, save_wav
from tutor.session.state import SessionState, TurnRules
from tutor.session.teacher_turn import TeacherTurn, TurnIO, TurnOutcome
from tutor.tts.router import TtsRouter

log = structlog.get_logger(__name__)
# games where the learner answers in a word or two: such answers are never dropped as noise
SHORT_ANSWER_GAMES = ("vocab_guess", "quick_fire", "listen_story", "clarify")
MAX_EXPECTED_CHARS = 60
MAX_UTTERANCE_S = 60
MAX_PENDING_UTTERANCES = 20
STT_CONTEXT_CHARS = 400  # Whisper's prompt holds ~224 tokens; keep the most recent words
JPEG_MAGIC = b"\xff\xd8\xff"
MAX_FRAME_BYTES = 2 * 1024 * 1024
MAX_LATENCY_S = 60.0  # a longer gap is the learner being away, not their reaction time


@dataclass(frozen=True)
class Engines:
    stt: SttEngine
    turn: TurnDetector
    tts: TtsRouter
    llm_factory: Callable[[], LlmSession]


Outgoing = tuple[str, Any]  # ("json", dict) | ("bytes", bytes)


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
        self._pace = "normal"
        self._debug_audio_dir = debug_audio_dir
        self._keep_audio = True  # the learner allows debug recordings (profile setting)
        self._short_answers = False  # a game where one-word answers are normal
        self._expected: tuple[str, ...] = ()  # the word(s) being guessed right now
        self._heard: dict[str, Transcript] = {}  # screened transcripts waiting for RunStt
        self._speaking: TeacherTurn | None = None  # latest teacher turn (for the echo check)
        self._earlier_english: tuple[TeacherTurn, ...] = ()  # the turn before (STT context)
        self._recorder: LessonRecorder = recorder or NullRecorder()
        self._recorder.on_graded(
            lambda lesson_id: self.send(LessonReportReady(lesson_id=lesson_id))
        )
        self._recorder.on_round(lambda r: self.send(RoundResult(**asdict(r))))
        self._starting = False  # a recorded lesson is being opened (async)
        self._idle_at: float | None = None  # when the teacher's audio last finished playing
        self._end_while_opening = False  # "end" pressed before the lesson record was open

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
                self.dispatch(ev.LessonEndRequested(now=now))
            case SpeechStarted():
                self.dispatch(ev.SpeechStarted())
            case BargeIn(turn_id=turn_id, played_ms=played):
                self._journal.write("barge_in", turn=turn_id, played_ms=played)
                self._recorder.event("barge_in")
                self.dispatch(ev.BargeIn(turn_id))
            case TurnForceEnd():
                self.dispatch(ev.ForceEnd())
            case VisionOff():
                self._frame = None  # never send a stale photo after the camera is off
                self.dispatch(ev.CameraOff())
            case HintRequest():
                self._journal.write("hint.request")
                self._recorder.event("hint")
                self.dispatch(ev.HintRequested(now=now))
            case PlaybackIdle(turn_id=turn_id):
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

    def _begin_lesson(self, now: float, avatar: str | None, info: LessonStartInfo) -> None:
        self._journal.start_lesson()
        self._journal.write("lesson.start", avatar=avatar, lesson=info.lesson_id)
        self._keep_audio = info.keep_audio
        self._short_answers = info.mission_type in SHORT_ANSWER_GAMES
        self._expected = ()
        self._idle_at = None
        self.dispatch(
            ev.LessonStarted(
                now=now,
                look=avatar_look(avatar),
                profile=info.profile_text,
                mission=info.mission_text,
            )
        )

    async def _finish_lesson(self) -> None:
        lesson_id = await self._recorder.finish()
        if lesson_id is not None:
            self.send(LessonSaved(lesson_id=lesson_id))

    def on_binary(self, header: dict[str, Any], payload: bytes) -> None:
        head = parse_binary_header(header)
        if isinstance(head, VisionFrameHeader):
            self._on_frame(head, payload)
            return
        audio = f32_from_bytes(payload)
        if len(audio) > MAX_UTTERANCE_S * head.sample_rate:
            raise ProtocolError("utterance too long")
        if head.utterance_id in self._audio or len(self._audio) >= MAX_PENDING_UTTERANCES:
            raise ProtocolError("duplicate or too many pending utterances")
        self._audio[head.utterance_id] = audio
        seconds = len(audio) / head.sample_rate
        self._journal.write(
            "utterance", id=head.utterance_id[:8], seconds=round(seconds, 2), overlap=head.overlap
        )
        if self._debug_audio_dir is not None and self._keep_audio:
            save_wav(self._debug_audio_dir, head.utterance_id, audio, head.sample_rate)
        received_at = time.monotonic()
        self.dispatch(ev.SpeechEnded())
        self._spawn(
            self._screen(head.utterance_id, seconds, received_at, head.overlap),
            f"screen-{head.utterance_id}",
        )

    async def _screen(self, uid: str, seconds: float, received_at: float, overlap: bool) -> None:
        """Transcribe first: only real words (not noise, not the teacher's echo) join the turn,
        so a cough or the teacher's own voice can never interrupt her or cancel a reply."""
        audio = self._audio.get(uid)
        if audio is None:
            return
        result = await self._transcribe(uid, audio, overlap)
        teacher_text = "".join(self._speaking.outcome.spoken) if self._speaking else ""
        echo = overlap and not result.is_empty and is_echo(result.text, teacher_text)
        # also when the learner started just before her audio began (not flagged as overlap)
        over_teacher = overlap or self.state.phase == "speaking"
        heard = not result.is_empty and not echo
        backchannel = over_teacher and heard and is_backchannel(result.text)
        unclear = over_teacher and heard and is_unclear([w.p for w in result.words])
        ignored = "echo" if echo else "backchannel" if backchannel else "unclear" if unclear else ""
        if ignored:
            self._journal.write(ignored, id=uid[:8], text=result.text)
        if result.is_empty or ignored:
            self._audio.pop(uid, None)
            self.dispatch(ev.SpeechDiscarded(now=time.monotonic()))
            return
        self._heard[uid] = result
        self.dispatch(ev.UtteranceReceived(uid, seconds, received_at))

    def _on_frame(self, head: VisionFrameHeader, jpeg: bytes) -> None:
        if not jpeg.startswith(JPEG_MAGIC) or len(jpeg) > MAX_FRAME_BYTES:
            raise ProtocolError("vision frame must be a JPEG under 2 MB")
        self._frame = jpeg
        self.dispatch(ev.FrameReceived(head.scene_changed))

    async def close(self) -> None:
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
                if self._teacher and self._teacher[0] == tid:
                    self._teacher[1].cancel()
            case fx.StartTimer(name=name, seconds=seconds):
                self._start_timer(name, seconds)
            case fx.CancelTimer(name=name):
                timer = self._timers.pop(name, None)
                if timer:
                    timer.cancel()

    def _spawn(self, coro: Any, name: str) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro, name=name)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def _start_llm(self, fut: asyncio.Future[LlmSession]) -> None:
        session = self._engines.llm_factory()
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

    async def _transcribe(self, uid: str, audio: Audio, overlap: bool) -> Transcript:
        t0 = time.monotonic()
        try:
            result = await self._engines.stt.transcribe(
                audio, self._stt_context(), self._expected, self._short_answers and not overlap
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
        self.dispatch(ev.SttDone(uid, result))

    async def _score(self, ids: tuple[str, ...]) -> None:
        audio = concat(tuple(self._audio[i] for i in ids if i in self._audio))
        try:
            prob = await self._engines.turn.completion_probability(audio)
        except Exception:
            log.exception("turn.score_failed")
            prob = 1.0  # fail open: answer rather than hang
        log.info("turn.scored", utterances=len(ids), probability=round(prob, 3))
        self._journal.write("turn.score", utterances=len(ids), p=round(prob, 3))
        self.dispatch(ev.TurnScored(ids, prob))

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
            elif name == fx.FACE_AWAY_TIMER:
                self.dispatch(ev.FaceAwayTimeout(now=time.monotonic()))

        self._timers[name] = asyncio.create_task(fire(), name=f"timer-{name}")

    # ---------- teacher turn ----------
    def _start_teacher(self, effect: fx.RunTeacherTurn) -> None:
        self._record_learner(effect)
        if self._llm is None:
            self.send_error(LlmError("no session"))
            self.dispatch(ev.TeacherTurnFinished(effect.turn_id, False, "", False))
            return
        jpeg = self._frame if effect.attach_image else None
        if effect.learner_text is not None:
            user = learner_turn(effect.ctx, effect.learner_text, jpeg)
        else:
            user = event_turn(effect.ctx, effect.event or "silence", effect.event_seconds, jpeg)
        turn_id = effect.turn_id
        io = TurnIO(
            send_json=self.send,
            send_audio=self.send_audio,
            on_first_audio=lambda: self.dispatch(ev.TeacherAudioStarted(turn_id)),
            on_control=self._on_control,
            pace=lambda: self._pace,
        )
        turn = TeacherTurn(turn_id, self._llm, self._engines.tts, io)
        self._earlier_english = (self._speaking,) if self._speaking else ()
        self._speaking = turn

        async def run() -> None:
            outcome = await turn.run(user)
            e2e = commit = None
            if effect.started_from:
                commit = round((turn.started_at - effect.started_from) * 1000)
                if outcome.first_audio_at:
                    e2e = round((outcome.first_audio_at - effect.started_from) * 1000)
            self.send(Metrics(turn_id=turn_id, ttft_ms=outcome.ttft_ms, e2e_ms=e2e))
            log.info(
                "turn.teacher_done",
                turn_id=turn_id,
                commit_ms=commit,
                ttft_ms=outcome.ttft_ms,
                first_segment_ms=outcome.first_segment_ms,
                first_tts_ms=outcome.first_tts_ms,
                first_audio_ms=outcome.first_audio_ms,
                e2e_ms=e2e,
                interrupted=outcome.interrupted,
            )
            self._journal.write(
                "teacher.reply",
                turn=turn_id,
                said="".join(outcome.spoken).strip(),
                raw="".join(outcome.raw),
                controls=outcome.controls,
                interrupted=outcome.interrupted,
                ttft_ms=outcome.ttft_ms,
                first_segment_ms=outcome.first_segment_ms,
                first_tts_ms=outcome.first_tts_ms,
                first_audio_ms=outcome.first_audio_ms,
                commit_ms=commit,
                e2e_ms=e2e,
            )
            self._record_reply(effect, outcome)
            self.dispatch(
                ev.TeacherTurnFinished(
                    turn_id, outcome.interrupted, "".join(outcome.spoken), outcome.had_audio
                )
            )

        self._teacher = (turn_id, self._spawn(run(), f"teacher-{turn_id}"))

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
        stats = LearnerTurnStats(
            effect.ctx.learner_lang or "en",
            effect.learner_seconds,
            effect.learner_mean_p,
            latency_ms,
        )
        self._recorder.learner_turn(effect.learner_text, stats)

    def _record_reply(self, effect: fx.RunTeacherTurn, outcome: TurnOutcome) -> None:
        english = "".join(outcome.spoken_en).strip()
        spoken_en = set(outcome.spoken_en)
        vietnamese = "".join(s for s in outcome.spoken if s not in spoken_en).strip()
        if effect.event == "silence":
            self._recorder.event("silence")
        if english or vietnamese:
            closing = effect.event == "lesson_end"
            self._recorder.teacher_turn(
                english, outcome.interrupted, closing=closing, text_vi=vietnamese
            )

    def _on_control(self, control: Control) -> None:
        if control.name == "pace":
            self._pace = control.get("value", "normal")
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
        elif control.name == "round":
            self._expected = ()
            self._recorder.round(dict(control.attrs))
        elif control.name == "word":
            self._expected = (control.get("text")[:MAX_EXPECTED_CHARS],)
        elif control.name == "level":
            self._recorder.level(control.get("cefr"), _confidence(control.get("confidence", "0.5")))
