"""FastAPI app: /health, /token, /ws. Binds 127.0.0.1 only; WS checks Origin and a per-run token."""

from __future__ import annotations

import asyncio
import contextlib
import secrets
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

import structlog
import uvicorn
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from tutor.api.deps import same_token
from tutor.api.router import router as api_router
from tutor.api.schemas import failed
from tutor.config import ALLOWED_HOSTS, PROJECT_ROOT, Settings, load_settings
from tutor.errors import ProtocolError, TutorError, ValidationFailed
from tutor.learner.evaluator import Evaluator
from tutor.learner.game import CHALLENGE_MIN_ROUNDS, QUALIFIED_MIN_SECONDS, QUALIFIED_MIN_TURNS
from tutor.learner.service import LearnerService
from tutor.learner.sqlite_game import SqliteGameRepository
from tutor.learner.sqlite_repository import SqliteLessonRepository, SqliteProfileRepository
from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository
from tutor.llm.prompts import Feature
from tutor.llm.vision_policy import VisionBudget
from tutor.logging_setup import configure_logging
from tutor.protocol import Hello, LessonGoal, Ready, StateMsg, decode_binary, parse_client_json
from tutor.session.journal import FileJournal
from tutor.session.orchestrator import Engines, Orchestrator
from tutor.session.screening import prune_debug_audio
from tutor.session.state import TurnRules
from tutor.store.db import Database

log = structlog.get_logger(__name__)
CLOSE_FORBIDDEN = 4403
CLOSE_BUSY = 4409
CLIENT_VERSION = "1"
# HTTP status for each error code the REST API can return (anything else is a 500)
HTTP_STATUS = {
    "forbidden": 403,
    "not_found": 404,
    "validation_failed": 422,
    "evaluation_failed": 503,
}


def rules_from(settings: Settings) -> TurnRules:
    return TurnRules(
        complete_threshold=settings.turn_complete_threshold,
        force_commit_s=settings.force_commit_silence_s,
        silence_nudge_s=settings.silence_nudge_s,
        max_silence_nudges=settings.max_silence_nudges,
        min_utterance_s=settings.min_utterance_s,
        unclear_probability=settings.unclear_word_probability,
        face_away_s=settings.face_away_s,
        short_turn_words=settings.short_turn_words,
        short_turn_wait_s=settings.short_turn_wait_s,
        unfinished_wait_s=settings.unfinished_wait_s,
    )


def vision_from(settings: Settings) -> VisionBudget:
    return VisionBudget(
        mode=settings.camera_mode,
        max_frames=settings.max_frames_per_session,
        min_gap_turns=settings.frame_min_gap_turns,
    )


def prompt_features(settings: Settings) -> frozenset[Feature]:
    features = set()
    if settings.avatar:
        features.add(Feature.AVATAR)
    if settings.camera_mode != "off":
        features.add(Feature.CAMERA)
    return frozenset(features)


def build_real_engines(settings: Settings) -> Engines:
    from tutor.audio.stt import MlxWhisperStt
    from tutor.audio.turn_detector import SmartTurnDetector
    from tutor.llm.claude_session import ClaudeConfig, ClaudeLlmSession
    from tutor.llm.prompts import build_system_prompt
    from tutor.tts.kokoro_engine import KokoroEngine
    from tutor.tts.router import TtsRouter
    from tutor.tts.vieneu_engine import VieneuEngine

    stt = MlxWhisperStt(settings.stt_repo, settings.no_speech_drop, settings.compression_ratio_drop)
    turn = SmartTurnDetector(settings.smart_turn_repo, settings.smart_turn_file)
    en = KokoroEngine(settings.voice_en, settings.voice_en_pitch_semitones)
    vi = VieneuEngine(settings.voice_vi)
    for engine in (stt, turn, en, vi):  # loaders run in parallel on their own threads
        engine.wait_loaded()
    token = settings.claude_oauth_token.get_secret_value() if settings.claude_oauth_token else None
    cfg = ClaudeConfig(
        build_system_prompt(prompt_features(settings)),
        settings.model,
        settings.effort,
        settings.claude_cwd,
        token,
        disable_thinking=settings.disable_thinking,
    )
    return Engines(
        stt, turn, TtsRouter(en, vi, settings.tts_sample_rate), lambda: ClaudeLlmSession(cfg)
    )


def build_fake_engines(settings: Settings) -> Engines:
    from tutor.fakes import FAKE_RATE, FakeLlm, FakeStt, FakeTts, FakeTurnDetector
    from tutor.tts.router import TtsRouter

    return Engines(
        FakeStt(), FakeTurnDetector(), TtsRouter(FakeTts(), FakeTts(), FAKE_RATE), FakeLlm
    )


def build_evaluator(settings: Settings) -> Evaluator:
    if settings.fake:
        from tutor.fakes import FakeEvaluator

        return FakeEvaluator()  # type: ignore[return-value]
    from tutor.learner.evaluator import ClaudeEvaluator, EvaluatorConfig

    token = settings.claude_oauth_token.get_secret_value() if settings.claude_oauth_token else None
    model = settings.eval_model or settings.model
    return ClaudeEvaluator(
        EvaluatorConfig(model, settings.claude_cwd, token, settings.eval_timeout_s)
    )


def create_app(
    settings: Settings,
    engines_factory: Callable[[Settings], Engines] | None = None,
    web_dist: Path | None = PROJECT_ROOT / "web" / "dist",
    evaluator_factory: Callable[[Settings], Evaluator] = build_evaluator,
) -> FastAPI:
    factory = engines_factory or (build_fake_engines if settings.fake else build_real_engines)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = Database(None if settings.fake else settings.db_path)
        await db.migrate()
        learner = LearnerService(
            SqliteProfileRepository(db),
            SqliteLessonRepository(db),
            evaluator=evaluator_factory(settings),
            grade_min=(settings.eval_min_turns, settings.eval_min_seconds),
            roadmap_repo=SqliteRoadmapRepository(db),
            game_repo=SqliteGameRepository(db),
        )
        await learner.startup()
        pruned = prune_debug_audio(settings.debug_audio_dir)
        if pruned:
            log.info("app.debug_audio_pruned", files=pruned)
        app.state.learner = learner
        log.info("app.loading_models", fake=settings.fake)
        app.state.engines = await asyncio.to_thread(factory, settings)
        log.info("app.ready", url=f"http://{settings.host}:{settings.port}")
        try:
            yield
        finally:
            await learner.aclose()
            db.close()

    app = FastAPI(lifespan=lifespan)
    app.state.settings = settings
    app.state.token = secrets.token_urlsafe(24)
    app.state.active = False

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/token")
    async def token(request: Request) -> JSONResponse:
        host = (request.headers.get("host") or "").split(":")[0]
        if host not in ALLOWED_HOSTS:  # blocks DNS-rebinding; no CORS headers are ever sent
            return JSONResponse({"error": "forbidden"}, status_code=403)
        return JSONResponse({"token": app.state.token})

    @app.websocket("/ws")
    async def ws(socket: WebSocket) -> None:
        await serve_socket(app, socket)

    @app.exception_handler(TutorError)
    async def tutor_error(_request: Request, exc: TutorError) -> JSONResponse:
        status = HTTP_STATUS.get(exc.code, 500)
        if status == 500:
            log.error("api.failed", code=exc.code, detail=str(exc)[:200])
        return JSONResponse(failed(exc), status_code=status)

    @app.exception_handler(RequestValidationError)
    async def bad_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
        log.info("api.invalid", fields=[".".join(map(str, e["loc"])) for e in exc.errors()[:5]])
        return JSONResponse(failed(ValidationFailed()), status_code=422)

    app.include_router(api_router)  # before the static mount, which would swallow /api

    if web_dist is not None and web_dist.exists():
        app.mount("/", StaticFiles(directory=web_dist, html=True), name="web")
    return app


async def serve_socket(app: FastAPI, socket: WebSocket) -> None:
    settings: Settings = app.state.settings
    if socket.headers.get("origin") not in settings.allowed_origins:
        log.warning("ws.bad_origin", origin=socket.headers.get("origin"))
        await socket.close(code=CLOSE_FORBIDDEN)
        return
    await socket.accept()
    try:
        hello = parse_client_json(await socket.receive_text())
    except (ProtocolError, WebSocketDisconnect, KeyError, RuntimeError):
        await _safe_close(socket, CLOSE_FORBIDDEN)
        return
    if not isinstance(hello, Hello) or not same_token(hello.token, app.state.token):
        await _safe_close(socket, CLOSE_FORBIDDEN)
        return
    if app.state.active:
        await _safe_close(socket, CLOSE_BUSY)
        return
    app.state.active = True
    journal = FileJournal(settings.journal_dir) if settings.journal_dir else None
    orch = Orchestrator(
        app.state.engines,
        rules_from(settings),
        vision=vision_from(settings),
        journal=journal,
        debug_audio_dir=settings.debug_audio_dir,
        recorder=app.state.learner.recorder(),
    )
    writer = asyncio.create_task(_writer(socket, orch))
    try:
        orch.send(
            Ready(
                lesson_goal=LessonGoal(
                    seconds=int(QUALIFIED_MIN_SECONDS),
                    turns=QUALIFIED_MIN_TURNS,
                    rounds=CHALLENGE_MIN_ROUNDS,
                ),
                models={
                    "llm": settings.model,
                    "stt": settings.stt_repo,
                    "ttsEn": settings.voice_en,
                    "ttsVi": settings.voice_vi,
                },
            )
        )
        orch.send(StateMsg(state="idle"))
        await _reader(socket, orch)
    finally:
        app.state.active = False
        writer.cancel()
        await orch.close()


async def _reader(socket: WebSocket, orch: Orchestrator) -> None:
    while True:
        try:
            message = await socket.receive()
        except (WebSocketDisconnect, RuntimeError):
            return
        if message["type"] == "websocket.disconnect":
            return
        try:
            if message.get("bytes") is not None:
                orch.on_binary(*decode_binary(message["bytes"]))
            elif message.get("text") is not None:
                orch.on_json(parse_client_json(message["text"]))
        except TutorError as exc:
            log.warning("ws.bad_message", code=exc.code, detail=str(exc)[:120])
            orch.send_error(exc)


async def _writer(socket: WebSocket, orch: Orchestrator) -> None:
    while True:
        kind, data = await orch.outbox.get()
        try:
            if kind == "json":
                await socket.send_json(data)
            else:
                await socket.send_bytes(data)
        except Exception:  # client went away; reader will notice and clean up
            return


async def _safe_close(socket: WebSocket, code: int) -> None:
    with contextlib.suppress(Exception):
        await socket.close(code=code)


def run() -> None:
    settings = load_settings()
    configure_logging()
    if settings.host not in ALLOWED_HOSTS:
        raise SystemExit("TUTOR_HOST must be 127.0.0.1 or localhost")
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level="warning")


if __name__ == "__main__":
    run()
