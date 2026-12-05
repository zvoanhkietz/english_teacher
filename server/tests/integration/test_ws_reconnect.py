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
BROKE = 4000  # the app's "this socket is dead" (ws/client.ts); a real drop sends no close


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


def saved(client, profile_id, auth, count=1):
    for _ in range(60):
        if len(lessons(client, profile_id, auth)) >= count:
            return True
        time.sleep(0.05)
    return False


def resume(client, ws):
    """A resumed socket's first messages: ready, its state, then lesson.resumed."""
    hello(client, ws, resume=True)
    resumed, seen = until(ws, "lesson.resumed")
    return resumed, [m["type"] for m in seen]


def test_the_same_lesson_goes_on_after_a_drop(waiting):
    client, llm = waiting
    kiet, auth = profile(client)
    with client.websocket_connect("/ws", headers=ORIGIN) as ws:
        start_lesson(client, ws, kiet)
        ws.close(code=BROKE)
    assert client.get("/health").json()["lessons"] == 1  # it waits, and still counts
    assert lessons(client, kiet, auth) == []  # not closed, not saved yet
    asked = len(llm.received)
    with client.websocket_connect("/ws", headers=ORIGIN) as ws:
        resumed, first = resume(client, ws)
        assert resumed["ok"] is True and resumed["awayS"] >= 0
        assert first[0] == "ready"  # the app learns this connection's settings again
        until(ws, "turn.end")  # she speaks again: welcomed back
    assert len(llm.received) == asked + 1  # the same Claude session, one more turn
    assert 'type="reconnected"' in llm.received[-1].text


def test_a_tab_closed_on_purpose_ends_its_lesson_at_once(waiting):
    client, _ = waiting
    kiet, auth = profile(client)
    with client.websocket_connect("/ws", headers=ORIGIN) as ws:
        start_lesson(client, ws, kiet)
        ws.close(code=1001)  # a page closed or reloaded
    assert saved(client, kiet, auth)
    assert client.get("/health").json()["lessons"] == 0


def test_a_new_lesson_of_the_account_closes_the_one_waiting(waiting):
    client, _ = waiting
    kiet, auth = profile(client)
    with client.websocket_connect("/ws", headers=ORIGIN) as ws:
        start_lesson(client, ws, kiet)
        ws.close(code=BROKE)
    with client.websocket_connect("/ws", headers=ORIGIN) as ws:
        hello(client, ws, resume=False)  # another page of the account: the lesson still waits
        until(ws, "ready")
        assert client.get("/health").json()["lessons"] == 1
        ws.send_text(json.dumps({"type": "lesson.start", "profileId": kiet}))
        until(ws, "turn.end")  # a new lesson; the waiting one closed, saved
        assert saved(client, kiet, auth)


def test_a_resume_takes_the_lesson_off_a_half_open_socket(waiting):
    client, llm = waiting
    kiet, _ = profile(client)
    with client.websocket_connect("/ws", headers=ORIGIN) as old:
        start_lesson(client, old, kiet)
        # the phone switched networks: the server still holds the old socket open
        with client.websocket_connect("/ws", headers=ORIGIN) as new:
            resumed, _ = resume(client, new)
            assert resumed["ok"] is True
            until(new, "turn.end")
    assert 'type="reconnected"' in llm.received[-1].text


def test_too_late_the_device_is_told_the_lesson_is_over():
    client, _ = make_client(grace_s=0.2)
    with client:
        kiet, auth = profile(client)
        with client.websocket_connect("/ws", headers=ORIGIN) as ws:
            start_lesson(client, ws, kiet)
            ws.close(code=BROKE)
        time.sleep(0.5)
        with client.websocket_connect("/ws", headers=ORIGIN) as ws:
            resumed, _ = resume(client, ws)
            assert resumed["ok"] is False
        assert len(lessons(client, kiet, auth)) == 1
