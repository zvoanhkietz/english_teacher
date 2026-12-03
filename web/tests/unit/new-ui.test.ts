import { describe, expect, it, vi } from "vitest";
import type { Home, Roadmap } from "../../src/api/schemas";
import { homeView, renderHome } from "../../src/pages/home";
import { FINISH, LEVELS, levelInfo } from "../../src/pages/levels";
import {
  layoutRoad,
  renderRoadmap,
  roadmapView,
  scrollToHere,
  smoothPath,
} from "../../src/pages/roadmap";
import { activityChart, dayBars } from "../../src/ui/activity";
import { paintBanner } from "../../src/ui/connection";
import { el } from "../../src/ui/dom";
import { badgeLook, lineIcon, missionLook } from "../../src/ui/icons";
import { buildShell, renderShell } from "../../src/ui/shell";

const NOW = new Date(2026, 11, 2, 9, 0);

describe("activity bars", () => {
  it("labels weekdays, marks today and the days that met the goal", () => {
    const days = [
      { day: "2026-11-30", minutes: 0 },
      { day: "2026-12-01", minutes: 12 },
      { day: "2026-12-02", minutes: 4 },
    ];
    const bars = dayBars(days, 10);
    expect(bars.map((b) => b.label)).toEqual(["T2", "T3", "T4"]);
    expect(bars.map((b) => [b.today, b.reached])).toEqual([
      [false, false],
      [false, true],
      [true, false],
    ]);
    expect(bars[1]?.percent).toBe(100);
    const chart = activityChart(bars, 10);
    expect(chart.getAttribute("aria-label")).toContain("T3 12");
    expect(chart.querySelectorAll(".bar.today")).toHaveLength(1);
  });
});

describe("levels and icons", () => {
  it("every level says what it means; codes without a station fall back", () => {
    expect(LEVELS.map((l) => l.code)).toEqual(["A1", "A2", "B1", "B2", "C1"]);
    expect(LEVELS.every((l) => l.name && l.meaning.length < 70)).toBe(true);
    expect(levelInfo("C2")).toBe(FINISH);
    expect(levelInfo(null)).toBeNull();
    expect(lineIcon("mic").getAttribute("aria-hidden")).toBe("true");
    expect(missionLook("role_play")).toEqual({ icon: "drama", tone: "coral" });
    expect(missionLook("dance").icon).toBe("target");
    expect(badgeLook("level_7").icon).toBe("star");
    expect(badgeLook("streak_3").tone).toBe("coral");
    expect(badgeLook("cefr_up").icon).toBe("trend");
    expect(badgeLook("mystery").icon).toBe("award");
  });
});

const roadmap: Roadmap = {
  current: "A2",
  levels: [
    {
      level: "A1",
      state: "done",
      mastered: 6,
      skills: [
        {
          id: "a",
          missionTypes: ["free_talk"],
          strand: "speak",
          titleVi: "A",
          canDoEn: "can a",
          mastery: 90,
          ratings: 2,
          mastered: true,
        },
      ],
    },
    {
      level: "A2",
      state: "open",
      mastered: 0,
      skills: [
        {
          id: "b",
          missionTypes: ["free_talk"],
          strand: "listen",
          titleVi: "B",
          canDoEn: "can b",
          mastery: 20,
          ratings: 1,
          mastered: false,
        },
        {
          id: "c",
          missionTypes: ["free_talk"],
          strand: "speak",
          titleVi: "C",
          canDoEn: "can c",
          mastery: 0,
          ratings: 0,
          mastered: false,
        },
      ],
    },
  ],
};

describe("the road", () => {
  it("places stations, winding stops and the finish top to bottom", () => {
    const vm = roadmapView(roadmap, null);
    const kinds = vm.nodes.map((n) => n.kind);
    expect(kinds).toEqual(["station", "stop", "station", "stop", "stop", "finish"]);
    const ys = vm.nodes.map((n) => n.y);
    expect([...ys].sort((a, b) => a - b)).toEqual(ys);
    expect(vm.height).toBeGreaterThan(ys.at(-1) ?? 0);
    expect(vm.here).toBe("b");
    expect(vm.path.startsWith("M")).toBe(true);
    expect(vm.travelled.split(" C")).toHaveLength(4); // station, stop, station, here
    expect(smoothPath([])).toBe("");
    expect(layoutRoad([]).nodes).toHaveLength(1);
  });

  it("renders the pin, the station meaning and scrolls to where you are", () => {
    const root = document.createElement("div");
    const on = { onSelect: vi.fn(), onPractice: vi.fn(), onRetry: vi.fn(), onClose: vi.fn() };
    renderRoadmap(root, roadmapView(roadmap, null, "c"), on);
    expect(root.querySelector(".stop.here")?.textContent).toContain("Bạn ở đây");
    expect(root.querySelector("[data-level=A2]")?.textContent).toContain("Giao tiếp cơ bản");
    expect(root.querySelector(".finish")?.textContent).toContain("Đích đến");
    (root.querySelector("[data-testid=skill-detail] .icon-button") as HTMLButtonElement).click();
    expect(on.onClose).toHaveBeenCalled();
    const here = root.querySelector(".stop.here") as HTMLElement;
    here.scrollIntoView = vi.fn();
    scrollToHere(root);
    expect(here.scrollIntoView).toHaveBeenCalled();
  });
});

const home: Home = {
  profile: {
    id: "p1",
    name: "Kiệt",
    kind: "adult",
    occupation: "",
    interests: "",
    dailyGoalMin: 20,
    cefr: "B1",
    createdAt: "",
    keepAudio: false,
    goalCefr: null,
    goalMonths: 4,
    commitDays: 5,
  },
  recentLessons: [],
  totalLessons: 5,
  suggestions: [],
  game: {
    level: 2,
    xp: 70,
    xpNeeded: 140,
    realm: "A2",
    floors: 10,
    bar: 700,
    barNeeded: 6600,
    full: false,
    streak: 3,
    bestStreak: 3,
    totalXp: 220,
  },
  triangle: { speaking: 41, listening: 68, vocabulary: 33, lessons: 3 },
  competency: null,
  quest: null,
  exams: null,
  balance: null,
  course: null,
  activity: [
    { day: "2026-12-01", minutes: 5 },
    { day: "2026-12-02", minutes: 16 },
  ],
  weekXp: 44,
  progress: [],
  ledger: [],
  ledgerMore: false,
  dayXp: 0,
  dayXpCap: 400,
  access: null,
  roadmap: { level: "B1", mastered: 2, total: 8 },
  goal: {
    target: "B2",
    deadline: "2027-03-31",
    weeksLeft: 17,
    skillsDone: 14,
    skillsTotal: 18,
    percent: 78,
    lessonsPerWeek: 1,
    onTrack: true,
    achieved: false,
    overdue: false,
  },
};

describe("home dashboard", () => {
  it("sums up the day in four tiles and shows the current station", () => {
    const vm = homeView(home, NOW, null);
    expect(vm.stats.map((s) => [s.key, s.value, s.percent])).toEqual([
      ["level", "Lv 2/10", 11],
      ["streak", "3", null],
      ["today", "16/20", 80],
      ["week", "+44 XP", null],
    ]);
    expect(vm.station).toMatchObject({ mastered: 2, total: 8, index: 2 });
    expect(vm.station?.info.name).toBe("Tự tin trò chuyện");
    const root = document.createElement("div");
    const onRoadmap = vi.fn();
    renderHome(root, vm, {
      onStart: vi.fn(),
      onStartTopic: vi.fn(),
      onSkipTopic: vi.fn(),
      onOpenLesson: vi.fn(),
      onSeeAll: vi.fn(),
      onRetry: vi.fn(),
      onRoadmap,
    });
    expect(root.querySelector("[data-testid=competency] svg.radar")).not.toBeNull();
    expect(root.querySelectorAll(".station-dot.passed")).toHaveLength(2);
    // each step of the track is a stage of the dragon, the code only a small caption
    const dots = [...root.querySelectorAll<HTMLElement>(".station-dot")];
    expect(dots.map((d) => d.querySelector<SVGSVGElement>(".dragon-art")?.dataset.stage)).toEqual([
      "A1",
      "A2",
      "B1",
      "B2",
      "C1",
    ]);
    expect(dots[1]?.title).toContain("Fledgling");
    (root.querySelector("[data-testid=station] .ghost") as HTMLButtonElement).click();
    expect(onRoadmap).toHaveBeenCalled();
    expect(root.querySelectorAll(".bar")).toHaveLength(2);
  });

  it("shows competency (six skills) instead of the triangle when the server has it", () => {
    const skills = [
      "listening",
      "fluency",
      "grammar",
      "pronunciation",
      "vocabulary",
      "interaction",
    ];
    const competency = {
      skills: skills.map((skill, i) => ({
        skill,
        points: 120 + i * 10,
        band: "A2",
        measured: skill !== "pronunciation",
        declining: false,
        atGate: false,
        lost: 0,
        lastEvidenceOn: null,
      })),
      overall: 140,
      band: "A2",
    };
    const root = document.createElement("div");
    renderHome(root, homeView({ ...home, competency }, NOW, null), {
      onStart: vi.fn(),
      onStartTopic: vi.fn(),
      onSkipTopic: vi.fn(),
      onOpenLesson: vi.fn(),
      onSeeAll: vi.fn(),
      onRetry: vi.fn(),
      onRoadmap: vi.fn(),
    });
    expect(root.querySelector("[data-testid=triangle]")).toBeNull();
    const card = root.querySelector("[data-testid=competency]");
    expect(card?.querySelectorAll(".skill-row")).toHaveLength(6);
    expect(card?.textContent).toContain("Tổng quan");
    expect(card?.textContent).toContain("140");
  });

  it("a first visit shows the welcome, the station and the six skills still being measured", () => {
    const vm = homeView({ ...home, totalLessons: 0, triangle: null, game: null }, NOW, null);
    expect(vm.first).toBe(true);
    const root = document.createElement("div");
    const noop = () => undefined;
    renderHome(root, vm, {
      onStart: noop,
      onStartTopic: noop,
      onSkipTopic: noop,
      onOpenLesson: noop,
      onSeeAll: noop,
      onRetry: noop,
    });
    expect(root.querySelector(".stat-row")).toBeNull();
    const skills = root.querySelector("[data-testid=competency]");
    expect(skills?.querySelectorAll(".skill-row")).toHaveLength(6);
    expect(skills?.querySelectorAll(".tri-dot.pending")).toHaveLength(6);
  });
});

describe("app frame", () => {
  it("shows streak and level chips, and the big Học button stays off during a lesson", () => {
    const ui = buildShell(el("main"));
    const xp = {
      levelText: "Fledgling · Lv 3/10",
      chipText: "Lv 3",
      stage: "A2",
      title: "Fledgling · Lv 3/10",
      xpText: "",
      percent: 0,
      streakText: "",
      streakDays: "4",
    };
    const base = { profileName: "K", profileInitial: "K", profileHue: 1, xp };
    renderShell(ui, { ...base, route: "home", lessonActive: false });
    expect(ui.railXp.querySelector('[aria-label="Chuỗi 4 ngày"]')?.textContent).toBe("4 ngày");
    expect(ui.learnButton.disabled).toBe(false);
    renderShell(ui, { ...base, route: "lesson", lessonActive: true });
    expect(ui.learnButton.disabled).toBe(true);
    renderShell(ui, { ...base, route: "profiles", profileName: null, lessonActive: false });
    expect(ui.railXp.children).toHaveLength(0);
    paintBanner(ui.banner, "offline");
    expect(ui.banner.querySelector("svg")).not.toBeNull();
  });
});

describe("the learner's goal", () => {
  it("shows the target, time left, progress and the suggested pace", async () => {
    const { goalCard, greetingFor } = await import("../../src/pages/home");
    const goal = home.goal as NonNullable<Home["goal"]>;
    expect(goalCard(goal)).toEqual({
      title: "Mục tiêu: Soarer (B2) · Lưu loát",
      meaning: "Tranh luận, trình bày ý tưởng, nghe tốc độ thật.",
      timeText: "Còn 17 tuần",
      progressText: "14/18 kỹ năng",
      percent: 78,
      paceText: "Nhịp gợi ý: khoảng 1 buổi mỗi tuần",
      status: "Đúng nhịp",
      tone: "teal",
    });
    expect(goalCard({ ...goal, onTrack: false, lessonsPerWeek: 6 })).toMatchObject({
      status: "Cần tăng tốc",
      tone: "coral",
    });
    expect(goalCard({ ...goal, achieved: true })).toMatchObject({
      status: "Đã đạt mục tiêu!",
      paceText: "",
    });
    expect(goalCard({ ...goal, overdue: true }).status).toBe("Đã quá hạn");
    expect(greetingFor(0)).toBe("Chào bạn");
  });

  it("home shows the goal card, or invites to set one", () => {
    const root = document.createElement("div");
    const onSetGoal = vi.fn();
    const noop = () => undefined;
    const on = {
      onStart: noop,
      onStartTopic: noop,
      onSkipTopic: noop,
      onOpenLesson: noop,
      onSeeAll: noop,
      onRetry: noop,
      onSetGoal,
    };
    renderHome(root, homeView(home, NOW, null), on);
    expect(root.querySelector("[data-testid=goal]")?.textContent).toContain("Còn 17 tuần");
    renderHome(root, homeView({ ...home, goal: null }, NOW, null), on);
    (root.querySelector("[data-testid=goal] button") as HTMLButtonElement).click();
    expect(onSetGoal).toHaveBeenCalled();
  });

  it("the form offers a level and a number of months", async () => {
    const { goalFields, readProfileForm } = await import("../../src/pages/profiles");
    const f = goalFields("B1", 3);
    expect([f.level.value, f.months.value]).toEqual(["B1", "3"]);
    const read = readProfileForm({
      name: "A",
      kind: "adult",
      occupation: "",
      interests: "",
      goal: "10",
      goalCefr: "B2",
      goalMonths: "6",
    });
    expect(read.ok && [read.input.goalCefr, read.input.goalMonths]).toEqual(["B2", 6]);
  });
});

describe("notebook and history lines", () => {
  it("lists mistakes with how often, and the words, each with a review button", async () => {
    const { notebookView, renderNotebook } = await import("../../src/pages/notebook");
    const book = {
      mistakes: [
        { kind: "grammar", said: "I go", better: "I went", whyVi: "quá khứ", count: 3, lastAt: "" },
        { kind: "grammar", said: "He buy", better: "He bought", whyVi: "", count: 1, lastAt: "" },
      ],
      words: [{ en: "pillow", vi: "cái gối", count: 1 }],
    };
    const vm = notebookView(book, null);
    expect(vm.mistakesTitle).toBe("Lỗi hay mắc (2)");
    expect(vm.mistakes.map((m) => [m.timesText, m.repeated])).toEqual([
      ["3 lần", true],
      ["", false],
    ]);
    const root = document.createElement("div");
    const on = { onReview: vi.fn(), onRetry: vi.fn() };
    renderNotebook(root, vm, on);
    (root.querySelector("[data-testid=review-words]") as HTMLButtonElement).click();
    (root.querySelector("[data-testid=review-mistakes]") as HTMLButtonElement).click();
    expect(on.onReview.mock.calls).toEqual([["words"], ["mistakes"]]);
    renderNotebook(root, notebookView({ mistakes: [], words: [] }, null), on);
    expect(root.querySelector("[data-testid=review-words]")).toBeNull();
    expect(root.textContent).toContain("Chưa có lỗi nào");
    renderNotebook(root, notebookView(null, "Mất mạng"), on);
    (root.querySelector(".error-box button") as HTMLButtonElement).click();
    expect(on.onRetry).toHaveBeenCalled();
  });

  it("a lesson's line in lists is short and says what matters", async () => {
    const { rowLine } = await import("../../src/pages/format");
    const base = {
      id: "l",
      profileId: "p",
      startedAt: "",
      endedAt: null,
      durationS: 0,
      status: "evaluated" as const,
      learnerTurns: 0,
      learnerSeconds: 0,
      recap: "Bye Minh! See you soon.",
      cefr: null,
      overall: 50,
      speaking: 50,
      listening: 50,
      summaryVi: "Bạn kể chuyện tốt. Nhưng còn sai thì quá khứ.",
      focusVi: ["Luyện thì quá khứ"],
      parts: {},
    };
    expect(rowLine(base)).toBe("Cần luyện: Luyện thì quá khứ");
    expect(rowLine({ ...base, focusVi: [] })).toBe("Bạn kể chuyện tốt.");
    expect(rowLine({ ...base, focusVi: [], status: "skipped" })).toBe("Buổi ngắn, chưa chấm điểm");
    expect(rowLine({ ...base, focusVi: ["x".repeat(200)] }).length).toBeLessThanOrEqual(101);
  });
});
