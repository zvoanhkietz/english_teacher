import { describe, expect, it, vi } from "vitest";
import type { Home, LessonDetail, Mission, Quest } from "../../src/api/schemas";
import { gameSchema, homeSchema, lessonDetailSchema, missionSchema } from "../../src/api/schemas";
import { homeView, renderHome } from "../../src/pages/home";
import { lessonDetailView, renderLessonDetail } from "../../src/pages/lesson-detail";
import { effortBody, effortView, questView, todaySection, todayView } from "../../src/ui/effort";
import { missionResultView } from "../../src/ui/mission-result";

const mission = (patch: Partial<Mission> = {}): Mission => ({
  id: "m1",
  type: "free_talk",
  skillId: "a2.speak.past_events",
  skillTitleVi: "Kể chuyện đã qua",
  titleEn: "Last weekend",
  titleVi: "Cuối tuần vừa rồi",
  whyVi: "Trạm tiếp theo trên lộ trình",
  source: "roadmap",
  status: "suggested",
  kind: "standard",
  xp: 70,
  band: null,
  dueOn: "2026-12-02",
  slot: 1,
  targetSkill: "",
  ...patch,
});
const drill = mission({ id: "m0", type: "shadowing", kind: "drill", xp: 40, slot: 0 });
const review = mission({ id: "m2", type: "quick_fire", kind: "drill", xp: 40, slot: 2 });
const quest: Quest = {
  days: [2, 5],
  missions: [10, 10],
  minutes: [26, 20],
  done: false,
  reward: 200,
  commitDays: 5,
};
const game = {
  level: 6,
  xp: 120,
  xpNeeded: 260,
  realm: "A2",
  floors: 10,
  bar: 700,
  barNeeded: 6600,
  full: false,
  streak: 2,
  bestStreak: 9,
  totalXp: 1090,
};

describe("the day's three missions", () => {
  it("shows each mission with what it pays and whether it was done", () => {
    const vm = todayView([review, mission({ status: "done" }), drill]);
    // in the order of the day: drill, roadmap station, review
    expect(vm.cards.map((c) => [c.id, c.kind, c.xpText, c.stateText, c.canStart])).toEqual([
      ["m0", "Nói theo", "+40 XP", "Chưa làm", true],
      ["m1", "Trò chuyện", "+70 XP", "Đã đạt", false],
      ["m2", "Phản xạ nhanh", "+40 XP", "Chưa làm", true],
    ]);
    expect([vm.doneText, vm.bonusText, vm.bonusEarned]).toEqual([
      "1/3 nhiệm vụ",
      "Đủ cả ba: +30 XP",
      false,
    ]);
  });

  it("a failed or finished mission can not be started again, a waiting one can", () => {
    const on = { onStartTopic: vi.fn(), onSkipTopic: vi.fn() };
    const failed = mission({ status: "failed" });
    const grading = mission({ id: "m2", status: "active", slot: 2 });
    const root = todaySection(todayView([drill, failed, grading]), on);
    expect(root.querySelector("h2")?.textContent).toBe("Hôm nay");
    expect(root.querySelectorAll("[data-testid=topic-start]")).toHaveLength(1);
    const card = root.querySelector("[data-topic=m1]") as HTMLElement;
    expect(card.textContent).toContain("Chưa đạt");
    expect(card.querySelector("button")).toBeNull(); // neither start nor skip
    expect(root.querySelector("[data-topic=m2]")?.textContent).toContain("Đang chấm");
    const open = root.querySelector("[data-topic=m0]") as HTMLElement;
    (open.querySelector("[data-testid=topic-start]") as HTMLButtonElement).click();
    (open.querySelector(".topic-skip") as HTMLButtonElement).click();
    expect(on.onStartTopic).toHaveBeenCalledWith("m0");
    expect(on.onSkipTopic).toHaveBeenCalledWith("m0");
  });

  it("the bonus for all three is earned only when all three are passed", () => {
    const all = todayView([drill, mission(), review].map((m) => ({ ...m, status: "done" })));
    expect([all.bonusEarned, all.bonusText]).toEqual([true, "Đủ cả ba: +30 XP đã nhận"]);
    const root = todaySection(all, { onStartTopic: vi.fn(), onSkipTopic: vi.fn() });
    expect(root.querySelector("[data-testid=daily-bonus]")?.className).toContain("earned");
    expect(root.querySelector("button")).toBeNull();
    // one was skipped: it is not replaced, so the set can not be completed today
    const two = todayView([drill, mission({ status: "done" }), { ...review, status: "skipped" }]);
    expect(two.cards).toHaveLength(2);
    expect(two.bonusEarned).toBe(false);
    expect(two.bonusText).toContain("không có thưởng đủ bộ");
  });
});

describe("effort level and the week's quest", () => {
  it("counts days, missions and minutes against what the week asks", () => {
    const vm = questView(quest);
    expect(vm.rows.map((r) => [r.key, r.text, r.percent, r.done])).toEqual([
      ["days", "2/5", 40, false],
      ["missions", "10/10", 100, true],
      ["minutes", "20/20", 100, true], // never shown as more than asked
    ]);
    expect([vm.rewardText, vm.done]).toEqual(["+200 XP", false]);
    expect(vm.statusText).toContain("Cam kết 5 ngày mỗi tuần");
    const done = questView({ ...quest, days: [5, 5], done: true });
    expect(done.statusText).toBe("Đã xong nhiệm vụ tuần");
  });

  it("names the level an effort level, with the bar and the lifetime total", () => {
    const vm = effortView(game, quest);
    expect([vm.bar.title, vm.bar.xpText, vm.bar.percent]).toEqual([
      "Fledgling · Lv 6/10",
      "700/6600 XP",
      11,
    ]);
    expect(vm.totalText).toContain("Tổng cộng 1090 XP");
    const box = document.createElement("div");
    box.append(...effortBody(vm));
    expect(box.querySelector(".effort-level")?.textContent).toBe("Fledgling · Lv 6/10");
    expect(box.querySelector("[data-testid=quest]")?.textContent).toContain("Tuần này");
    expect(box.querySelectorAll("[data-quest]")).toHaveLength(3);
    expect(box.querySelector("[data-quest=days] [role=progressbar]")).not.toBeNull();
    const bare = document.createElement("div");
    bare.append(...effortBody(effortView(game, null)));
    expect(bare.querySelector("[data-testid=quest]")).toBeNull();
  });
});

describe("home: effort and competency are two separate cards", () => {
  const home: Home = homeSchema.parse({
    profile: {
      id: "p1",
      name: "Kiệt",
      kind: "adult",
      occupation: "",
      interests: "",
      dailyGoalMin: 10,
      cefr: "A2",
      createdAt: "",
    },
    recentLessons: [],
    totalLessons: 3,
    suggestions: [drill, mission(), review],
    game,
    quest,
    competency: {
      skills: [{ skill: "listening", points: 150, band: "A2", measured: true }],
      overall: 150,
      band: "A2",
    },
  });

  it("renders today's missions, the effort card and the competency card", () => {
    const vm = homeView(home, new Date(2026, 11, 2, 9), null);
    expect(vm.stats[0]).toMatchObject({ key: "level", value: "Lv 6/10", label: "Fledgling" });
    const root = document.createElement("div");
    const on = {
      onStart: vi.fn(),
      onStartTopic: vi.fn(),
      onSkipTopic: vi.fn(),
      onOpenLesson: vi.fn(),
      onSeeAll: vi.fn(),
      onRetry: vi.fn(),
    };
    renderHome(root, vm, on);
    expect(root.querySelectorAll("[data-testid=today] .topic-card")).toHaveLength(3);
    const effort = root.querySelector("[data-testid=effort]");
    expect(effort?.querySelector("h2")?.textContent).toBe("Nỗ lực");
    expect(effort?.textContent).toContain("Fledgling · Lv 6/10");
    const competency = root.querySelector("[data-testid=competency]");
    expect(competency?.querySelector("h2")?.textContent).toBe("Năng lực");
    expect(competency?.textContent).not.toContain("Tầng 6/10");
    (root.querySelector("[data-topic=m1] [data-testid=topic-start]") as HTMLButtonElement).click();
    expect(on.onStartTopic).toHaveBeenCalledWith("m1");
  });
});

describe("the mission's verdict on the report", () => {
  const judged = {
    type: "listen_story",
    kind: "standard",
    band: 1,
    stake: 70,
    passed: true,
    score: 100,
    threshold: 75,
    excellent: true,
    abandoned: false,
    reduced: true,
    why_vi: "Đạt 100 điểm (cần 75), nhưng có mở khung chat",
  };
  const detail = (report: unknown, status = "done"): LessonDetail =>
    lessonDetailSchema.parse({
      lesson: {
        id: "l1",
        profileId: "p1",
        startedAt: "2026-12-02T02:00:00Z",
        endedAt: null,
        durationS: 400,
        status: "evaluated",
        learnerTurns: 9,
        learnerSeconds: 80,
        recap: "",
        cefr: null,
      },
      turns: [],
      mistakes: [],
      mission: mission({ type: "listen_story", titleVi: "Chuyến đi", status }),
      report,
    });
  const report = (m: unknown) => ({ scores: null, ai: null, mission: m });

  it("says passed with distinction, and that reading along halved the XP", () => {
    const vm = missionResultView(detail(report(judged)));
    expect(vm).toEqual({
      title: "Nghe kể chuyện: Chuyến đi",
      verdict: "excellent",
      verdictText: "ĐẠT XUẤT SẮC",
      why: "Đạt 100 điểm (cần 75), nhưng có mở khung chat",
      scoreText: "100 điểm · cần 75",
      reducedText: "Có mở khung chat: chỉ được nửa XP",
      done: true,
    });
  });

  it("tells failed from given up, and shows no score for a conversation", () => {
    const failed = missionResultView(
      detail(report({ ...judged, passed: false, excellent: false, reduced: false, score: 50 })),
    );
    expect([failed?.verdictText, failed?.scoreText, failed?.reducedText, failed?.done]).toEqual([
      "CHƯA ĐẠT",
      "50 điểm · cần 75",
      "",
      false,
    ]);
    const left = missionResultView(
      detail(report({ ...judged, passed: false, abandoned: true, why_vi: "Mới chơi 1/4 vòng" })),
    );
    expect([left?.verdictText, left?.why]).toEqual(["BỎ DỞ", "Mới chơi 1/4 vòng"]);
    // a conversation's score and pass mark are not on one scale: only the reason is shown
    const talk = missionResultView(
      detail(report({ ...judged, type: "free_talk", score: 72, threshold: 40, reduced: false })),
    );
    expect(talk?.scoreText).toBe("");
    const plain = missionResultView(detail(report({ ...judged, excellent: false })));
    expect(plain?.verdictText).toBe("ĐẠT");
  });

  it("falls back to the mission's status when the report has no verdict", () => {
    expect(missionResultView(detail(null, "active"))?.verdictText).toBe("Đang chấm…");
    expect(missionResultView(detail(null, "suggested"))).toMatchObject({
      verdict: "unjudged",
      why: "Buổi quá ngắn để đánh giá.",
    });
    expect(missionResultView({ ...detail(null), mission: null })).toBeNull();
  });

  it("is drawn on the lesson page with the verdict in words", () => {
    const root = document.createElement("div");
    const on = {
      onBack: vi.fn(),
      onStart: vi.fn(),
      onRetry: vi.fn(),
      onRegrade: vi.fn(),
      onHome: vi.fn(),
    };
    renderLessonDetail(root, lessonDetailView(detail(report(judged)), new Date(), null), on);
    const block = root.querySelector("[data-testid=mission-result]") as HTMLElement;
    expect(block.querySelector("[data-testid=mission-verdict]")?.textContent).toBe("ĐẠT XUẤT SẮC");
    expect(block.textContent).toContain("100 điểm · cần 75");
    expect(block.textContent).toContain("nửa XP");
    (block.querySelector("button") as HTMLButtonElement).click();
    expect(on.onHome).toHaveBeenCalled();
  });
});

describe("answers from an older server still parse", () => {
  it("fills in what a mission, the game and the report did not carry yet", () => {
    const old = missionSchema.parse({
      id: "m",
      type: "free_talk",
      skillId: "",
      skillTitleVi: "",
      titleEn: "",
      titleVi: "",
      whyVi: "",
      source: "starter",
      status: "suggested",
    });
    expect([old.kind, old.xp, old.band, old.dueOn, old.slot, old.targetSkill]).toEqual([
      "",
      0,
      null,
      null,
      null,
      "",
    ]);
    expect(todayView([old]).cards[0]?.xpText).toBe("");
    const summary = {
      level: 1,
      xp: 0,
      xpNeeded: 100,
      realm: "A2",
      floors: 10,
      bar: 700,
      barNeeded: 6600,
      full: false,
      streak: 0,
      bestStreak: 0,
    };
    const parsed = gameSchema.parse({ summary, badges: [], ledger: [] });
    expect([parsed.summary.totalXp, parsed.quest]).toEqual([0, null]);
    // a quest that is not the expected shape is dropped, not fatal
    expect(
      gameSchema.parse({ summary, badges: [], ledger: [], quest: { days: 3 } }).quest,
    ).toBeNull();
    const broken = lessonDetailSchema.parse({
      lesson: {
        id: "l",
        profileId: "p",
        startedAt: "",
        endedAt: null,
        durationS: 0,
        status: "evaluated",
        learnerTurns: 0,
        learnerSeconds: 0,
        recap: "",
        cefr: null,
      },
      turns: [],
      mistakes: [],
      report: { scores: null, ai: null, mission: { passed: "yes" } },
    });
    expect(broken.report?.mission).toBeNull();
  });
});
