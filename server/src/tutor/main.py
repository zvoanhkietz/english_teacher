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

from tutor.api.accounts import AccessVerifier, Account, owns, resolve
from tutor.api.admin_routes import router as admin_router
from tutor.api.course_routes import router as course_router
from tutor.api.deps import same_token
from tutor.api.router import router as api_router
from tutor.api.schemas import failed
from tutor.api.speak import router as speak_router
from tutor.api.web_files import WebFiles
from tutor.audio.pron_engine import PronScorer
from tutor.audio.stt import SttEngine
from tutor.audio.turn_detector import TurnDetector
from tutor.config import ALLOWED_HOSTS, PROJECT_ROOT, Settings, load_settings
from tutor.direct_link import DirectLink, DownRoad, quiet_relay_timeouts
from tutor.errors import Forbidden, ProtocolError, TutorError, ValidationFailed
from tutor.keep_alive import CLOSE_SILENT, Heard, keep_alive
from tutor.learner.access import NO_COURSE, AccessService, Admission
from tutor.learner.effort import QUALIFIED_MIN_SECONDS, QUALIFIED_MIN_TURNS
from tutor.learner.evaluator import Evaluator
from tutor.learner.grading import MIN_CHALLENGE_ROUNDS as CHALLENGE_MIN_ROUNDS
from tutor.learner.models import Profile
from tutor.learner.service import LearnerService
from tutor.learner.sqlite_ai_usage import SqliteAiUsageRepository
from tutor.learner.sqlite_competency import SqliteCompetencyRepository
from tutor.learner.sqlite_feedback import SqliteFeedbackRepository
from tutor.learner.sqlite_game import SqliteGameRepository
from tutor.learner.sqlite_repository import SqliteLessonRepository, SqliteProfileRepository
from tutor.learner.sqlite_roadmap import SqliteRoadmapRepository
from tutor.learner.sqlite_wallet import SqliteWalletRepository
from tutor.llm.oneshot import AskJson, ClaudeJson
from tutor.llm.prompts import Feature
from tutor.llm.vision_policy import VisionBudget
from tutor.logging_setup import configure_logging
from tutor.protocol import (
    ErrorMsg,
    Hello,
    IceServerOut,
    LessonGoal,
    LessonResumed,
    LessonStart,
    Ping,
    Pong,
    Ready,
    RtcAnswer,
    RtcOffer,
    RtcRelay,
    StateMsg,
    decode_binary,
    parse_client_json,
)
from tutor.remote_speech import RemotePron, RemoteStt, RemoteTts, RemoteTurn, SpeechClient
from tutor.session.journal import FileJournal
from tutor.session.live import LESSON_BUSY_VI, SERVER_BUSY_VI, SPEECH_STARTING_VI, LiveLessons
from tutor.session.orchestrator import Engines, Orchestrator
from tutor.session.parking import ParkedLessons
from tutor.session.screening import prune_debug_audio
from tutor.session.state import TurnRules
from tutor.store.db import Database
from tutor.tts.base import TtsEngine
from tutor.tts.router import TtsRouter
from tutor.turn import CloudflareTurn, IceServer, NoTurn

log = structlog.get_logger(__name__)
CLOSE_FORBIDDEN = 4403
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
        normal_complete_threshold=settings.normal_turn_threshold,
        low_score_wait_s=settings.low_score_wait_s,
        silence_nudge_s=settings.silence_nudge_s,
        max_silence_nudges=settings.max_silence_nudges,
        min_utterance_s=settings.min_utterance_s,
        unclear_probability=settings.unclear_word_probability,
        face_away_s=settings.face_away_s,
        short_turn_words=settings.short_turn_words,
        short_turn_wait_s=settings.short_turn_wait_s,
        unfinished_wait_s=settings.unfinished_wait_s,
        ready_check=settings.ready_check,
        ready_wait_s=settings.ready_wait_s,
        leave_after_s=settings.leave_after_s,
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
    if settings.pronunciation:
        features.add(Feature.DRILL)
    return frozenset(features)


def build_real_engines(settings: Settings) -> Engines:
    """The models loaded in this very process (the Mac; no speech service to ask)."""
    try:
        from tutor.speech.local import build_local_engines

        speech = build_local_engines(settings)
    except ImportError as exc:
        # the app's image holds no model library (deploy/app.Dockerfile): it must be told
        # where the speech service is
        raise RuntimeError(
            "the models are not installed here: set TUTOR_SPEECH_URL to the speech service, "
            "or install the `speech` dependency group"
        ) from exc
    return _engines(settings, speech.stt, speech.turn, speech.en, speech.vi, speech.pron)


def build_remote_engines(settings: Settings, client: SpeechClient) -> Engines:
    """The models live in the speech service (settings.speech_url): nothing is loaded here, so
    this app starts in a second and restarts without her ears and voice being loaded again."""
    pron = RemotePron(client) if settings.pronunciation else None
    en, vi = RemoteTts(client, "en"), RemoteTts(client, "vi")
    return _engines(settings, RemoteStt(client), RemoteTurn(client), en, vi, pron)


def _engines(
    settings: Settings,
    stt: SttEngine,
    turn: TurnDetector,
    en: TtsEngine,
    vi: TtsEngine,
    pron: PronScorer | None,
) -> Engines:
    """What a lesson works with: the speech engines (here or in the speech service) and Claude."""
    from tutor.llm.claude_session import ClaudeConfig, ClaudeLlmSession
    from tutor.llm.prompts import LessonKind, build_system_prompt

    token = settings.claude_oauth_token.get_secret_value() if settings.claude_oauth_token else None
    features = prompt_features(settings)

    def teacher(lesson: LessonKind | None = None) -> ClaudeLlmSession:
        """A teacher whose prompt holds the rules of this lesson's kind of mission only."""
        cfg = ClaudeConfig(
            build_system_prompt(features, lesson),
            settings.model,
            settings.effort,
            settings.claude_cwd,
            token,
            disable_thinking=settings.disable_thinking,
        )
        return ClaudeLlmSession(cfg)

    tts = TtsRouter(en, vi, settings.tts_sample_rate, settings.english_in_vi_voice)
    return Engines(stt, turn, tts, teacher, pron, llm_for=teacher)


def build_fake_engines(settings: Settings) -> Engines:
    from tutor.fakes import (
        FAKE_RATE,
        FakeLlm,
        FakePronScorer,
        FakeStt,
        FakeTts,
        FakeTurnDetector,
    )

    tts = TtsRouter(FakeTts(), FakeTts(), FAKE_RATE)
    pron = FakePronScorer() if settings.pronunciation else None
    return Engines(FakeStt(), FakeTurnDetector(), tts, FakeLlm, pron)


def build_analyst(settings: Settings) -> AskJson | None:
    """Claude for the admin page's analyses (low ratings, digests)."""
    if settings.fake:
        from tutor.fakes import FakeAsk

        return FakeAsk()
    token = settings.claude_oauth_token.get_secret_value() if settings.claude_oauth_token else None
    model = settings.eval_model or settings.model
    return ClaudeJson(model, settings.claude_cwd, token, settings.eval_timeout_s)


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
    analyst_factory: Callable[[Settings], AskJson | None] = build_analyst,
) -> FastAPI:
    factory = engines_factory or (build_fake_engines if settings.fake else build_real_engines)
    # the speech service this app asks, when one is set and the engines are not given or fake
    speech: SpeechClient | None = None
    if engines_factory is None and not settings.fake and settings.speech_url:
        speech = SpeechClient(settings.speech_url, settings.speech_timeout_s)
        client = speech

        def factory(s: Settings) -> Engines:
            return build_remote_engines(s, client)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        quiet_relay_timeouts(asyncio.get_running_loop())
        db = Database(None if settings.fake else settings.db_path)
        await db.migrate()
        learner = LearnerService(
            SqliteProfileRepository(db),
            SqliteLessonRepository(db),
            evaluator=evaluator_factory(settings),
            grade_min=(settings.eval_min_turns, settings.eval_min_seconds),
            roadmap_repo=SqliteRoadmapRepository(db),
            game_repo=SqliteGameRepository(db),
            competency_repo=SqliteCompetencyRepository(db),
            wallet_repo=SqliteWalletRepository(db),
            feedback_repo=SqliteFeedbackRepository(db),
            analyst=analyst_factory(settings),
            usage_repo=SqliteAiUsageRepository(db),
        )
        if not settings.live_needs_course:
            learner.access = None  # no course rules: the home page offers lessons as before
        await learner.startup()
        # a real database only: a throwaway one (tests, the fake app) has no notes worth it
        if learner.feedback is not None and not settings.fake and settings.db_path is not None:
            from tutor.learner.code_links import GitSource

            # notes named in new commits are done; Claude suggests for the other commits
            learner.spawn(learner.feedback.sync_code(GitSource(PROJECT_ROOT)), "code-links")
        pruned = prune_debug_audio(settings.debug_audio_dir)
        if pruned:
            log.info("app.debug_audio_pruned", files=pruned)
        app.state.learner = learner
        log.info("app.loading_models", fake=settings.fake, remote=speech is not None)
        app.state.engines = await asyncio.to_thread(factory, settings)
        watch = None
        if speech is not None:  # it may still be loading, or come and go: the app runs anyway
            await speech.check()
            watch = asyncio.create_task(speech.watch())
        log.info("app.ready", url=f"http://{settings.host}:{settings.port}")
        try:
            yield
        finally:
            if watch is not None:
                watch.cancel()
            if speech is not None:
                await speech.aclose()
            await app.state.parked.close_all()  # lessons waiting for their device are saved
            await learner.aclose()
            db.close()

    app = FastAPI(lifespan=lifespan)
    app.state.settings = settings
    app.state.token = secrets.token_urlsafe(24)
    app.state.live = LiveLessons(settings.max_live_lessons)
    app.state.parked = ParkedLessons[Orchestrator](settings.reconnect_grace_s)
    app.state.serving = {}  # account -> its open sockets (main._serving)
    app.state.speech = speech  # None: the models are in this process, ready once it serves
    turn_token = settings.turn_key_token.get_secret_value() if settings.turn_key_token else ""
    app.state.turn = (
        CloudflareTurn(settings.turn_key_id, turn_token, settings.turn_ttl_s)
        if settings.turn_key_id and turn_token
        else NoTurn()
    )
    app.state.verifier = (
        AccessVerifier(settings.cf_team_domain, settings.cf_aud)
        if settings.cf_team_domain and settings.cf_aud
        else None
    )

    @app.get("/health")
    async def health() -> dict[str, str | int]:
        # lessons: a deploy (scripts/windows/emma-deploy.ps1) waits for 0 before restarting.
        # speech: "ok", or "down" / "mismatch" while the speech service cannot be asked; the app
        # itself is fine then (pages, dashboards), only a lesson cannot start
        return {
            "status": "ok",
            "lessons": app.state.live.lessons_now(),
            "speech": speech_state(app),
        }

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
    app.include_router(speak_router)
    app.include_router(course_router)
    app.include_router(admin_router)

    if web_dist is not None and web_dist.exists():
        app.mount("/", WebFiles(directory=web_dist, html=True), name="web")
    return app


def speech_state(app: FastAPI) -> str:
    speech = app.state.speech
    return "ok" if speech is None else str(speech.state)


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
    try:
        account = await resolve(socket.headers, settings, app.state.verifier)
    except TutorError:
        await _safe_close(socket, CLOSE_FORBIDDEN)
        return
    parked: ParkedLessons[Orchestrator] = app.state.parked
    resumed = await _take_back(app, account.key) if hello.resume else None
    if resumed is not None:
        orch = resumed
        orch.drop_queued_output()  # what was written for the old socket never reaches this one
    else:
        journal = FileJournal(settings.journal_dir) if settings.journal_dir else None
        orch = Orchestrator(
            app.state.engines,
            rules_from(settings),
            vision=vision_from(settings),
            journal=journal,
            debug_audio_dir=settings.debug_audio_dir,
            recorder=app.state.learner.recorder(),
        )
    inbox: Inbox | None = None
    down = DownRoad(
        lambda: inbox.link if inbox is not None else None,
        lambda: (
            settings.direct_down
            and app.state.live.lessons_now() <= settings.direct_down_max_lessons
        ),
    )
    writer = asyncio.create_task(_writer(socket, orch, down.send))
    side: list[asyncio.Task[None]] = []
    try:
        orch.send(
            Ready(
                early=settings.early_stt,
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
        if resumed is not None:
            orch.send(StateMsg(state=orch.state.phase))
            orch.resume_after_reconnect()  # lesson.resumed, then she welcomes them back
        else:
            orch.send(StateMsg(state="idle"))
            if hello.resume:  # its lesson waited too long, or ended meanwhile
                orch.send(LessonResumed(ok=False))
        app.state.live.join(account.key, orch)
        gate = LessonGate(app, account)
        inbox = Inbox(orch, gate)
        _serving(app, account.key)[id(orch)] = lambda: _let_go_for_a_new_socket(orch, inbox)
        if hello.direct and settings.direct_link:

            def invite(relay: bool = settings.turn_when == "always") -> None:
                side.append(asyncio.create_task(_offer_direct(app, inbox, orch, settings, relay)))

            def offer_relay() -> None:
                """Asked by a device whose socket turned slow: once per connection."""
                inbox.offer_relay = None
                log.info("direct.relay_asked")
                invite(relay=True)

            side.append(asyncio.create_task(inbox.drain_direct()))
            inbox.offer_relay = offer_relay
            invite()
            inbox.reinvite = invite
        host = asyncio.current_task()
        inbox.host = host
        if host is not None:
            side.append(asyncio.create_task(_let_go_when_silent(socket, orch, inbox, host)))
        try:
            inbox.reading = True
            await _reader(socket, orch, gate, inbox)
            inbox.reading = False
        except asyncio.CancelledError:
            inbox.reading = False
            if not inbox.let_go or host is None:
                raise
            host.uncancel()  # cancelled by _let_go_when_silent: an ordinary end
    finally:
        _serving(app, account.key).pop(id(orch), None)
        writer.cancel()
        for task in side:
            task.cancel()
        if inbox is not None and inbox.link is not None:
            await inbox.link.close()
        broke = inbox is None or inbox.close_code not in CLEAN_CLOSE
        if orch.in_lesson and parked.grace_s > 0 and broke:
            await _park(app, account.key, orch)  # its device may come back to it
        else:
            app.state.live.leave(orch)
            await orch.close()


# a page closed or reloaded (1001), or a socket the app let go itself (1000): its lesson ends;
# any other end (no close frame: 1006, the app's own "this one is dead": 4000) is a drop
CLEAN_CLOSE = frozenset({1000, 1001})
# a resume finds its lesson still on the old, half-open socket: how long it waits for it
TAKE_OVER_WAIT_S = 5.0


async def _take_back(app: FastAPI, account: str) -> Orchestrator | None:
    """The lesson this account's device asks back (hello.resume). It waits parked; or its old
    socket is still open on this side (a phone that switched networks: the server has not
    noticed yet): that socket is let go now, and its lesson taken as soon as it is parked."""
    parked: ParkedLessons[Orchestrator] = app.state.parked
    lesson = parked.take(account)
    if lesson is not None:
        return lesson
    if not any(let_go() for let_go in list(_serving(app, account).values())):
        return None
    log.info("ws.took_over", why="resume from a new socket")
    return await parked.take_when_parked(account, TAKE_OVER_WAIT_S)


def _serving(app: FastAPI, account: str) -> dict[int, Callable[[], bool]]:
    """This account's open sockets, by their lesson: each can be let go for a new socket."""
    serving: dict[str, dict[int, Callable[[], bool]]] = app.state.serving
    return serving.setdefault(account, {})


def _let_go_for_a_new_socket(orch: Orchestrator, inbox: Inbox) -> bool:
    """Stop reading this socket so its lesson is parked for the device's new one. False when
    there is no lesson on it to hand over."""
    if not orch.in_lesson or not inbox.reading or inbox.host is None:
        return False
    inbox.let_go = True  # an ordinary end of this socket, not an error
    inbox.host.cancel()
    return True


async def _park(app: FastAPI, account: str, orch: Orchestrator) -> None:
    """The socket broke mid-lesson: the lesson waits for the same account's next socket. It
    still counts as a lesson going on (/health, the lesson limit), so no deploy cuts it."""
    orch.pause_for_reconnect()
    if not orch.in_lesson:  # it was saying goodbye: the lesson closed with the drop
        app.state.live.leave(orch)
        await orch.close()
        return

    async def close(dropped: bool) -> None:
        if dropped and orch.in_lesson:
            orch.note_dropped()
        app.state.live.leave(orch)
        await orch.close()

    app.state.parked.park(account, orch, close)


class LessonGate:
    """Decides whether a lesson may start on this connection: the profile must belong to the
    account, the account must not be in a lesson elsewhere, and the Mac must have room."""

    def __init__(self, app: FastAPI, account: Account) -> None:
        self._app = app
        self._account = account

    async def refusal(self, orch: Orchestrator, start: LessonStart) -> ErrorMsg | None:
        """Why this lesson may not start (None: it may). A free talk that may start gets its
        time limit set on the orchestrator."""
        settings: Settings = self._app.state.settings
        if speech_state(self._app) != "ok":  # her ears and voice are restarting (a deploy)
            log.info("ws.lesson_refused", reason="speech_starting")
            return ErrorMsg(code="speech_starting", message_vi=SPEECH_STARTING_VI, recoverable=True)
        # a lesson of this account still waiting for a dropped device: they chose a new one
        await self._app.state.parked.finish(self._account.key)
        profile = None
        if start.profile_id is not None:
            profile = await self._app.state.learner.profiles.find_by_id(start.profile_id)
            if profile is None or not owns(self._account, profile, settings.owner_email):
                return ErrorMsg(code="forbidden", message_vi=Forbidden.message_vi, recoverable=True)
        admission = await self._admission(profile, start)
        if admission.refusal is not None:
            log.info("ws.lesson_refused", reason=admission.refusal)
            return ErrorMsg(
                code=admission.refusal, message_vi=admission.message_vi, recoverable=True
            )
        why = self._app.state.live.refusal(self._account.key, orch)
        if why is None:
            orch.limit_next_lesson(admission.limit_s)
            return None
        text = LESSON_BUSY_VI if why == "lesson_busy" else SERVER_BUSY_VI
        log.info("ws.lesson_refused", reason=why)
        return ErrorMsg(code=why, message_vi=text, recoverable=True)

    async def _admission(self, profile: Profile | None, start: LessonStart) -> Admission:
        """A course, then the placement test, then free talk within its limit."""
        access: AccessService | None = self._app.state.learner.access
        if access is None:  # off (settings.live_needs_course): every lesson may start
            return Admission()
        if profile is None:
            return Admission(NO_COURSE)  # only a learner's own lesson can be paid for
        return await access.admit(profile, start.mission_id)


# a silent device's socket is closed politely, but its answer is not waited for long
SILENT_CLOSE_WAIT_S = 2.0

# connection states in which the direct path will not carry anything any more
DIRECT_GONE = frozenset({"failed", "closed", "disconnected"})


# messages that came on the direct path and wait to be handled (one lesson's worth is far less)
DIRECT_QUEUE_MAX = 64


class Inbox:
    """Handles what a device sends, one message at a time, whichever road it came by."""

    def __init__(self, orch: Orchestrator, gate: LessonGate) -> None:
        self._orch = orch
        self._gate = gate
        self.link: DirectLink | None = None  # set when the device was offered the direct path
        # offers the direct path anew (set with `link`): used when it is gone as a lesson starts
        self.reinvite: Callable[[], None] | None = None
        # offers the direct path again with the TURN relay (once; see RtcRelay)
        self.offer_relay: Callable[[], None] | None = None
        self._turn = asyncio.Lock()
        # bounded: unlike the socket, the direct path does not slow a sender down by itself
        self._direct: asyncio.Queue[tuple[str | None, bytes | None]] = asyncio.Queue(
            maxsize=DIRECT_QUEUE_MAX
        )
        self._closing: set[asyncio.Task[None]] = set()
        self.heard = Heard()  # by either road (keep_alive.py)
        self.let_go = False  # set when it went silent and the connection is being dropped
        self.reading = False  # its reader is waiting for messages (only then may it be cut)
        self.host: asyncio.Task[None] | None = None  # the task serving this socket
        # how the socket closed (None: it broke, or was let go): a clean close ends the lesson
        self.close_code: int | None = None

    async def handle(self, text: str | None, data: bytes | None, via: str = "socket") -> None:
        self.heard.hear()
        async with self._turn:
            try:
                await self._handle(text, data, via)
            except TutorError as exc:
                log.warning("ws.bad_message", code=exc.code, detail=str(exc)[:120])
                self._orch.send_error(exc)
            except Exception:  # a bug handling one message must not drop the learner's lesson
                log.exception("ws.message_failed")

    async def _handle(self, text: str | None, data: bytes | None, via: str) -> None:
        if data is not None:
            self._orch.on_binary(*decode_binary(data), via=via)
            return
        if text is None:
            return
        msg = parse_client_json(text)
        if isinstance(msg, Pong):
            self.heard.hear(pong=True)
            return
        if isinstance(msg, RtcAnswer):
            if self.link is not None:
                await self.link.accept(msg.sdp)
            return
        if isinstance(msg, RtcRelay):
            if self.offer_relay is not None and not self.link_open:
                self.offer_relay()
            return
        if (
            isinstance(msg, LessonStart)
            and self.link is not None
            and self.reinvite is not None
            and self.link.state in DIRECT_GONE
        ):
            # the direct path died while the app sat idle: a lesson deserves a fresh one
            self.reinvite()
        if isinstance(msg, LessonStart) and not self._orch.in_lesson:
            refused = await self._gate.refusal(self._orch, msg)
            if refused is not None:
                self._orch.send(refused)
                return
        self._orch.on_json(msg)

    # ---------- the direct path: its messages are queued, then handled in order ----------
    @property
    def link_open(self) -> bool:
        """The direct path (straight or relayed) carries this device's messages right now."""
        return self.link is not None and self.link.state == "connected"

    def direct_text(self, text: str) -> None:
        self._put((text, None))

    def direct_frame(self, frame: bytes) -> None:
        self._put((None, frame))

    def _put(self, item: tuple[str | None, bytes | None]) -> None:
        try:
            self._direct.put_nowait(item)
        except asyncio.QueueFull:
            self._flooded()

    def _flooded(self) -> None:
        """More arrived on the direct path than this Mac takes in: close it for this connection
        (the device goes on through the socket, which slows a sender down by itself)."""
        log.warning("direct.flooded", waiting=self._direct.qsize())
        link, self.link = self.link, None
        self.reinvite = None  # not offered again to this connection
        while not self._direct.empty():
            self._direct.get_nowait()
        if link is not None:
            task = asyncio.get_running_loop().create_task(link.close())
            self._closing.add(task)
            task.add_done_callback(self._closing.discard)

    async def drain_direct(self) -> None:
        while True:
            text, data = await self._direct.get()
            await self.handle(text, data, via="direct")


async def _let_go_when_silent(
    socket: WebSocket, orch: Orchestrator, inbox: Inbox, host: asyncio.Task[None]
) -> None:
    """Ping the device; once it has gone silent on a connection that never closed
    (keep_alive.py), stop reading it, so its lesson ends and is saved like any other."""
    seconds = await keep_alive(lambda: orch.send(Ping()), inbox.heard)
    log.warning("ws.silent", seconds=round(seconds), in_lesson=orch.in_lesson)
    orch.note_silent(seconds)
    inbox.let_go = True
    with contextlib.suppress(Exception):
        await asyncio.wait_for(socket.close(code=CLOSE_SILENT), SILENT_CLOSE_WAIT_S)
    if inbox.reading:
        host.cancel()  # its reader still waits on a socket that will never answer


async def _reader(
    socket: WebSocket, orch: Orchestrator, gate: LessonGate, inbox: Inbox | None = None
) -> None:
    inbox = inbox or Inbox(orch, gate)
    while True:
        try:
            message = await socket.receive()
        except WebSocketDisconnect as exc:
            inbox.close_code = exc.code
            return
        except RuntimeError:
            return
        if message["type"] == "websocket.disconnect":
            inbox.close_code = message.get("code")
            return
        await inbox.handle(message.get("text"), message.get("bytes"))


async def _offer_direct(
    app: FastAPI, inbox: Inbox, orch: Orchestrator, settings: Settings, with_relay: bool
) -> None:
    """Offer the device the direct path: on the home network and straight over the internet,
    and through the TURN relay only when `with_relay` (turn.py: the relay is the road that
    costs). Gathering this Mac's addresses can take a moment."""
    try:
        relay: tuple[IceServer, ...] = await app.state.turn.ice_servers() if with_relay else ()
        old = inbox.link
        fresh = DirectLink(
            inbox.direct_text,
            inbox.direct_frame,
            settings.stun_servers,
            relay,
            public=settings.direct_public,
        )
        inbox.link = fresh
        if old is not None:
            await old.close()
        sdp = await fresh.offer()
        ice = tuple(
            IceServerOut(urls=s.urls, username=s.username, credential=s.credential) for s in relay
        )
        orch.send(RtcOffer(sdp=sdp, stun=settings.stun_servers, ice=ice))
    except Exception:  # no direct path: the socket carries everything, as before
        log.exception("direct.offer_failed")


async def _writer(
    socket: WebSocket, orch: Orchestrator, down: Callable[[bytes], None] | None = None
) -> None:
    while True:
        kind, data = await orch.outbox.get()
        try:
            if kind == "json":
                await socket.send_json(data)
            else:
                if down is not None:
                    down(data)  # her audio: the direct path's copy first, it is the faster one
                await socket.send_bytes(data)
        except Exception:  # client went away; reader will notice and clean up
            return


async def _safe_close(socket: WebSocket, code: int) -> None:
    with contextlib.suppress(Exception):
        await socket.close(code=code)


def run() -> None:
    settings = load_settings()
    configure_logging(log_file=settings.log_file)
    if settings.host not in ALLOWED_HOSTS:
        raise SystemExit("TUTOR_HOST must be 127.0.0.1 or localhost")
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level="warning")


if __name__ == "__main__":
    run()
