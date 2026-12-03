"""The live lesson's gate (learner/access.py) over the socket: no course, no lesson; then the
placement test; then a free talk that carries its time limit."""

import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from tutor.config import Settings
from tutor.fakes import FAKE_RATE, FakeEvaluator, FakeLlm, FakeStt, FakeTts, FakeTurnDetector
from tutor.learner import free_talk as ft
from tutor.learner.competency import SkillState
from tutor.main import create_app
from tutor.session.orchestrator import Engines
from tutor.tts.router import TtsRouter

ORIGIN = {"origin": "http://localhost:5173"}


@pytest.fixture
def client():
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        journal_dir=None,
        debug_audio_dir=None,
        db_path=None,
        ready_check=False,
        leave_after_s=None,
        stun_servers=(),
    )
    assert settings.live_needs_course  # the gate is on by default

    def factory(_s):
        engines = (FakeStt(), FakeTurnDetector(), TtsRouter(FakeTts(), FakeTts(), FAKE_RATE))
        return Engines(*engines, FakeLlm)

    app = create_app(settings, factory, web_dist=None, evaluator_factory=lambda _: FakeEvaluator())
    with TestClient(app, base_url="http://localhost") as c:
        yield c


def until(ws, predicate, limit=200):
    for _ in range(limit):
        m = ws.receive()
        if m.get("text") is None:
            continue
        msg = json.loads(m["text"])
        if predicate(msg):
            return msg
    raise AssertionError("not seen")


def start(client, tok, profile_id):
    """Ask for a free talk; returns the error or the lesson.info that answered."""
    with client.websocket_connect("/ws", headers=ORIGIN) as ws:
        ws.send_text(json.dumps({"type": "hello", "clientVersion": "1", "token": tok}))
        until(ws, lambda m: m["type"] == "state" and m["state"] == "idle")
        ws.send_text(json.dumps({"type": "lesson.start", "profileId": profile_id}))
        answer = until(ws, lambda m: m["type"] in ("error", "lesson.info"))
        if answer["type"] == "lesson.info":  # let her greeting finish before the socket closes
            until(ws, lambda m: m["type"] == "turn.end")
        return answer


def test_a_lesson_needs_a_course_then_the_placement_test_and_a_chat_is_timed(client):
    tok = client.get("/token").json()["token"]
    auth = {"x-tutor-token": tok}
    kiet = client.post("/api/profiles", json={"name": "Kiet"}, headers=auth).json()["data"]
    home = client.get(f"/api/profiles/{kiet['id']}/home", headers=auth).json()["data"]
    assert home["access"]["stage"] == "enroll"
    talk = home["access"]["freeTalk"]
    assert (talk["chatsLeft"], talk["lessonMaxS"]) == (ft.DAILY_CHATS, ft.LESSON_MAX_MIN * 60)

    refused = start(client, tok, kiet["id"])
    assert (refused["type"], refused["code"]) == ("error", "no_course")
    assert refused["messageVi"].startswith("Bạn cần đăng ký khoá học")

    paid = client.post(
        f"/api/profiles/{kiet['id']}/course", json={"goalCefr": "A2", "months": 1}, headers=auth
    )
    assert paid.status_code == 201
    assert start(client, tok, kiet["id"])["code"] == "needs_placement"
    bought = client.post(f"/api/profiles/{kiet['id']}/free-talk/extra", headers=auth)
    assert bought.status_code == 422  # nothing to buy before free talk opens

    # placed (as the placement test would leave it): free talk opens, for 30 minutes at most
    learner = client.app.state.learner
    placed = SkillState(1.5, 1.5, 0.8, 4, date(2026, 12, 3), 1)
    client.portal.call(learner.competency.save_states, kiet["id"], {"grammar": placed})
    info = start(client, tok, kiet["id"])
    assert info["type"] == "lesson.info" and info["timeLimitS"] == ft.LESSON_MAX_MIN * 60

    bought = client.post(f"/api/profiles/{kiet['id']}/free-talk/extra", headers=auth)
    assert bought.status_code == 201
    assert bought.json()["data"]["chatsLeft"] == ft.DAILY_CHATS + ft.EXTRA_CHATS


def test_with_the_rules_off_the_home_page_and_the_gate_say_nothing(client):
    # (the fake-engine browser tests run this way: scripts/serve_fake.py)
    client.app.state.learner.access = None
    tok = client.get("/token").json()["token"]
    auth = {"x-tutor-token": tok}
    an = client.post("/api/profiles", json={"name": "An"}, headers=auth).json()["data"]
    home = client.get(f"/api/profiles/{an['id']}/home", headers=auth).json()["data"]
    assert home["access"] is None
    info = start(client, tok, an["id"])
    assert info["type"] == "lesson.info" and info["timeLimitS"] == 0
