"""A device that goes silent on a socket that never closed is let go (tutor/keep_alive.py)."""

import json
import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from tutor import keep_alive
from tutor.config import Settings
from tutor.fakes import FAKE_RATE, FakeEvaluator, FakeLlm, FakeStt, FakeTts, FakeTurnDetector
from tutor.main import create_app
from tutor.session.orchestrator import Engines
from tutor.tts.router import TtsRouter

ORIGIN = {"origin": "http://localhost:5173"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(keep_alive, "PING_EVERY_S", 0.05)
    monkeypatch.setattr(keep_alive, "SILENT_CLOSE_S", 0.4)
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        journal_dir=None,
        debug_audio_dir=None,
        db_path=None,
        ready_check=False,
        leave_after_s=None,
        stun_servers=(),
        live_needs_course=False,
        reconnect_grace_s=0.3,  # a lesson waits this long for its device (session/parking.py)
    )

    def factory(_s):
        engines = (FakeStt(), FakeTurnDetector(), TtsRouter(FakeTts(), FakeTts(), FAKE_RATE))
        return Engines(*engines, FakeLlm)

    app = create_app(settings, factory, web_dist=None, evaluator_factory=lambda _: FakeEvaluator())
    with TestClient(app, base_url="http://localhost") as c:
        yield c


def hello(client, ws):
    tok = client.get("/token").json()["token"]
    ws.send_text(json.dumps({"type": "hello", "clientVersion": "1", "token": tok}))


def pings_until_closed(ws, answer_for_s: float, limit_s: float = 5.0) -> tuple[int, int | None]:
    """Answer each ping for `answer_for_s`, then go silent; returns (pings, close code)."""
    began = time.monotonic()
    pings = 0
    while time.monotonic() - began < limit_s:
        try:
            m = ws.receive()
        except WebSocketDisconnect as exc:
            return pings, exc.code
        if m["type"] == "websocket.close":
            return pings, m.get("code")
        if m.get("text") and json.loads(m["text"])["type"] == "ping":
            pings += 1
            if time.monotonic() - began < answer_for_s:
                ws.send_text(json.dumps({"type": "pong"}))
    return pings, None


def test_the_server_pings_and_lets_a_silent_device_go(client):
    with client.websocket_connect("/ws", headers=ORIGIN) as ws:
        hello(client, ws)
        pings, code = pings_until_closed(ws, answer_for_s=0.5)
    assert pings >= 5
    assert code == keep_alive.CLOSE_SILENT


def test_a_device_that_answers_keeps_its_connection(client):
    with client.websocket_connect("/ws", headers=ORIGIN) as ws:
        hello(client, ws)
        pings, code = pings_until_closed(ws, answer_for_s=10, limit_s=1.5)
    assert pings >= 10 and code is None


def test_a_lesson_on_a_silent_device_waits_for_it_then_is_saved(client):
    tok = client.get("/token").json()["token"]
    auth = {"x-tutor-token": tok}
    kiet = client.post("/api/profiles", json={"name": "Kiet"}, headers=auth).json()["data"]
    with client.websocket_connect("/ws", headers=ORIGIN) as ws:
        hello(client, ws)
        ws.send_text(json.dumps({"type": "lesson.start", "profileId": kiet["id"]}))
        pings, code = pings_until_closed(ws, answer_for_s=0.5)
    assert code == keep_alive.CLOSE_SILENT
    for _ in range(50):  # saved once nobody came back for it
        page = client.get(f"/api/profiles/{kiet['id']}/lessons", headers=auth).json()["data"]
        if page:
            break
        time.sleep(0.05)
    assert len(page) == 1
