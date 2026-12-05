"""A device that drops mid-lesson gets the same lesson back when it reconnects in time."""

import json
import time

import pytest
from fastapi.testclient import TestClient

from tutor.config import Settings
from tutor.fakes import FAKE_RATE, FakeEvaluator, FakeLlm, FakeStt, FakeTts, FakeTurnDetector
from tutor.main import create_app
from tutor.session.orchestrator import Engines
from tutor.tts.router import TtsRouter

ORIGIN = {"origin": "http://localhost:5173"}


def make_client(grace_s):
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        journal_dir=None,
        debug_audio_dir=None,
        db_path=None,
        ready_check=False,
        leave_after_s=None,
        stun_servers=(),
        live_needs_course=False,
        reconnect_grace_s=grace_s,
    )
    llm = FakeLlm()

    def factory(_s):
        engines = (FakeStt(), FakeTurnDetector(), TtsRouter(FakeTts(), FakeTts(), FAKE_RATE))
        return Engines(*engines, lambda: llm)

    app = create_app(settings, factory, web_dist=None, evaluator_factory=lambda _: FakeEvaluator())
    return TestClient(app, base_url="http://localhost"), llm


@pytest.fixture
def waiting():
    client, llm = make_client(grace_s=30)
    with client as c:
        yield c, llm


def hello(client, ws, resume=False):
    tok = client.get("/token").json()["token"]
    ws.send_text(
        json.dumps({"type": "hello", "clientVersion": "1", "token": tok, "resume": resume})
    )


def recv(ws):
    m = ws.receive()
    return json.loads(m["text"]) if m.get("text") is not None else {"type": "binary"}


def until(ws, kind, limit=300):
    seen = []
    for _ in range(limit):
        msg = recv(ws)
        seen.append(msg)
        if msg["type"] == kind:
            return msg, seen
    raise AssertionError(f"no {kind}; got {[m['type'] for m in seen]}")


def profile(client):
    tok = client.get("/token").json()["token"]
    auth = {"x-tutor-token": tok}
    kiet = client.post("/api/profiles", json={"name": "Kiet"}, headers=auth).json()["data"]
    return kiet["id"], auth


def start_lesson(client, ws, profile_id):
    hello(client, ws)
    ws.send_text(json.dumps({"type": "lesson.start", "profileId": profile_id}))
    until(ws, "turn.end")  # her greeting


def lessons(client, profile_id, auth):
    return client.get(f"/api/profiles/{profile_id}/lessons", headers=auth).json()["data"]


def test_the_same_lesson_goes_on_after_a_drop(waiting):
    client, llm = waiting
    kiet, auth = profile(client)
    with client.websocket_connect("/ws", headers=ORIGIN) as ws:
        start_lesson(client, ws, kiet)
    assert client.get("/health").json()["lessons"] == 1  # it waits, and still counts
    assert lessons(client, kiet, auth) == []  # not closed, not saved yet
    asked = len(llm.received)
    with client.websocket_connect("/ws", headers=ORIGIN) as ws:
        hello(client, ws, resume=True)
        resumed, _ = until(ws, "lesson.resumed")
        assert resumed["ok"] is True and resumed["awayS"] >= 0
        until(ws, "turn.end")  # she speaks again: welcomed back
    assert len(llm.received) == asked + 1  # the same Claude session, one more turn
    assert 'type="reconnected"' in llm.received[-1].text


def test_a_fresh_page_closes_the_waiting_lesson_and_starts_clean(waiting):
    client, _ = waiting
    kiet, auth = profile(client)
    with client.websocket_connect("/ws", headers=ORIGIN) as ws:
        start_lesson(client, ws, kiet)
    with client.websocket_connect("/ws", headers=ORIGIN) as ws:
        hello(client, ws, resume=False)
        until(ws, "ready")
        for _ in range(50):
            if lessons(client, kiet, auth):
                break
            time.sleep(0.05)
        assert len(lessons(client, kiet, auth)) == 1
        assert client.get("/health").json()["lessons"] == 0


def test_too_late_the_device_is_told_the_lesson_is_over():
    client, _ = make_client(grace_s=0.2)
    with client:
        kiet, auth = profile(client)
        with client.websocket_connect("/ws", headers=ORIGIN) as ws:
            start_lesson(client, ws, kiet)
        time.sleep(0.5)
        with client.websocket_connect("/ws", headers=ORIGIN) as ws:
            hello(client, ws, resume=True)
            resumed, _ = until(ws, "lesson.resumed")
            assert resumed["ok"] is False
        assert len(lessons(client, kiet, auth)) == 1
