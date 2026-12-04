"""REST API: who may call it, what it validates and what it returns."""

from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from tutor.config import Settings
from tutor.fakes import FAKE_RATE, FakeEvaluator, FakeLlm, FakeStt, FakeTts, FakeTurnDetector
from tutor.learner.models import Lesson, LessonEnd, Mistake, Turn
from tutor.learner.tuition import add_month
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
        for i in range(1, 6):
            await lessons.append_turn(Turn("g1", 2 * i, "teacher", "And then?"))
            await lessons.append_turn(Turn("g1", 2 * i + 1, "learner", "I went home.", seconds=2))
        await lessons.finish(LessonEnd("g1", started, 300.0, "failed", 5, 10.0))

    client.portal.call(seed)
    graded = client.post("/api/lessons/g1/evaluate", headers=auth).json()["data"]
    assert graded["lesson"]["status"] == "evaluated" and graded["lesson"]["overall"] > 0
    assert graded["lesson"]["focusVi"] == ["Thì quá khứ: went, saw"]
    assert graded["report"]["ai"]["cefr"] == "A2" and graded["metrics"]["learner_turns"] == 5
    again = client.post("/api/lessons/g1/evaluate", headers=auth)
    assert again.status_code == 422
    trend = client.get(f"/api/profiles/{kiet['id']}/trend", headers=auth).json()["data"]
    assert [p["lessonId"] for p in trend] == ["g1"] and trend[0]["overall"] > 0


def test_roadmap_topics_and_missions(client, auth):
    kiet = make_profile(client, auth)
    pid = kiet["id"]
    home = client.get(f"/api/profiles/{pid}/home", headers=auth).json()["data"]
    ideas = home["suggestions"]
    # the day's three missions: a short drill, the next station of the roadmap, a review
    assert len(ideas) == 3 and ideas[0]["skillTitleVi"] == "Giới thiệu bản thân"
    assert [(i["slot"], i["kind"], i["xp"]) for i in ideas] == [
        (0, "drill", 40),
        (1, "standard", 70),
        (2, "standard", 70),
    ]
    assert ideas[0]["type"] == "shadowing" and ideas[0]["targetSkill"] == "pronunciation"
    # the home page's XP book and charts: empty for a learner who has not played yet
    assert (home["ledger"], home["ledgerMore"], home["dayXp"], home["dayXpCap"]) == (
        [],
        False,
        0,
        400,
    )
    assert len(home["progress"]) == 14 and home["progress"][-1]["level"] is None
    assert (ideas[0]["tries"], ideas[0]["canRetry"]) == (0, False)
    today = datetime.now().astimezone().date().isoformat()  # the app's own day: local
    assert {i["dueOn"] for i in ideas} == {today} and ideas[0]["band"] is None
    road = client.get(f"/api/profiles/{pid}/roadmap", headers=auth).json()["data"]
    assert road["current"] == "A1" and [lv["state"] for lv in road["levels"]] == [
        "open",
        "locked",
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
    left = client.get(f"/api/profiles/{pid}/home", headers=auth).json()["data"]["suggestions"]
    assert [i["slot"] for i in left] == [1, 2]  # a skipped mission of the day is not replaced
    assert client.get("/api/profiles/ghost/roadmap", headers=auth).status_code == 404


def test_game_badges_and_checkin(client, auth):
    kiet = make_profile(client, auth)
    pid = kiet["id"]
    game = client.get(f"/api/profiles/{pid}/game", headers=auth).json()["data"]
    assert game["summary"] == {
        "level": 1,
        "xp": 0,
        "xpNeeded": 440,
        "realm": "A1",
        "floors": 10,
        "bar": 0,
        "barNeeded": 4400,
        "full": False,
        "reserve": 0,
        "streak": 0,
        "bestStreak": 0,
        "totalXp": 0,
    }
    assert game["quest"] == {
        "days": [0, 5],
        "missions": [0, 10],
        "minutes": [0, 20],
        "done": False,
        "reward": 200,
        "commitDays": 5,
    }
    assert game["ledger"] == [] and all(b["earnedAt"] is None for b in game["badges"])
    assert any(b["id"] == "realm_A2" for b in game["badges"])
    done = client.post(f"/api/profiles/{pid}/checkin", headers=auth).json()["data"]
    assert done["changes"] == [] and done["game"]["level"] == 1
    home = client.get(f"/api/profiles/{pid}/home", headers=auth).json()["data"]
    assert home["game"]["xpNeeded"] == 440 and home["quest"]["days"] == [0, 5]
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
    assert res["scored"] is True and res["howTo"][-1] == "Để đạt: Chơi đủ 6 vòng và đạt từ 65 điểm."
    assert {"text": "Đạt nhiệm vụ", "delta": "+40"} in res["xp"]
    assert {"text": "Bỏ dở giữa chừng (chỉ lần đầu)", "delta": "−20"} in res["xp"]
    assert "rồng không bao giờ nhỏ lại" in res["note"] and "250" in res["note"]
    story = client.get(f"/api/profiles/{pid}/rules?type=listen_story", headers=auth).json()["data"]
    assert {"text": "Đạt nhưng có mở khung chat", "delta": "+35"} in story["xp"]
    free = client.get(f"/api/profiles/{pid}/rules?type=free", headers=auth).json()["data"]
    assert free["scored"] is False and [r["delta"] for r in free["xp"]] == ["+1", "0"]
    road = client.get(f"/api/profiles/{pid}/roadmap", headers=auth).json()["data"]
    assert "vocab_guess" in road["levels"][0]["skills"][1]["missionTypes"]
    assert client.get(f"/api/profiles/{pid}/rules?type=DROP", headers=auth).status_code == 422


def test_exams_are_listed_opened_and_explained(client, auth):
    kiet = make_profile(client, auth)
    pid = kiet["id"]
    home = client.get(f"/api/profiles/{pid}/home", headers=auth).json()["data"]
    way = home["exams"]["breakthrough"]
    assert home["exams"]["placement"] is True and (way["toBand"], way["open"]) == ("A2", False)
    assert not way["xpFull"] and not way["skillsReady"] and len(way["skills"]) == 6
    assert client.get(f"/api/profiles/{pid}/exams", headers=auth).json()["data"] == home["exams"]
    made = client.post(f"/api/profiles/{pid}/exams", json={}, headers=auth)
    assert made.status_code == 201
    exam = made.json()["data"]
    assert (exam["kind"], exam["xp"], exam["source"]) == ("placement", 100, "exam")
    rules = client.get(f"/api/profiles/{pid}/rules?mission={exam['id']}", headers=auth).json()
    assert rules["data"]["exam"] is True and rules["data"]["scored"] is False
    assert [r["delta"] for r in rules["data"]["xp"]] == ["+100", "−50"]
    assert "khung chat đóng" in " ".join(rules["data"]["howTo"])
    # the bar is not full yet, and a made-up kind is refused
    early = client.post(f"/api/profiles/{pid}/exams", json={"kind": "breakthrough"}, headers=auth)
    assert early.status_code == 422
    bogus = client.post(f"/api/profiles/{pid}/exams", json={"kind": "luck"}, headers=auth)
    assert bogus.status_code == 422
    other = make_profile(client, auth, name="Lan")
    theirs = client.get(f"/api/profiles/{other['id']}/rules?mission={exam['id']}", headers=auth)
    assert theirs.status_code == 404
    opened = client.post(f"/api/profiles/{pid}/checkin", headers=auth).json()["data"]
    assert opened["declining"] == []


def test_wallet_course_quote_start_extend_and_abandon(client, auth):
    kiet = make_profile(client, auth)
    pid = kiet["id"]
    wallet = client.get(f"/api/profiles/{pid}/wallet", headers=auth).json()["data"]
    assert wallet["balance"] == 20000 and wallet["creditVnd"] == 1000
    assert [e["kind"] for e in wallet["events"]] == ["grant"] and wallet["more"] is False
    home = client.get(f"/api/profiles/{pid}/home", headers=auth).json()["data"]
    assert home["balance"] == 20000 and home["course"] is None
    q = client.get(f"/api/profiles/{pid}/course/quote?goal=B1&months=4&days=5", headers=auth)
    quote = q.json()["data"]
    assert (quote["monthly"], quote["tuition"], quote["enough"]) == (1500, 6000, True)
    bad = client.get(f"/api/profiles/{pid}/course/quote?goal=A1&months=4", headers=auth)
    assert bad.status_code == 422
    made = client.post(
        f"/api/profiles/{pid}/course",
        json={"goalCefr": "B1", "months": 4, "daysPerWeek": 5},
        headers=auth,
    )
    assert made.status_code == 201
    course = made.json()["data"]
    assert (course["tuition"], course["fundLeft"], course["status"]) == (6000, 6000, "active")
    assert course["examOpen"] is False and course["canExtend"] is True
    again = client.post(
        f"/api/profiles/{pid}/course", json={"goalCefr": "A2", "months": 1}, headers=auth
    )
    assert again.status_code == 422  # one course at a time
    locked = client.patch(f"/api/profiles/{pid}", json={"goalCefr": "C1"}, headers=auth)
    assert locked.status_code == 422  # the course sets the goal
    profile = client.get(f"/api/profiles/{pid}/home", headers=auth).json()["data"]["profile"]
    assert (profile["goalCefr"], profile["goalMonths"]) == ("B1", 4)
    assert (
        client.get(f"/api/profiles/{pid}/wallet", headers=auth).json()["data"]["balance"] == 14000
    )
    course_url = f"/api/profiles/{pid}/course"
    before = client.get(course_url, headers=auth).json()["data"]["current"]
    # the dates follow from the day the test runs (they were fixed ones until that day passed)
    ends = date.fromisoformat(before["endsOn"])
    latest = add_month(ends)
    assert before["extendFee"] == 600 and before["extendUntilMax"] == latest.isoformat()
    soon = (ends + timedelta(days=2)).isoformat()
    both = client.post(f"{course_url}/extend", json={"days": 3, "until": soon}, headers=auth)
    assert both.status_code == 422  # one or the other
    past = (latest + timedelta(days=1)).isoformat()
    too_far = client.post(f"{course_url}/extend", json={"until": past}, headers=auth)
    assert too_far.status_code == 422  # more than a month past the end
    longer = client.post(f"{course_url}/extend", json={"days": 10}, headers=auth).json()["data"]
    ten_on = (date.fromisoformat(before["endsOn"]) + timedelta(days=10)).isoformat()
    assert longer["extraDays"] == 10 and longer["endsOn"] == ten_on
    assert longer["fundLeft"] == 5400 and longer["canExtend"] is False
    again = client.post(f"{course_url}/extend", json={"days": 1}, headers=auth)
    assert again.status_code == 422  # once
    assert client.post(f"/api/profiles/{pid}/course/exam", headers=auth).status_code == 422
    gave_up = client.post(f"/api/profiles/{pid}/course/abandon", headers=auth).json()["data"]
    assert gave_up["status"] == "abandoned" and gave_up["statement"]["refund"] == 0
    assert "bỏ cuộc" in gave_up["statement"]["reasonVi"]
    after = client.get(f"/api/profiles/{pid}/course", headers=auth).json()["data"]
    assert after["current"] is None and after["history"][0]["id"] == course["id"]
    poor = client.post(
        f"/api/profiles/{pid}/course", json={"goalCefr": "C1", "months": 12}, headers=auth
    )
    assert poor.status_code == 422  # 26 400 credit: more than the wallet holds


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
    assert empty == {"mistakes": [], "words": [], "mistakesTotal": 0, "wordsTotal": 0}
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
    assert book["words"] == [{"en": "pillow", "vi": "cái gối", "count": 1, "ipa": "ˈpɪloʊ"}]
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


def test_competency_is_its_own_resource_and_part_of_home(client, auth):
    kiet = make_profile(client, auth)
    body = client.get(f"/api/profiles/{kiet['id']}/competency", headers=auth).json()
    assert body["success"] is True
    data = body["data"]
    assert [s["skill"] for s in data["skills"]] == [
        "listening",
        "fluency",
        "grammar",
        "pronunciation",
        "vocabulary",
        "interaction",
    ]
    assert data["overall"] is None and data["band"] is None
    first = data["skills"][0]
    assert first == {
        "skill": "listening",
        "points": 0,
        "band": "A1",
        "measured": False,
        "declining": False,
        "atGate": False,
        "lost": 0,
        "lastEvidenceOn": None,
    }
    home = client.get(f"/api/profiles/{kiet['id']}/home", headers=auth).json()["data"]
    assert home["competency"] == data
    assert client.get("/api/profiles/nobody/competency", headers=auth).status_code == 404


def test_lists_come_in_pages(client, auth):
    kiet = make_profile(client, auth)
    pid = kiet["id"]
    lessons = client.app.state.learner.lessons

    async def seed():
        started = "2026-12-01T10:00:00+00:00"
        await lessons.create(Lesson(id="p1", profile_id=pid, started_at=started))
        for i in range(5):
            await lessons.append_mistake(
                Mistake("p1", pid, "grammar", f"I went {i}", started, "I go", "vì")
            )

    client.portal.call(seed)
    first = client.get(f"/api/profiles/{pid}/notebook?limit=2", headers=auth).json()["data"]
    assert len(first["mistakes"]) == 2 and first["mistakesTotal"] == 5
    more = client.get(f"/api/profiles/{pid}/notebook?limit=4", headers=auth).json()["data"]
    assert [m["better"] for m in more["mistakes"]][:2] == [m["better"] for m in first["mistakes"]]
    assert client.get(f"/api/profiles/{pid}/notebook?limit=0", headers=auth).status_code == 422
    game = client.get(f"/api/profiles/{pid}/game?limit=5&offset=5", headers=auth)
    assert game.status_code == 200 and game.json()["data"]["ledger"] == []
    assert client.get(f"/api/profiles/{pid}/game?offset=-1", headers=auth).status_code == 422


def test_a_word_is_read_aloud_with_the_english_voice(client, auth):
    res = client.get("/api/speak?text=I went to the market.", headers=auth)
    assert res.status_code == 200 and res.headers["content-type"] == "audio/wav"
    assert res.content[:4] == b"RIFF" and len(res.content) > 1000
    assert client.get("/api/speak?text=hi", headers={}).status_code == 403
    for bad in ("", "<script>", "x" * 201, "123"):
        assert client.get("/api/speak", params={"text": bad}, headers=auth).status_code == 422


def test_the_real_ai_cost_per_lesson_is_reported(client, auth):
    data = client.get("/api/stats/ai-cost?days=7", headers=auth).json()["data"]
    assert data == {
        "days": 7,
        "lessons": 0,
        "costUsd": 0.0,
        "perLessonUsd": 0.0,
        "perLessonCredit": 0.0,
        "aiFeeCredit": 10,
    }
    assert client.get("/api/stats/ai-cost?days=0", headers=auth).status_code == 422


class FakeVerifier:
    """Stands in for Cloudflare's key check: the token is the email."""

    async def email(self, token):
        if not token.endswith("@example.com"):
            raise ValueError("bad token")
        return token


def as_user(auth, email):
    return {**auth, "cf-ray": "1", "cf-access-jwt-assertion": email}


def test_each_cloudflare_account_sees_only_its_own_profiles(client, auth):
    client.app.state.verifier = FakeVerifier()
    mine = make_profile(client, auth, name="Owner")  # made on the Mac: the owner's
    lan = as_user(auth, "lan@example.com")
    made = client.post("/api/profiles", json={"name": "Lan"}, headers=lan)
    assert made.status_code == 201
    lan_id = made.json()["data"]["id"]
    seen = client.get("/api/profiles", headers=lan).json()["data"]
    assert [p["name"] for p in seen] == ["Lan"]
    assert client.get(f"/api/profiles/{mine['id']}/home", headers=lan).status_code == 404
    me = client.get("/api/me", headers=lan).json()["data"]
    assert me == {
        "email": "lan@example.com",
        "local": False,
        "logoutUrl": "/cdn-cgi/access/logout",
        "isAdmin": False,
    }
    local = client.get("/api/me", headers=auth).json()["data"]
    assert local["local"] is True and local["logoutUrl"] is None
    assert {p["name"] for p in client.get("/api/profiles", headers=auth).json()["data"]} == {
        "Owner",
        "Lan",
    }  # this Mac, with no owner email set, sees every profile
    other = as_user(auth, "minh@example.com")
    assert client.get(f"/api/profiles/{lan_id}/home", headers=other).status_code == 404
    assert client.get("/api/stats/ai-cost", headers=other).status_code == 404
    assert client.get("/api/profiles", headers=as_user(auth, "forged")).status_code == 403
    no_login = {**auth, "cf-ray": "1"}
    assert client.get("/api/profiles", headers=no_login).status_code == 403


def test_an_admin_reads_any_profile_to_help_but_changes_nothing(client, auth):
    """Support view: an admin opens a learner's pages; lessons, missions, settings and money
    stay with the learner's own account."""
    client.app.state.verifier = FakeVerifier()
    client.app.state.settings = client.app.state.settings.model_copy(
        update={"admin_emails": ("boss@example.com",)}
    )
    lan = as_user(auth, "lan@example.com")
    boss = as_user(auth, "boss@example.com")
    lan_id = client.post("/api/profiles", json={"name": "Lan"}, headers=lan).json()["data"]["id"]

    for path in ("home", "lessons", "game", "wallet", "notebook", "roadmap", "competency"):
        answer = client.get(f"/api/profiles/{lan_id}/{path}", headers=boss)
        assert answer.status_code == 200, path
    assert (
        client.get(f"/api/profiles/{lan_id}/home", headers=boss).json()["data"]["profile"]["name"]
        == "Lan"
    )
    # not on the admin's own list: it is only looked at, never taken over
    assert client.get("/api/profiles", headers=boss).json()["data"] == []
    # every change answers as if the profile did not exist
    assert client.post(f"/api/profiles/{lan_id}/checkin", headers=boss).status_code == 404
    assert (
        client.patch(f"/api/profiles/{lan_id}", json={"name": "Hacked"}, headers=boss).status_code
        == 404
    )
    assert client.delete(f"/api/profiles/{lan_id}", headers=boss).status_code == 404
    assert (
        client.get(f"/api/profiles/{lan_id}/home", headers=lan).json()["data"]["profile"]["name"]
        == "Lan"
    )
    # someone who is not an admin still sees nothing of it
    other = as_user(auth, "minh@example.com")
    assert client.get(f"/api/profiles/{lan_id}/home", headers=other).status_code == 404
    # the admin page lists the learner with what support needs to find them
    card = next(
        c
        for c in client.get("/api/admin/overview", headers=boss).json()["data"]["learners"]
        if c["profileId"] == lan_id
    )
    assert (card["account"], card["kind"], card["totalLessons"], card["lastLessonAt"]) == (
        "lan@example.com",
        "adult",
        0,
        None,
    )
