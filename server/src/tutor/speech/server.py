"""The speech service: the models behind a small HTTP API (contract: speech/wire.py).

It holds what is slow to load (Whisper, Smart Turn, the two voices, the pronunciation scorer) so
that the app, which changes many times a week, restarts without them. Only the app asks it, on
the compose network; its port is never published.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any, Literal

import structlog
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from tutor.audio.pcm import Audio
from tutor.speech import wire
from tutor.speech.gpu_memory import log_while_teaching
from tutor.speech.local import SpeechEngines, build_local_engines
from tutor.speech.settings import SpeechSettings

log = structlog.get_logger(__name__)

MAX_TEXT_CHARS = 2000  # one sentence of hers, or one practice sentence
MAX_EXPECTED = 50
# a body is a frame: a small head and at most a minute of audio
MAX_BODY_BYTES = wire.MAX_AUDIO_BYTES + wire.MAX_HEAD_BYTES + 4


class Speak(BaseModel):
    voice: Literal["en", "vi"]
    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)
    pace: str = Field(max_length=40)


class Refused(Exception):
    """A request that is not what the contract says (answered 422)."""


def create_speech_app(
    settings: SpeechSettings,
    engines_factory: Callable[[SpeechSettings], SpeechEngines] = build_local_engines,
) -> FastAPI:
    asked = {"at": 0.0}  # when a model was last asked: the card's memory is logged while busy

    def busy() -> int:
        return 1 if time.monotonic() - asked["at"] < max(settings.gpu_log_every_s, 1.0) else 0

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        log.info("speech.loading_models")
        started = time.monotonic()
        app.state.engines = await asyncio.to_thread(engines_factory, settings)
        log.info("speech.ready", seconds=round(time.monotonic() - started, 1))
        gpu_log = None
        if settings.gpu_log_every_s:
            gpu_log = asyncio.create_task(log_while_teaching(busy, settings.gpu_log_every_s))
        try:
            yield
        finally:
            if gpu_log is not None:
                gpu_log.cancel()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    def engines() -> SpeechEngines:
        asked["at"] = time.monotonic()
        loaded: SpeechEngines = app.state.engines
        return loaded

    @app.exception_handler(Refused)
    async def refused(_request: Request, exc: Refused) -> JSONResponse:
        log.info("speech.refused", why=str(exc)[:120])
        return JSONResponse({"error": str(exc)[:200]}, status_code=422)

    @app.get("/health")
    async def health() -> dict[str, str | int]:
        # answered only once every model is loaded (the server does not listen before)
        return {"status": "ok", "contract": wire.CONTRACT}

    @app.post("/v1/stt")
    async def stt(request: Request) -> JSONResponse:
        head, audio = await _framed_audio(request)
        expected = head.get("expected") or ()
        if not isinstance(expected, list | tuple) or len(expected) > MAX_EXPECTED:
            raise Refused("expected must be a short list of words")
        try:
            result = await engines().stt.transcribe(
                audio,
                str(head.get("context") or "")[:MAX_TEXT_CHARS],
                tuple(str(word)[:80] for word in expected),
                bool(head.get("short_answers")),
            )
        except Exception as exc:  # the engine logged it; the app turns it into its own error
            return _failed("stt", exc)
        return JSONResponse(wire.stt_to_json(result))

    @app.post("/v1/turn")
    async def turn(request: Request) -> JSONResponse:
        audio = _audio(await _body(request))
        try:
            probability = await engines().turn.completion_probability(audio)
        except Exception as exc:
            return _failed("turn", exc)
        return JSONResponse({"probability": probability})

    @app.post("/v1/pron")
    async def pron(request: Request) -> JSONResponse:
        head, audio = await _framed_audio(request)
        text = str(head.get("text") or "")[:MAX_TEXT_CHARS]
        scorer = engines().pron
        if scorer is None or not text.strip():
            return JSONResponse(wire.pron_to_json(None))
        try:
            return JSONResponse(wire.pron_to_json(await scorer.score(audio, text)))
        except Exception as exc:
            return _failed("pron", exc)

    @app.post("/v1/tts")
    async def tts(speak: Speak) -> StreamingResponse:
        loaded = engines()
        engine = loaded.en if speak.voice == "en" else loaded.vi
        return StreamingResponse(
            _voice(engine.synthesize(speak.text, speak.pace), speak.voice),
            media_type="application/octet-stream",
        )

    @app.post("/v1/warm", status_code=204)
    async def warm() -> Response:
        loaded = engines()
        scorer = loaded.pron
        await asyncio.gather(loaded.stt.warm(), *(() if scorer is None else (scorer.warm(),)))
        return Response(status_code=204)

    return app


async def _voice(stream: AsyncIterator[Any], voice: str) -> AsyncIterator[bytes]:
    """Her voice as the contract's parts. The app closing the connection (the learner
    interrupted her) cancels this: the engine's stream is closed, so the model stops reading."""
    try:
        async for chunk in stream:
            yield wire.stream_part(wire.chunk_to_frame(chunk))
    except Exception as exc:  # told to the app as the stream's last part
        log.exception("speech.tts_failed", voice=voice)
        yield wire.stream_part(wire.error_frame(str(exc)))
    finally:
        close = getattr(stream, "aclose", None)
        if close is not None:
            with contextlib.suppress(Exception):
                await close()


def _failed(what: str, exc: Exception) -> JSONResponse:
    log.warning("speech.failed", what=what, error=type(exc).__name__, detail=str(exc)[:200])
    return JSONResponse({"error": str(exc)[:200]}, status_code=500)


async def _body(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > MAX_BODY_BYTES:
        raise Refused("body too large")
    body = await request.body()
    if len(body) > MAX_BODY_BYTES:
        raise Refused("body too large")
    return body


def _audio(payload: bytes) -> Audio:
    try:
        return wire.audio_from_bytes(payload)
    except wire.WireError as exc:
        raise Refused(str(exc)) from exc


async def _framed_audio(request: Request) -> tuple[dict[str, Any], Audio]:
    try:
        head, payload = wire.unpack(await _body(request))
    except wire.WireError as exc:
        raise Refused(str(exc)) from exc
    return head, _audio(payload)
