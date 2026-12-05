import json

import numpy as np
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from tutor.config import Settings
from tutor.fakes import FAKE_RATE, FakeEvaluator, FakeLlm, FakeStt, FakeTts, FakeTurnDetector
from tutor.main import CLOSE_FORBIDDEN, create_app
from tutor.protocol import decode_binary, encode_binary
from tutor.session.orchestrator import Engines
from tutor.tts.router import TtsRouter

ORIGIN = {"origin": "http://localhost:5173"}


def fake_grader(_settings: Settings) -> FakeEvaluator:
    return FakeEvaluator()


@pytest.fixture
def fakes():
    return {"llm": FakeLlm(), "stt": FakeStt(), "turn": FakeTurnDetector()}


@pytest.fixture
def client(fakes):
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        live_needs_course=False,  # these lessons test teaching; learner/access.py has its own
        silence_nudge_s=30,
        journal_dir=None,
        debug_audio_dir=None,
        db_path=None,
        ready_check=False,  # these lessons begin with her greeting (tests/…/test_ready_flow.py)
        leave_after_s=None,
    )

    def factory(_s):
        return Engines(
            fakes["stt"],
            fakes["turn"],
            TtsRouter(FakeTts(), FakeTts(), FAKE_RATE),
            lambda: fakes["llm"],
        )

    with TestClient(
        create_app(settings, factory, web_dist=None, evaluator_factory=fake_grader),
        base_url="http://localhost",
    ) as c:
        yield c


def token(client):
    return client.get("/token").json()["token"]


def connect(client):
    ws = client.websocket_connect("/ws", headers=ORIGIN)
    return ws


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


def assert_closed(ws, code):
    msg = ws.receive()
    assert msg["type"] == "websocket.close" and msg["code"] == code


def utterance(uid="u1", seconds=1.5):
    audio = (0.05 * np.random.default_rng(0).standard_normal(int(16000 * seconds))).astype("<f4")
    return encode_binary(
        {"type": "utterance.audio", "utteranceId": uid, "sampleRate": 16000}, audio.tobytes()
    )


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "lessons": 0, "speech": "ok"}


class _InLesson:
    in_lesson = True


def test_health_counts_the_lessons_going_on_so_a_deploy_can_wait(client):
    conn = _InLesson()
    client.app.state.live.join("lan@example.com", conn)
    try:
        assert client.get("/health").json() == {"status": "ok", "lessons": 1, "speech": "ok"}
    finally:
        client.app.state.live.leave(conn)
    assert client.get("/health").json()["lessons"] == 0


def test_token_rejects_foreign_host(client):
    assert client.get("/token", headers={"host": "evil.example:8787"}).status_code == 403


def test_ws_rejects_foreign_origin(client):
    with (
        pytest.raises(WebSocketDisconnect) as info,
        client.websocket_connect("/ws", headers={"origin": "https://evil.example"}) as ws,
    ):
        ws.receive()
    assert info.value.code == CLOSE_FORBIDDEN


def test_ws_rejects_bad_token(client):
    with connect(client) as ws:
        hello(ws, "wrong")
        assert_closed(ws, CLOSE_FORBIDDEN)


def test_a_second_device_connects_but_cannot_start_a_second_lesson(client):
    tok = token(client)
    with connect(client) as ws1:
        hello(ws1, tok)
        until(ws1, lambda m: m["type"] == "state" and m["state"] == "idle")
        with connect(client) as ws2:  # the phone, while the Mac is open: both connect
            hello(ws2, tok)
            until(ws2, lambda m: m["type"] == "state" and m["state"] == "idle")
            ws1.send_text(json.dumps({"type": "lesson.start"}))
            until(ws1, lambda m: m["type"] == "turn.end")
            ws2.send_text(json.dumps({"type": "lesson.start"}))
            refused = until(ws2, lambda m: m["type"] == "error")[-1]
            assert refused["code"] == "lesson_busy" and refused["recoverable"] is True
            assert "thiết bị khác" in refused["messageVi"]


def test_a_cloudflare_request_without_a_checkable_login_is_refused(client):
    tok = token(client)
    headers = {**ORIGIN, "cf-ray": "abc", "cf-access-jwt-assertion": "x.y.z"}
    with client.websocket_connect("/ws", headers=headers) as ws:
        hello(ws, tok)
        assert_closed(ws, CLOSE_FORBIDDEN)


def test_full_lesson_flow(client, fakes):
    with connect(client) as ws:
        hello(ws, token(client))
        until(ws, lambda m: m["type"] == "state" and m["state"] == "idle")

        ws.send_text(json.dumps({"type": "lesson.start"}))
        seen = until(ws, lambda m: m["type"] == "turn.end")
        types = [m["type"] for m in seen]
        assert "speech.segment" in types and "speech.audio" in types
        audio = [m for m in seen if m["type"] == "speech.audio"]
        assert audio[-1]["last"] is True and audio[0]["sampleRate"] == FAKE_RATE
        assert {"type": "state", "state": "speaking"} in seen
        assert '<event type="lesson_start"/>' in fakes["llm"].received[0].text

        ws.send_text(json.dumps({"type": "playback.idle", "turnId": 1}))
        until(ws, lambda m: m == {"type": "state", "state": "listening"})

        ws.send_bytes(utterance())
        seen = until(ws, lambda m: m["type"] == "turn.end")
        stt = next(m for m in seen if m["type"] == "stt.result")
        assert stt["text"] == "I go to the market yesterday."
        fix = next(m for m in seen if m["type"] == "correction")
        assert fix["better"] == "I went" and fix["whyVi"]
        assert next(m for m in seen if m["type"] == "level")["cefr"] == "A2"
        spoken = " ".join(m["text"] for m in seen if m["type"] == "speech.segment")
        assert "<" not in spoken and "market" in spoken
        assert "<learner>I go to the market yesterday.</learner>" in fakes["llm"].received[1].text

        ws.send_text(json.dumps({"type": "lesson.end"}))
        until(ws, lambda m: m["type"] == "turn.end")
        ws.send_text(json.dumps({"type": "playback.idle", "turnId": 3}))
        until(ws, lambda m: m == {"type": "state", "state": "idle"})
    assert fakes["llm"].closed == 1


def test_low_turn_score_sends_pending(client, fakes):
    fakes["turn"].probability = 0.1
    with connect(client) as ws:
        hello(ws, token(client))
        ws.send_text(json.dumps({"type": "lesson.start"}))
        until(ws, lambda m: m["type"] == "turn.end")
        ws.send_text(json.dumps({"type": "playback.idle", "turnId": 1}))
        ws.send_bytes(utterance())
        until(ws, lambda m: m["type"] == "turn.pending")
        ws.send_text(json.dumps({"type": "turn.force_end"}))
        until(ws, lambda m: m["type"] == "turn.end")
    assert len(fakes["llm"].received) == 2


def test_bad_messages_return_errors_not_disconnect(client):
    with connect(client) as ws:
        hello(ws, token(client))
        ws.send_text("{not json")
        assert until(ws, lambda m: m["type"] == "error")[-1]["code"] == "protocol_error"
        ws.send_bytes(b"\x01")
        assert until(ws, lambda m: m["type"] == "error")[-1]["code"] == "protocol_error"
        ws.send_text(json.dumps({"type": "lesson.start"}))
        until(ws, lambda m: m["type"] == "turn.end")


def overlap_utterance(uid):
    audio = (0.05 * np.random.default_rng(1).standard_normal(16000)).astype("<f4")
    header = {"type": "utterance.audio", "utteranceId": uid, "sampleRate": 16000, "overlap": True}
    return encode_binary(header, audio.tobytes())


def test_echo_and_noise_never_interrupt_the_teacher(client, fakes):
    with connect(client) as ws:
        hello(ws, token(client))
        until(ws, lambda m: m["type"] == "state" and m["state"] == "idle")
        ws.send_text(json.dumps({"type": "lesson.start"}))
        until(ws, lambda m: m["type"] == "turn.end")  # audio still "playing": phase speaking

        fakes["stt"].text = "How was your day?"  # the teacher's own words leaking into the mic
        ws.send_bytes(overlap_utterance("echo1"))
        fakes["stt"].text = ""  # a cough
        ws.send_bytes(overlap_utterance("noise1"))
        fakes["stt"].text = "Hi Emma!"  # a friendly reply: she keeps talking
        ws.send_bytes(overlap_utterance("hi1"))
        fakes["stt"].text = "Sorry, can you repeat?"  # the learner, for real
        ws.send_bytes(overlap_utterance("real1"))
        seen = until(ws, lambda m: m["type"] == "barge.confirm")
        assert seen[-1] == {"type": "barge.confirm", "turnId": 1}
        heard = [m for m in seen if m["type"] != "utterance.received"]  # arrival is not hearing
        assert not any(m.get("utteranceId") in ("echo1", "noise1", "hi1") for m in heard)


def test_short_sound_that_began_before_her_audio_does_not_stop_her(client, fakes):
    with connect(client) as ws:
        hello(ws, token(client))
        until(ws, lambda m: m["type"] == "state" and m["state"] == "idle")
        ws.send_text(json.dumps({"type": "lesson.start"}))
        until(ws, lambda m: m["type"] == "turn.end")  # she is speaking (audio playing)
        fakes["stt"].text = "CQ."  # not flagged overlap: it began just before her audio
        ws.send_bytes(utterance("cq1"))
        fakes["stt"].text = "Can you repeat that?"
        ws.send_bytes(utterance("real2"))
        seen = until(ws, lambda m: m["type"] == "barge.confirm")
        heard = [m for m in seen if m["type"] != "utterance.received"]
        assert not any(m.get("utteranceId") == "cq1" for m in heard)


def test_a_lesson_for_a_profile_shows_up_in_its_history(client, fakes):
    tok = token(client)
    auth = {"x-tutor-token": tok}
    kiet = client.post("/api/profiles", json={"name": "Kiet"}, headers=auth).json()["data"]
    with connect(client) as ws:
        hello(ws, tok)
        until(ws, lambda m: m["type"] == "state" and m["state"] == "idle")
        ws.send_text(json.dumps({"type": "lesson.start", "avatar": "mao", "profileId": kiet["id"]}))
        until(ws, lambda m: m["type"] == "turn.end")
        assert "learner_profile: name: Kiet | adult" in fakes["llm"].received[0].text
        ws.send_text(json.dumps({"type": "playback.idle", "turnId": 1}))
        ws.send_bytes(utterance())
        until(ws, lambda m: m["type"] == "turn.end")
        ws.send_text(json.dumps({"type": "playback.idle", "turnId": 2}))
        ws.send_text(json.dumps({"type": "lesson.end"}))
        until(ws, lambda m: m["type"] == "turn.end")
        ws.send_text(json.dumps({"type": "playback.idle", "turnId": 3}))
        saved = until(ws, lambda m: m["type"] == "lesson.saved")[-1]
        ready = until(ws, lambda m: m["type"] == "lesson.report_ready")[-1]
        assert ready["lessonId"] == saved["lessonId"]

    history = client.get(f"/api/profiles/{kiet['id']}/lessons", headers=auth).json()
    assert [x["id"] for x in history["data"]] == [saved["lessonId"]]
    detail = client.get(f"/api/lessons/{saved['lessonId']}", headers=auth).json()["data"]
    assert [t["who"] for t in detail["turns"]] == ["teacher", "learner", "teacher", "teacher"]
    assert detail["mistakes"][0]["better"] == "I went"
    assert detail["lesson"]["cefr"] == "A2"
    assert detail["lesson"]["status"] == "skipped"  # one learner turn: too short to grade
    assert detail["metrics"]["learner_turns"] == 1


def test_an_app_that_can_is_offered_the_direct_path(fakes):
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        live_needs_course=False,  # these lessons test teaching; learner/access.py has its own
        journal_dir=None,
        debug_audio_dir=None,
        db_path=None,
        stun_servers=(),  # tests stay off the network: this Mac's own addresses only
    )

    def factory(_s):
        return Engines(
            fakes["stt"],
            fakes["turn"],
            TtsRouter(FakeTts(), FakeTts(), FAKE_RATE),
            lambda: fakes["llm"],
        )

    app = create_app(settings, factory, web_dist=None, evaluator_factory=fake_grader)
    with TestClient(app, base_url="http://localhost") as client, connect(client) as ws:
        ws.send_text(
            json.dumps(
                {"type": "hello", "clientVersion": "1", "token": token(client), "direct": True}
            )
        )
        seen = until(ws, lambda m: m["type"] == "rtc.offer")
        offer = seen[-1]
        assert "webrtc-datachannel" in offer["sdp"]
        assert offer["stun"] == []


def test_an_older_app_is_not_offered_it(client):
    with connect(client) as ws:
        hello(ws, token(client))
        ws.send_text(json.dumps({"type": "lesson.start"}))
        seen = until(ws, lambda m: m["type"] == "turn.end")
        assert not any(m["type"] == "rtc.offer" for m in seen)
