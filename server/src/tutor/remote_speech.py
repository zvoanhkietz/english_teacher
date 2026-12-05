"""The speech engines as the app sees them when the models live in the speech service
(tutor/speech/server.py): the same four interfaces a lesson already works with, answered over
HTTP (contract: tutor/speech/wire.py). Failures come out as the errors the engines in this
process raise, so a lesson treats both the same way."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any, Literal

import httpx
import structlog

from tutor.audio.pcm import STT_SAMPLE_RATE, Audio
from tutor.audio.pronunciation import PronResult
from tutor.audio.stt import SttResult
from tutor.audio.turn_detector import SAMPLE_RATE, WINDOW_SECONDS
from tutor.errors import SttError, TtsError
from tutor.speech import wire
from tutor.tts.base import TtsChunk
from tutor.tts.phrase_cache import PHRASES

log = structlog.get_logger(__name__)

CONNECT_TIMEOUT_S = 2.0  # the service is on this machine: slower than this, it is not there
CHECK_TIMEOUT_S = 2.0
CHECK_EVERY_S = 2.0
# misses in a row before the service counts as down: one slow answer while four lessons keep
# the app busy must not refuse new lessons ("Emma is starting")
DOWN_AFTER_MISSES = 3
STT_MAX_SECONDS = 30  # Whisper reads no more of one utterance
State = Literal["ok", "down", "mismatch"]


class SpeechClient:
    """The app's one connection to the speech service, and whether it answers."""

    def __init__(self, url: str, timeout_s: float) -> None:
        self.http = httpx.AsyncClient(
            base_url=url.rstrip("/"),
            timeout=httpx.Timeout(timeout_s, connect=CONNECT_TIMEOUT_S),
        )
        self.state: State = "down"
        self._misses = 0

    async def check(self) -> State:
        """Ask the service whether it is up and speaks this contract."""
        before = self.state
        try:
            reply = await self.http.get("/health", timeout=CHECK_TIMEOUT_S)
            body: Any = reply.json() if reply.status_code == 200 else None
        except (httpx.HTTPError, ValueError):
            body = None
        if not isinstance(body, dict) or body.get("status") != "ok":
            self._misses += 1
            if before != "ok" or self._misses >= DOWN_AFTER_MISSES:
                self.state = "down"
        elif body.get("contract") != wire.CONTRACT:
            self._misses = 0
            self.state = "mismatch"
        else:
            self._misses = 0
            self.state = "ok"
        if self.state == "ok" and before != "ok":
            # back after a restart, maybe with other voices (a speech-only deploy no longer
            # restarts the app): her cached greetings and cues are read again
            PHRASES.clear()
        if self.state != before:
            event = log.error if self.state == "mismatch" else log.info
            event("speech.state", state=self.state, was=before, contract=wire.CONTRACT)
        return self.state

    async def watch(self, every_s: float = CHECK_EVERY_S) -> None:
        """Keep `state` current for as long as the app runs."""
        while True:
            try:
                await self.check()
            except (
                Exception
            ) as exc:  # the watch must outlive anything: lessons are let in on `state`
                self.state = "down"
                log.error("speech.watch_failed", error=type(exc).__name__)
            await asyncio.sleep(every_s)

    async def aclose(self) -> None:
        await self.http.aclose()


class RemoteStt:
    def __init__(self, client: SpeechClient) -> None:
        self._client = client

    async def warm(self) -> None:
        """Both models warm up there (her greeting covers it). Only a head start: no error."""
        try:
            await self._client.http.post("/v1/warm")
        except httpx.HTTPError:
            log.warning("stt.warm_failed", where="speech service")

    async def transcribe(
        self,
        audio: Audio,
        context: str = "",
        expected: tuple[str, ...] = (),
        short_answers: bool = False,
    ) -> SttResult:
        head = {"context": context, "expected": list(expected), "short_answers": short_answers}
        clipped = audio[: STT_MAX_SECONDS * STT_SAMPLE_RATE]
        try:
            reply = await self._client.http.post(
                "/v1/stt", content=wire.pack(head, wire.audio_to_bytes(clipped))
            )
            reply.raise_for_status()
            return wire.stt_from_json(reply.json())
        except (httpx.HTTPError, ValueError) as exc:  # ValueError: not JSON, or not the contract
            log.warning("stt.failed", where="speech service", error=type(exc).__name__)
            raise SttError(str(exc)) from exc


class RemoteTurn:
    def __init__(self, client: SpeechClient) -> None:
        self._client = client

    async def completion_probability(self, turn_audio: Audio) -> float:
        """Raises when the service does not answer: the lesson then answers rather than hangs
        (session/orchestrator.py `_score`)."""
        last = turn_audio[-WINDOW_SECONDS * SAMPLE_RATE :]  # all the detector looks at
        reply = await self._client.http.post("/v1/turn", content=wire.audio_to_bytes(last))
        reply.raise_for_status()
        return float(reply.json()["probability"])


class RemotePron:
    def __init__(self, client: SpeechClient) -> None:
        self._client = client

    async def warm(self) -> None:
        """Nothing to do: RemoteStt.warm() warms this model in the same call."""

    async def score(self, audio: Audio, text: str) -> PronResult | None:
        try:
            reply = await self._client.http.post(
                "/v1/pron", content=wire.pack({"text": text}, wire.audio_to_bytes(audio))
            )
            reply.raise_for_status()
            return wire.pron_from_json(reply.json())
        except (httpx.HTTPError, ValueError) as exc:
            # a failed measurement must never cost the learner their turn
            log.warning("pron.failed", chars=len(text), error=type(exc).__name__)
            return None


class RemoteTts:
    sample_rate = wire.TTS_SAMPLE_RATE

    def __init__(self, client: SpeechClient, voice: str) -> None:
        self._client = client
        self._voice = voice

    async def synthesize(self, text: str, pace: str) -> AsyncIterator[TtsChunk]:
        """Her voice as it is made. Leaving this loop early (the learner interrupted her) closes
        the connection, which stops the model on the other side."""
        reader = wire.FrameReader()
        ask = {"voice": self._voice, "text": text, "pace": pace}
        try:
            async with self._client.http.stream("POST", "/v1/tts", json=ask) as reply:
                if reply.status_code != 200:
                    raise TtsError(f"speech service answered {reply.status_code}")
                async for data in reply.aiter_bytes():
                    for frame in reader.feed(data):
                        yield wire.chunk_from_frame(frame)
            if reader.pending:
                raise TtsError("her voice was cut short")
        except (httpx.HTTPError, wire.WireError, wire.SpeechFailed) as exc:
            raise TtsError(str(exc)) from exc
