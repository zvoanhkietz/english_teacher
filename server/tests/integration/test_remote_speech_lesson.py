"""An app whose models live in the speech service (settings.speech_url): a whole lesson through
it, and what the app says while the service cannot be asked."""

import asyncio
import json
import threading
from collections.abc import Iterator

import numpy as np
import pytest
import uvicorn
from fastapi.testclient import TestClient

from tutor.config import Settings
from tutor.fakes import FakeEvaluator, FakeLlm, FakePronScorer, FakeStt, FakeTts, FakeTurnDetector
from tutor.main import create_app
from tutor.protocol import decode_binary, encode_binary
from tutor.remote_speech import RemotePron, RemoteStt, RemoteTts, RemoteTurn, SpeechClient
from tutor.session.orchestrator import Engines
from tutor.speech import wire
from tutor.speech.local import SpeechEngines
from tutor.speech.server import create_speech_app
from tutor.speech.settings import SpeechSettings
from tutor.tts.router import TtsRouter

ORIGIN = {"origin": "http://localhost:5173"}


def connect(client):
    return client.websocket_connect("/ws", headers=ORIGIN)


def token(client):
    return client.get("/token").json()["token"]


def hello(ws, tok):
    ws.send_text(json.dumps({"type": "hello", "clientVersion": "1", "token": tok}))


def recv(ws):
    m = ws.receive()
    if m.get("text") is not None:
        return json.loads(m["text"])
    header, payload = decode_binary(m["bytes"])
    return {**header, "_bytes": len(payload)}


def until(ws, predicate, limit=200):
    seen = []
    for _ in range(limit):
        msg = recv(ws)
        seen.append(msg)
        if predicate(msg):
            return seen
    raise AssertionError(f"not seen; got types {[m['type'] for m in seen]}")


def utterance(uid="u1", seconds=1.5):
    audio = (0.05 * np.random.default_rng(0).standard_normal(int(16000 * seconds))).astype("<f4")
    return encode_binary(
        {"type": "utterance.audio", "utteranceId": uid, "sampleRate": 16000}, audio.tobytes()
    )


@pytest.fixture
def models() -> SpeechEngines:
    voice = FakeTts(sample_rate=wire.TTS_SAMPLE_RATE)
    return SpeechEngines(FakeStt(), FakeTurnDetector(), voice, voice, FakePronScorer())


@pytest.fixture
def speech_url(models: SpeechEngines) -> Iterator[str]:
    """The speech service on a free local port, in its own thread (as its own container)."""
    settings = SpeechSettings(_env_file=None, gpu_log_every_s=0)  # type: ignore[call-arg]
    app = create_speech_app(settings, lambda _s: models)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    thread = threading.Thread(target=lambda: asyncio.run(server.serve()), daemon=True)
    thread.start()
    for _ in range(500):
        if server.started:
            break
        threading.Event().wait(0.01)
    assert server.started
    yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    server.should_exit = True
    thread.join(5)


def settings_for(url: str | None) -> Settings:
    return Settings(  # type: ignore[call-arg]
        _env_file=None,
        live_needs_course=False,
        silence_nudge_s=30,
        journal_dir=None,
        debug_audio_dir=None,
        db_path=None,
        ready_check=False,
        leave_after_s=None,
        speech_url=url,
    )


def app_asking(url: str, llm: FakeLlm) -> tuple[TestClient, SpeechClient]:
    """The app as compose runs it, but for Claude: its engines ask the speech service."""
    speech = SpeechClient(url, timeout_s=5.0)

    def factory(_s: Settings) -> Engines:
        tts = TtsRouter(RemoteTts(speech, "en"), RemoteTts(speech, "vi"), wire.TTS_SAMPLE_RATE)
        return Engines(RemoteStt(speech), RemoteTurn(speech), tts, lambda: llm, RemotePron(speech))

    app = create_app(
        settings_for(url), factory, web_dist=None, evaluator_factory=lambda _s: FakeEvaluator()
    )
    return TestClient(app, base_url="http://localhost"), speech


def test_a_whole_lesson_is_heard_and_spoken_through_the_speech_service(speech_url, models):
    llm = FakeLlm()
    client, _speech = app_asking(speech_url, llm)
    with client, connect(client) as ws:
        hello(ws, token(client))
        until(ws, lambda m: m["type"] == "state" and m["state"] == "idle")
        ws.send_text(json.dumps({"type": "lesson.start"}))
        seen = until(ws, lambda m: m["type"] == "turn.end")
        audio = [m for m in seen if m["type"] == "speech.audio"]
        assert audio and audio[0]["sampleRate"] == wire.TTS_SAMPLE_RATE and audio[-1]["last"]
        assert all(m["_bytes"] > 0 for m in audio[:-1])

        ws.send_text(json.dumps({"type": "playback.idle", "turnId": 1}))
        until(ws, lambda m: m == {"type": "state", "state": "listening"})
        ws.send_bytes(utterance())
        seen = until(ws, lambda m: m["type"] == "turn.end")
        heard = next(m for m in seen if m["type"] == "stt.result")
        assert heard["text"] == "I go to the market yesterday."
        assert "<learner>I go to the market yesterday.</learner>" in llm.received[1].text
    assert isinstance(models.stt, FakeStt) and models.stt.calls >= 1
    assert isinstance(models.en, FakeTts) and models.en.calls  # her words were read over there


class Speech:
    """Stands for the app's view of the speech service."""

    def __init__(self, state: str) -> None:
        self.state = state


@pytest.fixture
def client() -> Iterator[TestClient]:
    def factory(_s: Settings) -> Engines:
        tts = TtsRouter(FakeTts(), FakeTts(), 24000)
        return Engines(FakeStt(), FakeTurnDetector(), tts, FakeLlm)

    app = create_app(
        settings_for(None), factory, web_dist=None, evaluator_factory=lambda _s: FakeEvaluator()
    )
    with TestClient(app, base_url="http://localhost") as c:
        yield c


@pytest.mark.parametrize("state", ["down", "mismatch"])
def test_while_the_speech_service_cannot_be_asked_the_app_answers_and_says_so(client, state):
    client.app.state.speech = Speech(state)
    # the app itself is fine: a deploy reads `speech` apart from `status`
    assert client.get("/health").json() == {"status": "ok", "lessons": 0, "speech": state}


def test_a_lesson_does_not_start_while_her_ears_and_voice_restart_and_does_after(client):
    speech = Speech("down")
    client.app.state.speech = speech
    with connect(client) as ws:
        hello(ws, token(client))
        until(ws, lambda m: m["type"] == "state" and m["state"] == "idle")
        ws.send_text(json.dumps({"type": "lesson.start"}))
        refused = until(ws, lambda m: m["type"] == "error")[-1]
        assert refused["code"] == "speech_starting" and refused["recoverable"] is True
        assert "khởi động lại" in refused["messageVi"]
        assert client.get("/health").json()["lessons"] == 0

        speech.state = "ok"  # the service is back: the same page starts its lesson
        ws.send_text(json.dumps({"type": "lesson.start"}))
        seen = until(ws, lambda m: m["type"] == "turn.end")
        assert any(m["type"] == "speech.audio" for m in seen)


def test_an_app_given_a_speech_url_asks_it_and_knows_when_it_is_not_there():
    settings = settings_for("http://127.0.0.1:9")  # nothing listens on port 9
    app = create_app(settings, web_dist=None, evaluator_factory=lambda _s: FakeEvaluator())
    with TestClient(app, base_url="http://localhost") as c:  # it starts without the service
        assert isinstance(c.app.state.speech, SpeechClient)
        assert c.get("/health").json() == {"status": "ok", "lessons": 0, "speech": "down"}
        assert isinstance(c.app.state.engines.stt, RemoteStt)
