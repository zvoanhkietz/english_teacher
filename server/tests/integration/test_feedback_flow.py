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


class _InLesson:
    def __init__(self, profile_id):
        self.in_lesson = True
        self.live_profile = (profile_id, "2026-12-03T08:00:00+00:00")


def test_the_admin_sees_who_is_in_a_lesson_right_now(client, token):
    lan = as_user(token, "lan@example.com")
    profile_id, _ = lesson_of(client, lan, "Lan")
    admin = as_user(token, ADMIN)
    view = client.get("/api/admin/overview", headers=admin).json()["data"]
    assert view["learners"][0]["liveSince"] is None
    assert client.get("/api/admin/live", headers=admin).json()["data"] == {"live": {}}
    conn = _InLesson(profile_id)
    client.app.state.live.join("lan@example.com", conn)
    try:
        view = client.get("/api/admin/overview", headers=admin).json()["data"]
        assert view["learners"][0]["liveSince"] == "2026-12-03T08:00:00+00:00"
        live = client.get("/api/admin/live", headers=admin).json()["data"]["live"]
        assert live == {profile_id: "2026-12-03T08:00:00+00:00"}
        assert client.get("/api/admin/live", headers=lan).status_code == 404  # admin only
    finally:
        client.app.state.live.leave(conn)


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
    # each action of the digest keeps where it stands
    marked = client.patch("/api/admin/digest/actions/0", json={"status": "doing"}, headers=admin)
    assert marked.status_code == 200 and marked.json()["data"]["actions"][0]["status"] == "doing"
    view = client.get("/api/admin/overview", headers=admin).json()["data"]
    assert view["digest"]["actions"][0]["status"] == "doing"
    assert view["digest"]["summary_vi"] == "Học viên học đều."  # the rest is kept
    for index, status in ((99, "done"), (0, "x")):
        refused = client.patch(
            f"/api/admin/digest/actions/{index}", json={"status": status}, headers=admin
        )
        assert refused.status_code == 422
    lan_tries = client.patch("/api/admin/digest/actions/0", json={"status": "done"}, headers=lan)
    assert lan_tries.status_code == 404


def test_a_whole_group_of_notes_changes_status_at_once(client, token):
    lan = as_user(token, "lan@example.com")
    _, first = lesson_of(client, lan, "Lan")
    _, second = lesson_of(client, as_user(token, "minh@example.com"), "Minh")
    for lesson in (first, second):
        client.portal.call(client.app.state.learner.grader.grade, lesson)
    admin = as_user(token, ADMIN)
    view = client.get("/api/admin/overview", headers=admin).json()["data"]
    group = next(g for g in view["groups"] if g["area"] == "listening")
    assert len(group["itemIds"]) == 2 and group["statuses"] == {"new": 2}
    done = client.patch(
        "/api/admin/feedback", json={"ids": group["itemIds"], "status": "done"}, headers=admin
    )
    assert done.status_code == 200 and done.json()["data"] == {"changed": 2}
    again = client.get("/api/admin/overview", headers=admin).json()["data"]
    group = next(g for g in again["groups"] if g["area"] == "listening")
    assert (group["open"], group["statuses"]) == (0, {"done": 2})
    assert {i["status"] for i in again["items"]} == {"done"}
    for body in ({"ids": [], "status": "done"}, {"ids": [9999], "status": "done"}):
        assert client.patch("/api/admin/feedback", json=body, headers=admin).status_code == 422
    assert (
        client.patch(
            "/api/admin/feedback", json={"ids": group["itemIds"], "status": "x"}, headers=admin
        ).status_code
        == 422
    )
    assert (
        client.patch(
            "/api/admin/feedback", json={"ids": group["itemIds"], "status": "new"}, headers=lan
        ).status_code
        == 404
    )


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


# ---------- the notes and the code ----------
class FakeGit:
    """A project history that grows as the test commits."""

    def __init__(self) -> None:
        self.log: list = []

    def commit(self, sha: str, message: str, at: str = "2026-12-01T08:00:00+07:00") -> None:
        from tutor.learner.code_links import Commit

        subject, _, body = message.partition("\n")
        self.log.insert(0, Commit(sha * 40 if len(sha) == 1 else sha, subject, body.strip(), at))

    def commits(self):
        return tuple(self.log)

    def commit_base(self):
        return "https://github.com/owner/repo"


def notes_of(client, admin):
    return {
        i["id"]: i for i in client.get("/api/admin/overview", headers=admin).json()["data"]["items"]
    }


def test_commits_close_the_notes_they_name_and_claude_suggests_for_the_rest(client, token):
    learner = client.app.state.learner
    feedback = learner.feedback
    lan = as_user(token, "lan@example.com")
    _, lesson_id = lesson_of(client, lan, "Lan")
    client.portal.call(learner.grader.grade, lesson_id)
    admin = as_user(token, ADMIN)
    note_id = next(iter(notes_of(client, admin)))
    git = FakeGit()
    git.commit("a", f"feat: an old change\n\nGhi chú: #{note_id}")
    client.portal.call(feedback.sync_code, git)  # the first run only records the history...
    first = notes_of(client, admin)[note_id]
    assert first["status"] == "done" and first["resolvedBy"] == "a" * 40  # ...but honours names
    assert first["resolvedAt"] == "2026-12-01T01:00:00+00:00"  # on the notes' clock (UTC)
    client.patch(f"/api/admin/feedback/{note_id}", json={"status": "new"}, headers=admin)
    reopened = notes_of(client, admin)[note_id]
    assert (reopened["status"], reopened["resolvedBy"], reopened["resolvedAt"]) == ("new", "", None)

    # a new commit names the note: done, with the commit and its subject
    git.commit("b", f"fix: Emma listens better\n\nGhi chú: #{note_id} #9999")
    client.portal.call(feedback.sync_code, git)
    done = notes_of(client, admin)[note_id]
    assert (done["status"], done["resolvedBy"], done["resolvedNote"]) == (
        "done",
        "b" * 40,
        "fix: Emma listens better",
    )
    view = client.get("/api/admin/overview", headers=admin).json()["data"]
    assert view["commitBase"] == "https://github.com/owner/repo"

    # a new note like the solved one: the fix did not hold
    _, again = lesson_of(client, lan, "Lan2")
    client.portal.call(learner.grader.grade, again)
    after = notes_of(client, admin)
    assert after[note_id]["recurred"] is True
    group = next(
        g
        for g in client.get("/api/admin/overview", headers=admin).json()["data"]["groups"]
        if g["area"] == "listening"
    )
    assert group["recurred"] == 1
    new_id = max(after)

    # a commit that names nothing: Claude is asked once which open notes it may solve
    feedback.analyst.answer = {
        "matches": [
            {"note": new_id, "commit": "c" * 7, "why_vi": "Sửa đúng chỗ học viên nghe kém."},
            {"note": note_id, "commit": "c" * 7, "why_vi": "đã xong: bỏ qua"},
            {"note": 424242, "commit": "c" * 7, "why_vi": "không có"},
        ]
    }
    asked = len(feedback.analyst.calls)
    git.commit("c", "perf: slower speech for beginners")
    client.portal.call(feedback.sync_code, git)
    client.portal.call(feedback.sync_code, git)  # the same commit is never asked twice
    assert len(feedback.analyst.calls) == asked + 1
    prompt = feedback.analyst.calls[-1]
    assert "ccccccc: perf: slower speech for beginners" in prompt and f"#{new_id}" in prompt
    suggested = notes_of(client, admin)
    assert (suggested[new_id]["suggestedBy"], suggested[new_id]["status"]) == ("c" * 40, "new")
    assert suggested[new_id]["suggestedWhy"] == "Sửa đúng chỗ học viên nghe kém."
    assert suggested[note_id]["suggestedBy"] == ""  # a done note gets no suggestion

    # the admin confirms it: done, by that commit
    yes = client.post(
        f"/api/admin/feedback/{new_id}/suggestion", json={"accept": True}, headers=admin
    )
    assert yes.status_code == 200
    confirmed = notes_of(client, admin)[new_id]
    assert (confirmed["status"], confirmed["resolvedBy"], confirmed["resolvedNote"]) == (
        "done",
        "c" * 40,
        "perf: slower speech for beginners",
    )
    again_answer = client.post(
        f"/api/admin/feedback/{new_id}/suggestion", json={"accept": False}, headers=admin
    )
    assert again_answer.status_code == 422  # nothing left to answer
    lan_tries = client.post(
        f"/api/admin/feedback/{new_id}/suggestion", json={"accept": True}, headers=lan
    )
    assert lan_tries.status_code == 404


def test_a_dismissed_suggestion_leaves_the_note_open(client, token):
    learner = client.app.state.learner
    feedback = learner.feedback
    _, lesson_id = lesson_of(client, as_user(token, "lan@example.com"), "Lan")
    client.portal.call(learner.grader.grade, lesson_id)
    admin = as_user(token, ADMIN)
    note_id = next(iter(notes_of(client, admin)))
    git = FakeGit()
    git.commit("a", "chore: start")
    client.portal.call(feedback.sync_code, git)  # history recorded, nobody asked
    assert feedback.analyst.calls == []
    feedback.analyst.answer = {
        "matches": [{"note": note_id, "commit": "d" * 40, "why_vi": "Có thể."}]
    }
    git.commit("d", "fix: something")
    client.portal.call(feedback.sync_code, git)
    assert notes_of(client, admin)[note_id]["suggestedBy"] == "d" * 40
    no = client.post(
        f"/api/admin/feedback/{note_id}/suggestion", json={"accept": False}, headers=admin
    )
    assert no.status_code == 200
    left = notes_of(client, admin)[note_id]
    assert (left["status"], left["suggestedBy"], left["resolvedBy"]) == ("new", "", "")
    # Claude down: nothing stored, and the commit is asked about again next time
    feedback.analyst.fail = True
    git.commit("e", "fix: more")
    client.portal.call(feedback.sync_code, git)
    feedback.analyst.fail = False
    feedback.analyst.answer = {"matches": []}
    before = len(feedback.analyst.calls)
    client.portal.call(feedback.sync_code, git)
    assert len(feedback.analyst.calls) == before + 1


def test_a_sign_of_danger_reaches_the_admin_at_once_and_once_per_kind(client, token):
    """Emma's <alert> (llm/prompts.py SAFETY): on the admin's list during the lesson, marked as
    hers, with her neutral line and never the learner's words."""
    lan = as_user(token, "lan@example.com")
    pid = client.post("/api/profiles", json={"name": "Lan"}, headers=lan).json()["data"]["id"]
    recorder = client.app.state.learner.recorder()

    async def lesson():
        await recorder.begin(pid, None)
        recorder.alert("bullying", "Bé kể bị bạn ở trường trêu chọc.")
        recorder.alert("bullying", "again, same kind")
        recorder.alert("harm", "")
        await recorder.finish()

    client.portal.call(lesson)
    admin = as_user(token, ADMIN)
    items = client.get("/api/admin/overview", headers=admin).json()["data"]["items"]
    safety = sorted((i for i in items if i["area"] == "safety"), key=lambda i: i["textVi"])
    assert [i["textVi"] for i in safety] == [
        "[An toàn] bị bắt nạt: Bé kể bị bạn ở trường trêu chọc.",
        "[An toàn] muốn tự làm hại mình: Emma đã dừng bài.",
    ]
    assert {(i["source"], i["kind"], i["profileName"], i["quote"]) for i in safety} == {
        ("emma", "problem", "Lan", "")
    }


def test_an_admin_fixes_a_profile_at_a_level_to_try_it(client, token):
    """To try how Emma teaches at a level (2026-12-05): every skill placed at B2 at once."""
    admin = as_user(token, ADMIN)
    body = {"name": "Thử B2", "startCefr": "B2", "fixedLevel": True}
    made = client.post("/api/profiles", json=body, headers=admin)
    assert made.status_code == 201
    profile = made.json()["data"]
    assert profile["cefr"] == "B2"
    learner = client.app.state.learner
    states = client.portal.call(learner.competency.states, profile["id"])
    assert {s.secured_band for s in states.values()} == {3} and len(states) == 6
    assert all(3.0 <= s.ability < 4.0 for s in states.values())
    found = client.portal.call(learner.profiles.find_by_id, profile["id"])
    assert found.level_source == "admin"
    assert client.portal.call(learner.exams.view, found).placement_open is False


def test_a_learner_says_their_level_and_skips_the_placement_test(client, token):
    """2026-12-05: two children who spoke well were placed at A1 by a test that went wrong.
    A level said by the learner places nothing yet: the first lessons settle each skill."""
    lan = as_user(token, "lan@example.com")
    made = client.post("/api/profiles", json={"name": "Lan", "startCefr": "B1"}, headers=lan)
    assert made.status_code == 201
    profile = made.json()["data"]
    assert profile["cefr"] == "B1"
    learner = client.app.state.learner
    found = client.portal.call(learner.profiles.find_by_id, profile["id"])
    assert found.level_source == "self"
    assert client.portal.call(learner.exams.view, found).placement_open is False
    assert client.portal.call(learner.competency.states, profile["id"]) == {}  # nothing fixed
    unsure = client.post("/api/profiles", json={"name": "Minh"}, headers=lan).json()["data"]
    found = client.portal.call(learner.profiles.find_by_id, unsure["id"])
    assert client.portal.call(learner.exams.view, found).placement_open is True


def test_only_an_admin_fixes_a_starting_level(client, token):
    lan = as_user(token, "lan@example.com")
    body = {"name": "Lan", "startCefr": "B2", "fixedLevel": True}
    assert client.post("/api/profiles", json=body, headers=lan).status_code == 403
    admin = as_user(token, ADMIN)
    no_level = {"name": "X", "fixedLevel": True}
    assert client.post("/api/profiles", json=no_level, headers=admin).status_code in (400, 422)
