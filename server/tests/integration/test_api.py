"""REST API: who may call it, what it validates and what it returns."""

import pytest
from fastapi.testclient import TestClient

from tutor.config import Settings
from tutor.fakes import FAKE_RATE, FakeEvaluator, FakeLlm, FakeStt, FakeTts, FakeTurnDetector
from tutor.learner.models import Lesson, LessonEnd, Mistake, Turn
from tutor.main import create_app
from tutor.session.orchestrator import Engines
from tutor.tts.router import TtsRouter


def fake_grader(_settings: Settings) -> FakeEvaluator:
    return FakeEvaluator()


@pytest.fixture
def client():
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None, journal_dir=None, debug_audio_dir=None, db_path=None
    )

    def factory(_s):
        return Engines(
            FakeStt(), FakeTurnDetector(), TtsRouter(FakeTts(), FakeTts(), FAKE_RATE), FakeLlm
        )

    with TestClient(
        create_app(settings, factory, web_dist=None, evaluator_factory=fake_grader),
        base_url="http://localhost",
    ) as c:
        yield c


@pytest.fixture
def auth(client):
    return {"x-tutor-token": client.get("/token").json()["token"]}


def make_profile(client, auth, **body):
    res = client.post("/api/profiles", json={"name": "Kiet", **body}, headers=auth)
    assert res.status_code == 201
    return res.json()["data"]


def test_the_api_refuses_callers_without_the_token_or_from_another_host(client, auth):
    assert client.get("/api/profiles").status_code == 403
    assert client.get("/api/profiles", headers={"x-tutor-token": "wrong"}).status_code == 403
    evil = {**auth, "host": "evil.example:8787"}
    res = client.get("/api/profiles", headers=evil)
    assert res.status_code == 403
    assert res.json() == {
        "success": False,
        "data": None,
        "error": {"code": "forbidden", "messageVi": res.json()["error"]["messageVi"]},
        "meta": None,
    }


def test_profile_crud_with_the_envelope(client, auth):
    assert client.get("/api/profiles", headers=auth).json() == {
        "success": True,
        "data": [],
        "error": None,
        "meta": {"total": 0},
    }
    kiet = make_profile(client, auth, occupation=" software engineer ", dailyGoalMin=15)
    assert kiet["name"] == "Kiet" and kiet["kind"] == "adult" and kiet["dailyGoalMin"] == 15
    assert kiet["occupation"] == "software engineer" and kiet["cefr"] is None
    patched = client.patch(
        f"/api/profiles/{kiet['id']}", json={"name": "Kiệt", "kind": "child"}, headers=auth
    ).json()["data"]
    assert (patched["name"], patched["kind"], patched["dailyGoalMin"]) == ("Kiệt", "child", 15)
    assert len(client.get("/api/profiles", headers=auth).json()["data"]) == 1
    assert client.delete(f"/api/profiles/{kiet['id']}", headers=auth).json()["success"] is True
    assert client.delete(f"/api/profiles/{kiet['id']}", headers=auth).status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"name": "   "},
        {"name": "x" * 41},
        {"name": "Kiet", "kind": "robot"},
        {"name": "Kiet", "dailyGoalMin": 500},
        {"name": "Kiet", "interests": "y" * 201},
        {},
    ],
)
def test_bad_profiles_are_rejected_with_a_vietnamese_message(client, auth, body):
    res = client.post("/api/profiles", json=body, headers=auth)
    assert res.status_code == 422
    error = res.json()["error"]
    assert error["code"] == "validation_failed" and "hợp lệ" in error["messageVi"]


def test_unknown_things_are_404_and_odd_ids_are_rejected(client, auth):
    assert client.get("/api/profiles/ghost/home", headers=auth).status_code == 404
    assert client.get("/api/lessons/ghost", headers=auth).status_code == 404
    assert client.get("/api/profiles/ghost/lessons", headers=auth).status_code == 404
    assert client.get("/api/lessons/a%20b", headers=auth).status_code == 422
    assert client.patch("/api/profiles/ghost", json={"name": "A"}, headers=auth).status_code == 404


def test_home_history_and_lesson_detail(client, auth):
    kiet = make_profile(client, auth)
    lessons = client.app.state.learner.lessons

    async def seed():
        for i in range(1, 4):
            started = f"2026-12-0{i}T10:00:00+00:00"
            await lessons.create(Lesson(id=f"l{i}", profile_id=kiet["id"], started_at=started))
            await lessons.finish(LessonEnd(f"l{i}", started, 300.0, "recorded", 5, 80.0, "Recap."))
        await lessons.append_turn(Turn("l3", 1, "teacher", "Hi Kiet!"))
        await lessons.append_turn(Turn("l3", 2, "learner", "Xin chào", lang="vi"))
        await lessons.append_mistake(
            Mistake("l3", kiet["id"], "grammar", "I went.", "t", "I go", "vì")
        )

    client.portal.call(seed)
    home = client.get(f"/api/profiles/{kiet['id']}/home", headers=auth).json()["data"]
    assert home["totalLessons"] == 3 and home["profile"]["id"] == kiet["id"]
    assert [x["id"] for x in home["recentLessons"]] == ["l3", "l2", "l1"]

    page = client.get(f"/api/profiles/{kiet['id']}/lessons?page=2&limit=2", headers=auth).json()
    assert [x["id"] for x in page["data"]] == ["l1"]
    assert page["meta"] == {"total": 3, "page": 2, "limit": 2}
    too_many = client.get(f"/api/profiles/{kiet['id']}/lessons?limit=500", headers=auth)
    assert too_many.status_code == 422

    detail = client.get("/api/lessons/l3", headers=auth).json()["data"]
    assert detail["lesson"]["durationS"] == 300.0 and detail["lesson"]["learnerTurns"] == 5
    assert [(t["who"], t["lang"]) for t in detail["turns"]] == [
        ("teacher", "en"),
        ("learner", "vi"),
    ]
    assert detail["mistakes"] == [
        {"kind": "grammar", "said": "I go", "better": "I went.", "whyVi": "vì"}
    ]


def test_a_token_with_odd_characters_is_just_wrong(client):
    res = client.get("/api/profiles", headers={"x-tutor-token": "café".encode("latin-1")})
    assert res.status_code == 403


def test_a_failed_lesson_can_be_graded_again_and_shows_in_the_trend(client, auth):
    kiet = make_profile(client, auth)
    lessons = client.app.state.learner.lessons

    async def seed():
        started = "2026-12-01T10:00:00+00:00"
        await lessons.create(Lesson(id="g1", profile_id=kiet["id"], started_at=started))
        for i in range(1, 5):
            await lessons.append_turn(Turn("g1", 2 * i, "teacher", "And then?"))
            await lessons.append_turn(Turn("g1", 2 * i + 1, "learner", "I went home.", seconds=2))
        await lessons.finish(LessonEnd("g1", started, 300.0, "failed", 4, 8.0))

    client.portal.call(seed)
    graded = client.post("/api/lessons/g1/evaluate", headers=auth).json()["data"]
    assert graded["lesson"]["status"] == "evaluated" and graded["lesson"]["overall"] > 0
    assert graded["lesson"]["focusVi"] == ["Thì quá khứ: went, saw"]
    assert graded["report"]["ai"]["cefr"] == "A2" and graded["metrics"]["learner_turns"] == 4
    again = client.post("/api/lessons/g1/evaluate", headers=auth)
    assert again.status_code == 422
    trend = client.get(f"/api/profiles/{kiet['id']}/trend", headers=auth).json()["data"]
    assert [p["lessonId"] for p in trend] == ["g1"] and trend[0]["overall"] > 0


def test_roadmap_topics_and_missions(client, auth):
    kiet = make_profile(client, auth)
    pid = kiet["id"]
    home = client.get(f"/api/profiles/{pid}/home", headers=auth).json()["data"]
    ideas = home["suggestions"]
    assert len(ideas) == 3 and ideas[0]["skillTitleVi"] == "Giới thiệu bản thân"
    assert {i["type"] for i in ideas} == {"free_talk", "role_play", "listen_story"}
    road = client.get(f"/api/profiles/{pid}/roadmap", headers=auth).json()["data"]
    assert road["current"] == "A1" and [lv["state"] for lv in road["levels"]] == [
        "open",
        "locked",
        "locked",
        "locked",
    ]
    assert len(road["levels"][0]["skills"]) == 8
    made = client.post(
        f"/api/profiles/{pid}/missions", json={"skillId": "a1.speak.daily"}, headers=auth
    )
    assert made.status_code == 201 and made.json()["data"]["titleVi"] == "Kể một ngày của mình"
    bad = client.post(f"/api/profiles/{pid}/missions", json={"skillId": "x.y"}, headers=auth)
    assert bad.status_code == 404
    skip = client.post(f"/api/profiles/{pid}/missions/{ideas[0]['id']}/skip", headers=auth)
    assert skip.json()["success"] is True
    again = client.post(f"/api/profiles/{pid}/missions/{ideas[0]['id']}/skip", headers=auth)
    assert again.status_code == 422
    assert client.get("/api/profiles/ghost/roadmap", headers=auth).status_code == 404


def test_game_badges_and_checkin(client, auth):
    kiet = make_profile(client, auth)
    pid = kiet["id"]
    game = client.get(f"/api/profiles/{pid}/game", headers=auth).json()["data"]
    assert game["summary"] == {"level": 1, "xp": 0, "xpNeeded": 100, "streak": 0, "bestStreak": 0}
    assert game["ledger"] == [] and all(b["earnedAt"] is None for b in game["badges"])
    assert any(b["id"] == "level_2" for b in game["badges"])
    done = client.post(f"/api/profiles/{pid}/checkin", headers=auth).json()["data"]
    assert done["changes"] == [] and done["game"]["level"] == 1
    home = client.get(f"/api/profiles/{pid}/home", headers=auth).json()["data"]
    assert home["game"]["xpNeeded"] == 100
    assert home["triangle"] is None and len(home["activity"]) == 7 and home["weekXp"] == 0
    assert home["roadmap"] == {"level": "A1", "mastered": 0, "total": 8}
    assert client.get(f"/api/profiles/{pid}/game?limit=99", headers=auth).status_code == 422
    assert client.post("/api/profiles/ghost/checkin", headers=auth).status_code == 404


def test_settings_export_and_delete_wipe_everything(client, auth):
    kiet = make_profile(client, auth, keepAudio=True)
    pid = kiet["id"]
    assert kiet["keepAudio"] is True
    off = client.patch(f"/api/profiles/{pid}", json={"keepAudio": False}, headers=auth).json()
    assert off["data"]["keepAudio"] is False
    lessons = client.app.state.learner.lessons

    async def seed():
        started = "2026-12-01T10:00:00+00:00"
        await lessons.create(Lesson(id="x1", profile_id=pid, started_at=started))
        await lessons.append_turn(Turn("x1", 1, "learner", "Hello <b>there</b>"))
        await lessons.finish(LessonEnd("x1", started, 60.0, "skipped", 1, 2.0))
        await lessons.add_fact(pid, "x1", "Has a cat.", started)

    client.portal.call(seed)
    res = client.get(f"/api/profiles/{pid}/export", headers=auth)
    assert res.status_code == 200 and "attachment" in res.headers["content-disposition"]
    data = res.json()
    assert data["version"] == 1 and data["profile"]["name"] == "Kiet"
    assert data["lessons"][0]["turns"][0]["text"] == "Hello <b>there</b>"
    assert data["facts"] == ["Has a cat."] and data["game"]["state"]["level"] == 1
    assert client.delete(f"/api/profiles/{pid}", headers=auth).json()["success"] is True

    async def left():
        return await client.app.state.learner.lessons.find_by_id("x1")

    assert client.portal.call(left) is None
    assert client.get(f"/api/profiles/{pid}/export", headers=auth).status_code == 404


def test_rules_before_a_challenge(client, auth):
    kiet = make_profile(client, auth)
    pid = kiet["id"]
    res = client.get(f"/api/profiles/{pid}/rules?type=vocab_guess", headers=auth).json()["data"]
    assert res["scored"] is True and len(res["howTo"]) == 3
    assert {"text": "Điểm thử thách", "delta": "+điểm÷4"} in res["xp"]
    assert "tụt cấp" in res["note"]
    road = client.get(f"/api/profiles/{pid}/roadmap", headers=auth).json()["data"]
    assert "vocab_guess" in road["levels"][0]["skills"][1]["missionTypes"]
    assert client.get(f"/api/profiles/{pid}/rules?type=DROP", headers=auth).status_code == 422


def test_a_goal_is_set_changed_and_shown_on_home(client, auth):
    kiet = make_profile(client, auth, goalCefr="B1", goalMonths=3)
    pid = kiet["id"]
    assert (kiet["goalCefr"], kiet["goalMonths"]) == ("B1", 3)
    goal = client.get(f"/api/profiles/{pid}/home", headers=auth).json()["data"]["goal"]
    assert goal["target"] == "B1" and goal["skillsTotal"] == 12 and goal["weeksLeft"] == 13
    changed = client.patch(f"/api/profiles/{pid}", json={"goalCefr": "B2"}, headers=auth).json()
    assert changed["data"]["goalCefr"] == "B2"
    goal = client.get(f"/api/profiles/{pid}/home", headers=auth).json()["data"]["goal"]
    assert goal["skillsTotal"] == 18
    plain = make_profile(client, auth, name="Lan")
    assert (
        client.get(f"/api/profiles/{plain['id']}/home", headers=auth).json()["data"]["goal"] is None
    )
    bad = client.post("/api/profiles", json={"name": "X", "goalCefr": "Z9"}, headers=auth)
    assert bad.status_code == 422


def test_notebook_review_lessons_and_undoing_a_skip(client, auth):
    kiet = make_profile(client, auth)
    pid = kiet["id"]
    lessons = client.app.state.learner.lessons
    empty = client.get(f"/api/profiles/{pid}/notebook", headers=auth).json()["data"]
    assert empty == {"mistakes": [], "words": []}
    nothing = client.post(f"/api/profiles/{pid}/missions", json={"review": "words"}, headers=auth)
    assert nothing.status_code == 422

    async def seed():
        from tutor.learner.models import Evaluation

        started = "2026-12-01T10:00:00+00:00"
        await lessons.create(Lesson(id="n1", profile_id=pid, started_at=started))
        await lessons.finish(LessonEnd("n1", started, 300.0, "recorded", 5, 60.0))
        for said in ("I go", "I go yesterday"):
            await lessons.append_mistake(
                Mistake("n1", pid, "grammar", "I went", started, said, "vì")
            )
        report = {"ai": {"new_words": [{"en": "pillow", "vi": "cái gối"}]}}
        await lessons.save_evaluation(Evaluation("n1", "evaluated", {}, report, 60, 60, 60))

    client.portal.call(seed)
    book = client.get(f"/api/profiles/{pid}/notebook", headers=auth).json()["data"]
    assert book["words"] == [{"en": "pillow", "vi": "cái gối", "count": 1}]
    assert book["mistakes"][0]["better"] == "I went" and book["mistakes"][0]["count"] == 2
    game = client.post(f"/api/profiles/{pid}/missions", json={"review": "words"}, headers=auth)
    assert (
        game.json()["data"]["type"] == "vocab_guess"
        and game.json()["data"]["titleVi"] == "Ôn từ mới"
    )
    drill = client.post(f"/api/profiles/{pid}/missions", json={"review": "mistakes"}, headers=auth)
    assert drill.json()["data"]["type"] == "quick_fire"
    assert client.post(f"/api/profiles/{pid}/missions", json={}, headers=auth).status_code == 422
    mid = game.json()["data"]["id"]
    client.post(f"/api/profiles/{pid}/missions/{mid}/skip", headers=auth)
    assert client.post(f"/api/profiles/{pid}/missions/{mid}/restore", headers=auth).json()[
        "success"
    ]
    again = client.post(f"/api/profiles/{pid}/missions/{mid}/skip", headers=auth)
    assert again.status_code == 200  # suggested again, so it can be skipped again
