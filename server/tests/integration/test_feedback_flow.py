"""Ratings, the grader's notes and the admin page, through the REST API."""

import pytest
from fastapi.testclient import TestClient

from tutor.config import Settings
from tutor.fakes import (
    FAKE_RATE,
    FAKE_REPORT,
    FakeAsk,
    FakeEvaluator,
    FakeLlm,
    FakeStt,
    FakeTts,
    FakeTurnDetector,
)
from tutor.learner.models import Lesson, LessonEnd, Turn
from tutor.main import create_app
from tutor.session.orchestrator import Engines
from tutor.tts.router import TtsRouter

ADMIN = "admin@example.com"


class FakeVerifier:
    async def email(self, token):
        return token


@pytest.fixture
def client():
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None, journal_dir=None, debug_audio_dir=None, db_path=None, admin_emails=(ADMIN,)
    )
    report = {
        **FAKE_REPORT,
        "app_feedback": [
            {"kind": "issue", "area": "listening", "text_vi": "Không hiểu câu hỏi của Emma."},
            {"kind": "bogus", "text_vi": "dropped by the validator"},
        ],
    }

    def factory(_s):
        return Engines(
            FakeStt(), FakeTurnDetector(), TtsRouter(FakeTts(), FakeTts(), FAKE_RATE), FakeLlm
        )

    app = create_app(
        settings,
        factory,
        web_dist=None,
        evaluator_factory=lambda _s: FakeEvaluator(report=report),
        analyst_factory=lambda _s: FakeAsk(),
    )
    with TestClient(app, base_url="http://localhost") as c:
        c.app.state.verifier = FakeVerifier()
        yield c


@pytest.fixture
def token(client):
    return client.get("/token").json()["token"]


def as_user(token, email):
    return {"x-tutor-token": token, "cf-ray": "1", "cf-access-jwt-assertion": email}


def lesson_of(client, headers, name):
    pid = client.post("/api/profiles", json={"name": name}, headers=headers).json()["data"]["id"]
    lessons = client.app.state.learner.lessons

    async def seed():
        at = "2026-12-01T03:00:00+00:00"
        await lessons.create(Lesson(id=f"l-{name}", profile_id=pid, started_at=at))
        for i in range(6):
            await lessons.append_turn(Turn(f"l-{name}", 2 * i + 1, "teacher", "What did you do?"))
            await lessons.append_turn(Turn(f"l-{name}", 2 * i + 2, "learner", "I go to market."))
        await lessons.finish(LessonEnd(f"l-{name}", at, 300.0, "recorded", 6, 60.0))

    client.portal.call(seed)
    return pid, f"l-{name}"


def test_learners_rate_lessons_and_low_ratings_are_explained(client, token):
    lan = as_user(token, "lan@example.com")
    _, lesson_id = lesson_of(client, lan, "Lan")
    scale = client.get("/api/rating-scale", headers=lan).json()["data"]
    assert [s["label"] for s in scale] == [
        "Rất không hài lòng",
        "Không hài lòng",
        "Bình thường",
        "Hài lòng",
        "Rất hài lòng",
    ]
    good = client.post(f"/api/lessons/{lesson_id}/rating", json={"stars": 4}, headers=lan)
    assert good.json()["data"] == {"stars": 4, "label": "Hài lòng", "comment": ""}
    assert client.app.state.learner.feedback.analyst.calls == []  # 4 stars: nothing to explain
    low = client.post(
        f"/api/lessons/{lesson_id}/rating", json={"stars": 2, "comment": "Nhanh quá"}, headers=lan
    )
    assert low.status_code == 200
    other = as_user(token, "minh@example.com")
    stolen = client.post(f"/api/lessons/{lesson_id}/rating", json={"stars": 5}, headers=other)
    assert stolen.status_code == 404
    bad = client.post(f"/api/lessons/{lesson_id}/rating", json={"stars": 6}, headers=lan)
    assert bad.status_code == 422
    admin = as_user(token, ADMIN)
    view = client.get("/api/admin/overview?days=30", headers=admin).json()["data"]
    assert view["ratings"]["count"] == 1 and view["ratings"]["stars"]["2"] == 1
    low_one = view["ratings"]["low"][0]
    assert low_one["comment"] == "Nhanh quá" and low_one["reasonVi"].startswith(
        "Emma nói quá nhanh"
    )
    assert any(g["kind"] == "problem" and g["area"] == "speed" for g in view["groups"])
    prompt = client.app.state.learner.feedback.analyst.calls[0]
    assert "Nhanh quá" in prompt and "I go to market." in prompt


def test_the_grader_notes_reach_the_admin_page_and_can_be_closed(client, token):
    lan = as_user(token, "lan@example.com")
    _, lesson_id = lesson_of(client, lan, "Lan")
    client.portal.call(client.app.state.learner.grader.grade, lesson_id)
    admin = as_user(token, ADMIN)
    view = client.get("/api/admin/overview", headers=admin).json()["data"]
    item = view["items"][0]
    assert (item["kind"], item["area"], item["profileName"]) == ("issue", "listening", "Lan")
    assert len(view["items"]) == 1  # the malformed note was dropped
    assert view["learners"][0]["name"] == "Lan" and view["learners"][0]["issues"]
    done = client.patch(f"/api/admin/feedback/{item['id']}", json={"status": "done"}, headers=admin)
    assert done.status_code == 200
    again = client.get("/api/admin/overview", headers=admin).json()["data"]
    assert again["items"][0]["status"] == "done" and again["groups"][0]["open"] == 0
    bad = client.patch(f"/api/admin/feedback/{item['id']}", json={"status": "x"}, headers=admin)
    assert bad.status_code == 422
    missing = client.patch("/api/admin/feedback/9999", json={"status": "done"}, headers=admin)
    assert missing.status_code == 422


def test_only_the_admin_account_sees_the_admin_page(client, token):
    lan = as_user(token, "lan@example.com")
    assert client.get("/api/admin/overview", headers=lan).status_code == 404
    assert client.post("/api/admin/digest", headers=lan).status_code == 404
    assert client.get("/api/admin/overview", headers={"x-tutor-token": token}).status_code == 404
    me = client.get("/api/me", headers=as_user(token, ADMIN)).json()["data"]
    assert me["isAdmin"] is True
    assert client.get("/api/me", headers=lan).json()["data"]["isAdmin"] is False


def test_the_digest_ranks_what_to_do_next(client, token):
    admin = as_user(token, ADMIN)
    empty = client.post("/api/admin/digest?days=7", headers=admin)
    assert empty.status_code == 422  # nothing gathered yet
    lan = as_user(token, "lan@example.com")
    _, lesson_id = lesson_of(client, lan, "Lan")
    client.post(f"/api/lessons/{lesson_id}/rating", json={"stars": 1}, headers=lan)
    made = client.post("/api/admin/digest?days=7", headers=admin).json()["data"]
    assert made["actions"][0]["title_vi"] == "Nói chậm hơn ở A2" and made["createdAt"]
    view = client.get("/api/admin/overview", headers=admin).json()["data"]
    assert view["digest"]["summary_vi"] == "Học viên học đều."


def test_the_admin_sees_what_claude_costs_for_each_learner(client, token):
    from tutor.llm.usage import Usage

    lan = as_user(token, "lan@example.com")
    _, lesson_id = lesson_of(client, lan, "Lan")
    lesson_of(client, as_user(token, "minh@example.com"), "Minh")  # did nothing that costs
    learner = client.app.state.learner
    # Emma's turns, then the grading (its tokens come with the report)
    emma = Usage(input_tokens=30, output_tokens=400, cache_read_tokens=86_000, cost_usd=0.02)
    client.portal.call(learner.lessons.add_ai_usage, lesson_id, "lesson", emma)
    learner.grader._evaluator.report = {
        **learner.grader._evaluator.report,
        "cost_usd": 0.03,
        "tokens": [100, 800, 40_000, 2_000],
    }
    client.portal.call(learner.grader.grade, lesson_id)
    # a low rating is explained by Claude (counted on Lan), a digest is no one's
    client.post(f"/api/lessons/{lesson_id}/rating", json={"stars": 1}, headers=lan)
    admin = as_user(token, ADMIN)
    assert client.post("/api/admin/digest?days=30", headers=admin).status_code == 200
    cost = client.get("/api/admin/overview?days=30", headers=admin).json()["data"]["aiUsage"]
    first = cost["learners"][0]
    assert (first["name"], first["account"], first["lessons"]) == ("Lan", "lan@example.com", 1)
    assert (first["inputTokens"], first["outputTokens"]) == (30 + 100 + 50, 400 + 800 + 200)
    assert first["cacheReadTokens"] == 86_000 + 40_000 + 4_000
    assert first["costUsd"] == pytest.approx(0.06)  # Emma 0.02 + grading 0.03 + analysis 0.01
    assert first["costCredit"] == pytest.approx(1.6)  # 0.06 USD × 26 000 đ / 1 000 đ
    assert first["feeCredit"] == 10 and first["marginCredit"] == pytest.approx(8.4)
    assert cost["learners"][1]["name"] == "Minh" and cost["learners"][1]["costUsd"] == 0
    assert cost["system"]["costUsd"] == pytest.approx(0.01)  # the digest
    assert cost["total"]["costUsd"] == pytest.approx(0.07) and cost["total"]["feeCredit"] == 10
    assert cost["countedSince"] is not None
    # the lessons keep their own total (Emma and grading, not the analysis): /stats/ai-cost
    lessons, usd = client.portal.call(learner.lessons.ai_cost_since, "2026-11-01")
    assert lessons == 2 and usd == pytest.approx(0.05)
