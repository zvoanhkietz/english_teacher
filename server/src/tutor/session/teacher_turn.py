"""One teacher turn: LLM stream -> TutorScript -> sentences -> TTS -> client."""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

import structlog

from tutor.errors import LlmError, TutorError
from tutor.llm.base import LlmDelta, LlmDone, LlmSession, UserTurn
from tutor.llm.tutor_script import Control, Speech, TutorScriptParser
from tutor.llm.usage import Usage
from tutor.protocol import (
    AvatarGesture,
    AvatarMood,
    Correction,
    ErrorMsg,
    Level,
    ServerMsg,
    SpeechAudioHeader,
    SpeechSegment,
)
from tutor.tts.base import TtsChunk, WordTiming, slower, with_tone
from tutor.tts.phrase_cache import Synth
from tutor.tts.sentence_chunker import Segment, SentenceChunker

log = structlog.get_logger(__name__)

# a beat of silence before the turn's main request, so the ear knows the question is coming
# (learners with weak listening lost it among her other sentences, 2026-12-04)
ASK_PAUSE_MS = 600
# her voice goes to the device in pieces of at least this much audio (a voice that streams in
# small pieces, VieNeu: 0.12-0.3 s each, 2026-12-05) ...
FRAME_MIN_MS = 500
# ... unless the first piece held has waited this long (a slow voice is not slowed further)
FRAME_HOLD_S = 0.25


@dataclass
class TurnOutcome:
    interrupted: bool = False
    spoken: list[str] = field(default_factory=list)
    had_audio: bool = False
    ttft_ms: int | None = None
    first_segment_ms: int | None = None  # first sentence ready for TTS, from turn start
    first_audio_ms: int | None = None  # first audio sent, from turn start
    first_audio_at: float | None = None
    first_tts_ms: int | None = None  # synthesis time of the first segment (TTS speed check)
    controls: list[str] = field(default_factory=list)  # e.g. 'mood:happy', 'fix:grammar'
    raw: list[str] = field(default_factory=list)  # the model's text with tags, for the journal
    usage: Usage = field(default_factory=Usage)  # what Claude used for this turn (tokens and cost)
    spoken_en: list[str] = field(default_factory=list)  # English speech only (STT context)
    audio_bytes: int = 0  # all of her audio sent for this turn (the downstream's load)
    first_chunk_bytes: int | None = None  # the first piece the learner has to receive


@dataclass(frozen=True)
class TurnIO:
    send_json: Callable[[ServerMsg], None]
    send_audio: Callable[[SpeechAudioHeader, bytes], None]
    on_first_audio: Callable[[], None]
    on_control: Callable[[Control], None]
    pace: Callable[[], str]


class TeacherTurn:
    def __init__(self, turn_id: int, llm: Awaitable[LlmSession], tts: Synth, io: TurnIO):
        self._turn_id = turn_id
        self._order = 0  # every audio piece of the turn, numbered (the device plays them in order)
        self._llm = llm
        self._tts = tts
        self._io = io
        self.outcome = TurnOutcome()
        self._segments: asyncio.Queue[tuple[Segment, str | None, str | None] | None] = (
            asyncio.Queue()
        )
        # a gesture and a mood wait for the words they go with: Claude writes faster than she speaks
        self._pending_gesture: str | None = None
        self._pending_mood: str | None = None
        self._tone: str | None = None  # her feeling from the last mood on: how she says things
        self._parser = TutorScriptParser()
        self._chunker = SentenceChunker()
        self._next_segment = 0
        self._t0 = time.monotonic()

    async def run(self, turn: UserTurn) -> TurnOutcome:
        speaker = asyncio.create_task(self._speak(), name=f"speak-{self._turn_id}")
        llm: LlmSession | None = None
        try:
            llm = await self._llm
            async for item in llm.send(turn):
                if isinstance(item, LlmDelta):
                    if self.outcome.ttft_ms is None:
                        self.outcome.ttft_ms = self._since_start()
                    self.outcome.raw.append(item.text)
                    self._route(self._parser.feed(item.text))
                elif isinstance(item, LlmDone):
                    self.outcome.usage = item.usage
                    break
            self._route(self._parser.flush())
            self._queue(self._chunker.flush())
            await self._segments.put(None)
            await speaker
            # a mood or gesture written after her last words has no sentence to wait for: it is
            # shown once she has said everything (her speech lags far behind Claude's writing)
            if self._pending_mood:
                self._io.send_json(AvatarMood(name=self._pending_mood))
                self._pending_mood = None
            if self._pending_gesture:
                self._io.send_json(AvatarGesture(name=self._pending_gesture))
                self._pending_gesture = None
        except asyncio.CancelledError:
            self.outcome.interrupted = True
            speaker.cancel()
            if llm is not None:
                with contextlib.suppress(Exception):
                    await llm.interrupt(turn)
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await speaker
        except TutorError as exc:
            self._report(exc)
            speaker.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await speaker
        except Exception as exc:  # never let a turn crash the connection
            log.exception("turn.failed", turn_id=self._turn_id)
            self._report(LlmError(str(exc)))
            speaker.cancel()
        return self.outcome

    def _report(self, exc: TutorError) -> None:
        log.warning("turn.error", turn_id=self._turn_id, code=exc.code)
        self._io.send_json(
            ErrorMsg(code=exc.code, message_vi=exc.message_vi, recoverable=exc.recoverable)
        )

    def _route(self, events: tuple[Speech | Control, ...]) -> None:
        for e in events:
            if isinstance(e, Speech):
                self._queue(self._chunker.feed(e))
            else:
                self._control(e)

    def _control(self, c: Control) -> None:
        detail = c.get("name") or c.get("kind") or c.get("cefr") or c.get("value")
        self.outcome.controls.append(f"{c.name}:{detail}" if detail else c.name)
        if c.name == "fix":
            self._io.send_json(
                Correction(
                    kind=c.get("kind"),
                    said=c.get("said"),
                    better=c.get("better"),
                    why_vi=c.get("why_vi"),
                )
            )
        elif c.name in ("mood", "gesture"):
            # the sentence before the tag is over: it keeps the tags written before it
            self._queue(self._chunker.cut_sentence())
            if c.name == "mood":
                self._pending_mood = c.get("name")
            else:
                self._pending_gesture = c.get("name")
        elif c.name == "level":
            try:
                confidence = float(c.get("confidence", "0.5"))
            except ValueError:
                confidence = 0.5
            self._io.send_json(Level(cefr=c.get("cefr"), confidence=confidence))
        self._io.on_control(c)

    @property
    def started_at(self) -> float:
        return self._t0

    def _since_start(self) -> int:
        return round((time.monotonic() - self._t0) * 1000)

    def _queue(self, segments: tuple[Segment, ...]) -> None:
        if segments and self.outcome.first_segment_ms is None:
            self.outcome.first_segment_ms = self._since_start()
        for s in segments:
            gesture, self._pending_gesture = self._pending_gesture, None
            mood, self._pending_mood = self._pending_mood, None
            self._segments.put_nowait((s, gesture, mood))

    async def _speak(self) -> None:
        while (item := await self._segments.get()) is not None:
            segment, gesture, mood = item
            self._tone = mood or self._tone
            seg_id = self._next_segment
            self._next_segment += 1
            self._io.send_json(
                SpeechSegment(
                    turn_id=self._turn_id,
                    segment_id=seg_id,
                    lang=segment.lang,
                    text=segment.text.strip(),
                    gesture=gesture,
                    mood=mood,
                    ask=segment.ask,
                )
            )
            await self._speak_segment(segment, seg_id)
            self.outcome.spoken.append(segment.text)
            if segment.lang == "en":
                self.outcome.spoken_en.append(segment.text)

    async def _speak_segment(self, segment: Segment, seg_id: int) -> None:
        seq = 0
        pause_ms = ASK_PAUSE_MS if segment.ask and seg_id > 0 else 0
        held: list[TtsChunk] = [self._silence(pause_ms)] if pause_ms else []
        held_since: float | None = None
        base = with_tone(self._io.pace(), self._tone)
        pace = slower(base) if segment.ask else base
        t0 = time.monotonic()
        try:
            async for chunk in self._tts.synthesize(segment, pace):
                now = time.monotonic()
                if self.outcome.first_tts_ms is None:
                    self.outcome.first_tts_ms = round((now - t0) * 1000)
                held.append(_later(chunk, pause_ms))
                held_since = held_since if held_since is not None else now
                # her Vietnamese comes in pieces of 0.12-0.3 s: each one late on the socket was a
                # stutter on the device. Pieces of about half a second, never held long.
                if self._ms(held) >= FRAME_MIN_MS or now - held_since >= FRAME_HOLD_S:
                    self._send_chunk(_joined(held), segment, seg_id, seq, last=False)
                    seq += 1
                    held, held_since = [], None
        except TutorError as exc:
            self._report(exc)
        self._send_chunk(_joined(held), segment, seg_id, seq, last=True)

    def _ms(self, chunks: list[TtsChunk]) -> float:
        return sum(len(c.pcm16) for c in chunks) / 2 / self._tts.sample_rate * 1000

    def _silence(self, ms: int) -> TtsChunk:
        return TtsChunk(bytes(2 * self._tts.sample_rate * ms // 1000))

    def _send_chunk(
        self, chunk: TtsChunk, segment: Segment, seg_id: int, seq: int, last: bool
    ) -> None:
        header = SpeechAudioHeader(
            turn_id=self._turn_id,
            segment_id=seg_id,
            seq=seq,
            sample_rate=self._tts.sample_rate,
            last=last,
            lang="vi" if segment.lang == "vi" else "en",
            words=tuple(w.word for w in chunk.words),
            wtimes=tuple(w.start_ms for w in chunk.words),
            wdurations=tuple(w.duration_ms for w in chunk.words),
            order=self._order,
        )
        self._order += 1
        self._io.send_audio(header, chunk.pcm16)
        self.outcome.audio_bytes += len(chunk.pcm16)
        if chunk.pcm16 and self.outcome.first_chunk_bytes is None:
            self.outcome.first_chunk_bytes = len(chunk.pcm16)
        if chunk.pcm16 and not self.outcome.had_audio:
            self.outcome.had_audio = True
            self.outcome.first_audio_at = time.monotonic()
            self.outcome.first_audio_ms = self._since_start()
            self._io.on_first_audio()


def _joined(chunks: list[TtsChunk]) -> TtsChunk:
    """Pieces of one segment as one (their word timings already count from its start)."""
    if len(chunks) == 1:
        return chunks[0]
    return TtsChunk(b"".join(c.pcm16 for c in chunks), tuple(w for c in chunks for w in c.words))


def _later(chunk: TtsChunk, ms: int) -> TtsChunk:
    """The chunk with its word timings moved `ms` later (they count from the segment's start)."""
    if not ms or not chunk.words:
        return chunk
    words = tuple(WordTiming(w.word, w.start_ms + ms, w.duration_ms) for w in chunk.words)
    return TtsChunk(chunk.pcm16, words)
