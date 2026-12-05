import { describe, expect, it, vi } from "vitest";
import { ApiClient } from "../../src/api/client";
import type { Exams, LessonDetail, Mission } from "../../src/api/schemas";
import { checkinSchema, homeSchema, lessonDetailSchema, rulesSchema } from "../../src/api/schemas";
import { lessonMission } from "../../src/coach";
import { homeView, renderHome } from "../../src/pages/home";
import { parseServerJson } from "../../src/protocol";
import { challengeSheetView, openChallengeSheet } from "../../src/ui/challenge-sheet";
import {
  breakthroughCard,
  breakthroughView,
  decliningMessage,
  isExamKind,
  placementCard,
  placementCardView,
  shortDate,
} from "../../src/ui/exams";
import { missionCardView } from "../../src/ui/mission-card";
import { missionResultView } from "../../src/ui/mission-result";
import { ledgerLine } from "../../src/ui/xp";

const NOW = new Date(2026, 11, 2, 9, 0);
const profile = {
  id: "p1",
  name: "Kiệt",
  kind: "adult" as const,
  occupation: "",
  interests: "",
  dailyGoalMin: 10,
  cefr: "A2",
  createdAt: "",
  keepAudio: false,
  goalCefr: "B1",
  goalMonths: 4,
  commitDays: 5,
};
const exam = (patch: Partial<Mission> = {}): Mission => ({
  id: "x1",
  type: "shadowing",
  skillId: "",
  skillTitleVi: "",
  titleEn: "Pronunciation exam for B1",
  titleVi: "Kiểm tra lên B1: Phát âm",
  whyVi: "Đạt thì kỹ năng Phát âm được mở bậc B1",
  source: "exam",
  status: "suggested",
  kind: "checkpoint",
  xp: 400,
  band: 2,
  dueOn: null,
  slot: null,
  targetSkill: "pronunciation",
  tries: 0,
  canRetry: false,
  ...patch,
});
const placement = exam({
  id: "x0",
  type: "free_talk",
  titleVi: "Bài xếp lớp",
  whyVi: "Để biết bạn đang ở bậc nào trong từng kỹ năng",
  kind: "placement",
  xp: 100,
  band: null,
  targetSkill: "",
  tries: 0,
  canRetry: false,
});
const ready = (skill: string, points: number, measured = true) => ({
  skill,
  points,
  needed: 170,
  measured,
  ready: measured && points >= 170,
});
const exams: Exams = {
  placement: false,
  breakthrough: {
    toBand: "B1",
    open: false,
    xpFull: false,
    ahead: false,
    skillsReady: false,
    skills: [
      ready("listening", 180),
      ready("fluency", 175),
      ready("grammar", 160),
      ready("vocabulary", 190),
      ready("pronunciation", 0, false),
      ready("interaction", 171),
    ],
    retryOn: null,
  },
};
const openWay: Exams = {
  placement: false,
  breakthrough: {
    ...(exams.breakthrough as NonNullable<Exams["breakthrough"]>),
    open: true,
    xpFull: true,
    skillsReady: true,
    skills: [ready("listening", 180)],
  },
};
const bar = {
  level: 10,
  xp: 660,
  xpNeeded: 660,
  realm: "A2",
  floors: 10,
  bar: 3200,
  barNeeded: 6600,
  full: false,
  streak: 1,
  bestStreak: 1,
  totalXp: 3200,
};
const examRules = {
  type: "shadowing",
  scored: true,
  exam: true,
  howTo: [
    "Emma nói một câu, bạn nói lại y hệt.",
    "8 câu, mỗi câu tối đa 12 từ.",
    "Đây là bài kiểm tra: khung chat đóng suốt bài, không có gợi ý.",
    "Để đạt: Chơi đủ 8 vòng và đạt từ 70 điểm.",
  ],
  xp: [
    { text: "Đạt: mở bậc tiếp theo của kỹ năng này", delta: "+400" },
    { text: "Không đạt hoặc bỏ dở", delta: "−100" },
    { text: "Sau khi trượt, thi lại sau", delta: "3 ngày" },
  ],
  note: "XP là điểm nỗ lực.",
};

describe("exams on the home page", () => {
  it("offers the placement test only to a learner who is not placed yet", () => {
    expect(placementCardView(null)).toBeNull();
    expect(placementCardView(exams)).toBeNull();
    const vm = placementCardView({ placement: true, breakthrough: null });
    expect(vm?.title).toBe("Bài xếp lớp");
    expect(vm?.xpText).toBe("+100 XP");
    expect(vm?.lines.join(" ")).toContain("Không có đạt hay trượt");
    const onStart = vi.fn();
    const card = placementCard(vm as NonNullable<typeof vm>, onStart);
    expect(card.textContent).toContain("Khoảng 8 phút");
    (card.querySelector("[data-testid=placement-start]") as HTMLButtonElement).click();
    expect(onStart).toHaveBeenCalledOnce();
  });

  it("lets a learner who already speaks a level above take the exam before the bar is full", () => {
    const way = exams.breakthrough as NonNullable<Exams["breakthrough"]>;
    const ahead = breakthroughView(
      { placement: false, breakthrough: { ...way, ahead: true } },
      bar,
    );
    expect(ahead?.xpText).toBe("Bạn đang nói ở mức cao hơn: được thi sớm, không cần đầy thanh XP");
    expect(ahead?.xpFull).toBe(true); // the XP condition is met; the skills still decide
  });

  it("shows what the breakthrough still waits for, and opens it once everything is there", () => {
    expect(breakthroughView(null, bar)).toBeNull();
    expect(breakthroughView({ placement: false, breakthrough: null }, bar)).toBeNull();
    const closed = breakthroughView(exams, bar);
    expect(closed).toMatchObject({
      title: "Thi lên Flyer",
      open: false,
      xpText: "Thanh XP: 3200/6600 XP",
      skillsText: "Kỹ năng đủ ngưỡng: 4/6",
      button: "Chưa mở",
      threshold: 170,
    });
    expect(closed?.missing.map((m) => m.text)).toEqual(["Ngữ pháp 160/170", "Phát âm đang đo/170"]);
    expect(closed?.note).toBe(
      "Đạt: rồng lớn thành Flyer, cả sáu kỹ năng mở B1, +400 XP vào thanh mới. Trượt: mất 30% thanh XP, thi lại sau 3 ngày.",
    );
    const onStart = vi.fn();
    const shut = breakthroughCard(closed as NonNullable<typeof closed>, onStart);
    const shutButton = shut.querySelector("[data-testid=breakthrough-start]") as HTMLButtonElement;
    expect(shutButton.disabled).toBe(true);
    shutButton.click();
    expect(onStart).not.toHaveBeenCalled();
    expect(shut.querySelectorAll(".way-missing li")).toHaveLength(2);
    const waiting = breakthroughView(
      {
        placement: false,
        breakthrough: {
          ...(openWay.breakthrough as NonNullable<Exams["breakthrough"]>),
          open: false,
          retryOn: "2026-12-04",
        },
      },
      { ...bar, full: true },
    );
    expect(waiting?.button).toBe("Thi lại từ 04/12");
    const open = breakthroughView(openWay, { ...bar, full: true });
    expect(open).toMatchObject({
      open: true,
      xpText: "Thanh XP: đầy",
      button: "Vào thi",
    });
    const card = breakthroughCard(open as NonNullable<typeof open>, onStart);
    expect(card.classList.contains("is-open")).toBe(true);
    (card.querySelector("[data-testid=breakthrough-start]") as HTMLButtonElement).click();
    expect(onStart).toHaveBeenCalledOnce();
    expect(shortDate("2026-12-04")).toBe("04/12");
    expect(shortDate("soon")).toBe("soon");
    expect(["breakthrough", "placement", "final", "drill"].map(isExamKind)).toEqual([
      true,
      true,
      true,
      false,
    ]);
  });

  it("the home page carries the placement card and the exams", () => {
    const home = homeSchema.parse({
      profile,
      recentLessons: [],
      totalLessons: 3,
      game: {
        level: 2,
        xp: 10,
        xpNeeded: 170,
        realm: "A2",
        floors: 10,
        bar: 700,
        barNeeded: 6600,
        full: false,
        streak: 1,
        bestStreak: 1,
      },
      competency: {
        skills: [
          { skill: "pronunciation", points: 199, band: "A2", measured: true, atGate: true },
          { skill: "grammar", points: 299, band: "B1", measured: true, atGate: true },
        ],
        overall: 240,
        band: "B1",
      },
      exams: { ...openWay, placement: true },
    });
    const vm = homeView(home, NOW, null);
    expect(vm.placement?.title).toBe("Bài xếp lớp");
    expect(vm.breakthrough?.open).toBe(true);
    const root = document.createElement("div");
    const on = {
      onStart: vi.fn(),
      onStartTopic: vi.fn(),
      onSkipTopic: vi.fn(),
      onOpenLesson: vi.fn(),
      onSeeAll: vi.fn(),
      onRetry: vi.fn(),
      onPlacement: vi.fn(),
      onBreakthrough: vi.fn(),
    };
    renderHome(root, vm, on);
    (root.querySelector("[data-testid=placement-start]") as HTMLButtonElement).click();
    expect(on.onPlacement).toHaveBeenCalledOnce();
    (root.querySelector("[data-testid=breakthrough-start]") as HTMLButtonElement).click();
    expect(on.onBreakthrough).toHaveBeenCalledOnce();
    // the radar draws the breakthrough's threshold
    expect(root.querySelector("[data-testid=competency] .radar-threshold")).not.toBeNull();
    expect(root.textContent).not.toContain("mô phỏng");
    // an old server sends neither: the page is as before
    const old = homeView(
      homeSchema.parse({ profile, recentLessons: [], totalLessons: 3 }),
      NOW,
      null,
    );
    expect([old.placement, old.breakthrough, old.course]).toEqual([null, null, null]);
    expect(
      homeSchema.parse({ profile, recentLessons: [], totalLessons: 0, exams: 7 }).exams,
    ).toBeNull();
  });

  it("says which skills are sinking when the app is opened", () => {
    const ability = (skill: string, lost: number, declining = true) => ({
      skill,
      points: 200,
      band: "B1",
      measured: true,
      declining,
      atGate: false,
      lost,
      lastEvidenceOn: "2026-10-01",
    });
    expect(decliningMessage({ declining: [] })).toBeNull();
    expect(decliningMessage({ declining: [ability("listening", 0)] })).toBeNull();
    expect(decliningMessage({ declining: [ability("listening", 12)] })).toBe(
      "Kỹ năng Nghe (−12 điểm) đang giảm vì lâu chưa luyện. Làm nhiệm vụ ôn trong “Hôm nay” để giữ lại nhé.",
    );
    const two = decliningMessage({ declining: [ability("listening", 12), ability("grammar", 5)] });
    expect(two).toContain("Các kỹ năng Nghe (−12 điểm), Ngữ pháp (−5 điểm)");
    const parsed = checkinSchema.parse({
      changes: [],
      game: {
        level: 1,
        xp: 0,
        xpNeeded: 150,
        realm: "A2",
        floors: 10,
        bar: 700,
        barNeeded: 6600,
        full: false,
        streak: 0,
        bestStreak: 0,
      },
    });
    expect(parsed.declining).toEqual([]); // a server from before sends none
  });
});

describe("an exam before, during and after", () => {
  it("the sheet says it is an exam, with the exam's own rules", () => {
    const brief = { type: "shadowing", title: "Kiểm tra lên B1: Phát âm", why: "", xp: 400 };
    const vm = challengeSheetView({ ...brief, kind: "checkpoint" }, examRules);
    expect(vm).toMatchObject({
      kind: "Bài kiểm tra",
      exam: true,
      howTitle: "Cách thi",
      passTitle: "Điều kiện đạt",
      pass: "Chơi đủ 8 vòng và đạt từ 70 điểm.",
      stake: "+400 XP khi đạt",
    });
    expect(vm.gains.map((r) => r.delta)).toEqual(["+400"]);
    expect(vm.losses.map((r) => r.delta)).toEqual(["−100", "3 ngày"]);
    const host = document.createElement("div");
    const overlay = openChallengeSheet(host, vm, vi.fn());
    const sheet = overlay.querySelector("[data-testid=challenge-sheet]") as HTMLElement;
    expect(sheet.dataset.exam).toBe("true");
    expect(sheet.querySelector("[data-testid=exam-conditions]")?.textContent).toContain(
      "khung chat đóng suốt bài, không có gợi ý",
    );
    const placed = challengeSheetView(
      { type: "free_talk", title: "Bài xếp lớp", why: "", xp: 100, kind: "placement" },
      { ...examRules, scored: false, howTo: ["Bốn phần.", "Để hoàn thành: nói ít nhất 8 lượt."] },
    );
    expect(placed).toMatchObject({
      kind: "Bài xếp lớp",
      exam: true,
      passTitle: "Để hoàn thành",
      pass: "Nói ít nhất 8 lượt.",
      stake: "+100 XP khi hoàn thành",
    });
    // an ordinary mission is not dressed as an exam
    const plain = challengeSheetView(brief, { ...examRules, exam: false });
    expect([plain.exam, plain.kind, plain.howTitle]).toEqual([false, "Nói theo", "Cách chơi"]);
    expect(rulesSchema.parse({ type: "x", scored: false, howTo: [], xp: [], note: "" }).exam).toBe(
      false,
    );
  });

  it("the call screen is told a mission is an exam, and the server says so too", () => {
    expect(lessonMission(exam())).toEqual({
      id: "x1",
      type: "shadowing",
      titleVi: "Kiểm tra lên B1: Phát âm",
      goalVi: "Bài kiểm tra: khung chat đóng, không có gợi ý",
      exam: true,
    });
    expect(lessonMission(exam({ kind: "drill", skillTitleVi: "Chào hỏi" })).exam).toBeUndefined();
    const card = missionCardView(lessonMission(placement), true, false);
    expect(card.title).toBe("Bài xếp lớp"); // not "Trò chuyện: Bài xếp lớp"
    const info = parseServerJson(
      '{"type":"lesson.info","exam":true,"missionType":"shadowing","turns":0,"rounds":8}',
    );
    expect(info).toEqual({
      type: "lesson.info",
      exam: true,
      missionType: "shadowing",
      turns: 0,
      rounds: 8,
      timeLimitS: 0, // an exam is never timed like a free talk
    });
    expect(parseServerJson('{"type":"lesson.info"}')).toMatchObject({ exam: false, rounds: 0 });
  });

  it("the report names the exam and says what comes next", () => {
    const lesson = {
      id: "l1",
      profileId: "p1",
      startedAt: "2026-12-02T02:00:00+00:00",
      endedAt: null,
      durationS: 500,
      status: "evaluated",
      learnerTurns: 8,
      learnerSeconds: 60,
      recap: "",
      cefr: null,
    };
    const judged = {
      type: "shadowing",
      kind: "checkpoint",
      band: 2,
      stake: 400,
      passed: false,
      score: 50,
      threshold: 70,
      why_vi: "Được 50 điểm, cần 70",
      scored: true,
      target_skill: "pronunciation",
    };
    const detail = (mission: Mission, m: unknown): LessonDetail =>
      lessonDetailSchema.parse({
        lesson,
        turns: [],
        mistakes: [],
        mission,
        report: { scores: null, ai: null, mission: m },
      });
    const failed = missionResultView(detail(exam({ status: "failed" }), judged));
    expect(failed).toMatchObject({
      title: "Bài kiểm tra: Kiểm tra lên B1: Phát âm",
      verdictText: "CHƯA ĐẠT",
      why: "Được 50 điểm, cần 70. Bài kiểm tra này mở lại sau 3 ngày.",
      scoreText: "50 điểm · cần 70",
    });
    const passed = missionResultView(
      detail(exam({ status: "done" }), { ...judged, passed: true, score: 82, why_vi: "Đạt" }),
    );
    expect([passed?.verdictText, passed?.why, passed?.done]).toEqual(["ĐẠT", "Đạt", true]);
    // opened by mistake and closed at once: it is still open, so no waiting is announced
    const slip = missionResultView(
      detail(exam({ status: "suggested" }), { ...judged, abandoned: true, why_vi: "Mới chơi 0/8" }),
    );
    expect([slip?.verdictText, slip?.why]).toEqual(["BỎ DỞ", "Mới chơi 0/8"]);
    const placed = { ...judged, type: "free_talk", kind: "placement", scored: false, score: 9 };
    const done = missionResultView(
      detail({ ...placement, status: "done" }, { ...placed, passed: true, why_vi: "Đã xong" }),
    );
    expect([done?.title, done?.verdictText, done?.scoreText]).toEqual([
      "Bài xếp lớp",
      "ĐÃ XONG",
      "",
    ]);
    const half = missionResultView(detail(placement, { ...placed, why_vi: "Mới nói 6/8 lượt" }));
    expect(half?.verdictText).toBe("CHƯA XONG");
    expect(half?.why).toBe(
      "Mới nói 6/8 lượt. Bài xếp lớp vẫn mở: bạn làm lại được bất cứ lúc nào.",
    );
    const left = missionResultView(detail(placement, { ...placed, abandoned: true }));
    expect(left?.verdictText).toBe("BỎ DỞ");
    // a report stored before the `scored` flag falls back to the list of scored kinds
    const { scored: _dropped, ...before } = judged;
    expect(missionResultView(detail(exam({ status: "failed" }), before))?.scoreText).toBe(
      "50 điểm · cần 70",
    );
  });

  it("names the exam lines of the XP ledger", () => {
    const line = (reason: string) =>
      ledgerLine({
        lessonId: "l",
        reason,
        detail: "",
        delta: 0,
        applied: 0,
        levelAfter: 1,
        xpAfter: 0,
        at: "",
      }).text;
    expect([line("checkpoint_passed"), line("checkpoint_failed"), line("placement_done")]).toEqual([
      "Qua bài kiểm tra kỹ năng",
      "Chưa qua bài kiểm tra kỹ năng",
      "Hoàn thành bài xếp lớp",
    ]);
    expect([line("breakthrough_passed"), line("breakthrough_failed")]).toEqual([
      "Rồng lớn thêm một giai đoạn",
      "Chưa qua bài thi lên giai đoạn mới",
    ]);
  });
});

describe("the API calls for exams", () => {
  const reply = (status: number, body: unknown): Response =>
    ({ status, ok: status < 300, json: async () => body }) as unknown as Response;
  const ok = (data: unknown) => reply(200, { success: true, data, error: null, meta: null });

  it("asks for the rules of one mission and opens exams", async () => {
    const way = exam({ kind: "breakthrough", type: "free_talk", targetSkill: "" });
    const answers = [ok(examRules), ok(examRules), ok(way), ok(placement), ok(exams)];
    const fetch = vi.fn(async (_url: string, _init: RequestInit) => answers.shift() as Response);
    const api = new ApiClient({ fetch, fetchToken: async () => "tok" });
    expect((await api.rules("p1", "shadowing", "x 1")).exam).toBe(true);
    await api.rules("p1", "quick_fire");
    expect((await api.openExam("p1", "breakthrough")).kind).toBe("breakthrough");
    expect((await api.openExam("p1", "placement")).kind).toBe("placement");
    expect((await api.exams("p1")).breakthrough?.skills).toHaveLength(6);
    const calls = fetch.mock.calls.map(([url, init]) => [init.method, url, init.body ?? null]);
    expect(calls).toEqual([
      ["GET", "/api/profiles/p1/rules?mission=x%201", null],
      ["GET", "/api/profiles/p1/rules?type=quick_fire", null],
      ["POST", "/api/profiles/p1/exams", '{"kind":"breakthrough"}'],
      ["POST", "/api/profiles/p1/exams", '{"kind":"placement"}'],
      ["GET", "/api/profiles/p1/exams", null],
    ]);
  });
});
