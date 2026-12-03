import { describe, expect, it, vi } from "vitest";
import type { LedgerEntry } from "../../src/api/schemas";
import { homeSchema } from "../../src/api/schemas";
import { homeView, renderHome } from "../../src/pages/home";
import {
  type DayPoint,
  levelChart,
  progressBody,
  progressView,
  xpChart,
} from "../../src/ui/progress-chart";
import { whenText, xpHistoryBody, xpHistoryView } from "../../src/ui/xp-history";

const NOW = new Date(2026, 11, 3, 20, 0);
const line = (patch: Partial<LedgerEntry> = {}): LedgerEntry => ({
  lessonId: "l1",
  reason: "mission_done",
  detail: "78/65",
  delta: 70,
  applied: 70,
  levelAfter: 2,
  xpAfter: 30,
  at: new Date(2026, 11, 3, 8, 15).toISOString(),
  ...patch,
});
const day = (n: number, gained = 0, lost = 0, level: number | null = null): DayPoint => ({
  day: `2026-12-${String(n).padStart(2, "0")}`,
  gained,
  lost,
  level,
});

describe("the XP history on the home page", () => {
  it("says when, what and how much, with a plus or a minus", () => {
    const vm = xpHistoryView(
      [
        line(),
        line({
          reason: "mission_failed",
          delta: -21,
          applied: -21,
          at: new Date(2026, 11, 2, 21, 5).toISOString(),
        }),
        line({ reason: "daily_set", delta: 30, applied: 30, at: "2026-11-20T03:00:00+00:00" }),
      ],
      true,
      NOW,
    );
    expect(vm.rows.map((r) => [r.when, r.text, r.deltaText, r.kind])).toEqual([
      ["Hôm nay 08:15", "Đạt nhiệm vụ", "+70", "gain"],
      ["Hôm qua 21:05", "Chưa đạt nhiệm vụ", "−21", "loss"],
      [whenText("2026-11-20T03:00:00+00:00", NOW), "Đủ ba nhiệm vụ trong ngày", "+30", "gain"],
    ]);
    expect(vm.rows[2]?.when).toMatch(/^20\/11 \d\d:\d\d$/);
    expect(vm.totalText).toBe("+100 XP, −21 XP trong 3 dòng gần nhất");
    expect(vm.more).toBe(true);
  });

  it("is a table with a button for older lines", () => {
    const more = vi.fn();
    const root = document.createElement("div");
    root.append(...xpHistoryBody(xpHistoryView([line(), line({ applied: 0 })], true, NOW), more));
    expect([...root.querySelectorAll("th")].map((th) => th.textContent)).toEqual([
      "Lúc",
      "Việc",
      "XP",
    ]);
    expect(root.querySelectorAll("tbody tr")).toHaveLength(2);
    expect(root.querySelector("tbody tr")?.className).toContain("gain");
    (root.querySelector("[data-testid=load-more]") as HTMLButtonElement).click();
    expect(more).toHaveBeenCalledOnce();
    // nothing older: no button; nothing at all: a sentence instead of an empty table
    const last = document.createElement("div");
    last.append(...xpHistoryBody(xpHistoryView([line()], false, NOW), more));
    expect(last.querySelector("[data-testid=load-more]")).toBeNull();
    const none = document.createElement("div");
    none.append(...xpHistoryBody(xpHistoryView([], false, NOW)));
    expect(none.querySelector("table")).toBeNull();
    expect(none.textContent).toContain("Chưa có dòng nào");
  });

  it("a time that cannot be read shows nothing rather than nonsense", () => {
    expect(whenText("not a date", NOW)).toBe("");
  });
});

describe("XP per day", () => {
  it("draws gains above the line and losses below it, on one scale", () => {
    const chart = xpChart([day(1, 100, 0), day(2, 0, 50), day(3, 50, 50)]);
    expect([chart.top, chart.bottom, chart.empty]).toEqual([100, 50, false]);
    const [first, second, third] = chart.bars;
    // twice the XP, twice the bar; a loss hangs from the zero line
    expect(first?.up.height).toBeCloseTo(2 * (third?.up.height ?? 0));
    expect(first?.up.y).toBeCloseTo(chart.zeroY - (first?.up.height ?? 0));
    expect(second?.down.y).toBe(chart.zeroY);
    expect(second?.down.height).toBeCloseTo(third?.down.height ?? 0);
    expect([first?.down.height, second?.up.height]).toEqual([0, 0]);
    expect(third?.today).toBe(true);
    expect(third?.label).toBe("3");
    expect(second?.title).toBe("02/12: 0 XP, −50 XP");
  });

  it("a day with a little XP still shows, and days without any leave the line alone", () => {
    const chart = xpChart([day(1, 1000, 0), day(2, 1, 0), day(3)]);
    expect(chart.bars[1]?.up.height).toBeGreaterThanOrEqual(2);
    expect(chart.bars[2]?.up.height).toBe(0);
    expect(xpChart([day(1), day(2)]).empty).toBe(true);
  });
});

describe("the level beside it", () => {
  it("is drawn on the bands A1…C2, at least two of them", () => {
    const chart = levelChart([day(1, 0, 0, 120), day(2, 0, 0, null), day(3, 0, 0, 150)]);
    expect(chart?.bands.map((b) => b.name)).toEqual(["A2", "B1"]);
    expect(chart?.points).toHaveLength(2); // the unmeasured day has no point
    const [early, late] = chart?.points ?? [];
    expect(late?.y).toBeLessThan(early?.y ?? 0); // higher level, higher on the page
    expect(late?.today).toBe(true);
    expect(chart?.path.startsWith("M")).toBe(true);
  });

  it("widens to the bands the learner crossed, and stays inside the scale", () => {
    const crossed = levelChart([day(1, 0, 0, 90), day(2, 0, 0, 310)]);
    expect(crossed?.bands.map((b) => b.name)).toEqual(["A1", "A2", "B1", "B2"]);
    const top = levelChart([day(1, 0, 0, 590)]);
    expect(top?.bands.map((b) => b.name)).toEqual(["C1", "C2"]);
    expect(levelChart([day(1), day(2)])).toBeNull();
  });

  it("is summed up in words", () => {
    const vm = progressView([day(1, 70, 21, 120), day(2, 40, 0, 132)]);
    expect(vm.xpText).toBe("2 ngày qua: +110 XP, −21 XP");
    expect(vm.levelText).toBe("Hiện tại: A2 · 132 điểm (+12 trong 2 ngày)");
    expect(progressView([day(1, 10, 0)]).levelText).toContain("đang được đo");
  });

  it("both charts share their days; an unmeasured learner gets the XP chart only", () => {
    const root = document.createElement("div");
    root.append(...progressBody(progressView([day(1, 70, 21, 120), day(2, 40, 0, 132)])));
    expect(root.querySelectorAll("svg.progress-chart")).toHaveLength(2);
    expect(root.querySelector("svg.xp")?.getAttribute("aria-label")).toContain("01/12: +70 XP");
    expect(root.querySelectorAll("svg.level .band-name")).toHaveLength(2);
    expect(root.querySelectorAll("svg.xp rect.gain")).toHaveLength(2);
    expect(root.querySelectorAll("svg.xp rect.loss")).toHaveLength(1);
    const xpOnly = document.createElement("div");
    xpOnly.append(...progressBody(progressView([day(1, 70, 0), day(2)])));
    expect(xpOnly.querySelectorAll("svg.progress-chart")).toHaveLength(1);
  });
});

describe("home", () => {
  const profile = {
    id: "p1",
    name: "Kiệt",
    kind: "adult",
    occupation: "",
    interests: "",
    dailyGoalMin: 10,
    cefr: "A2",
    createdAt: "2026-11-30T10:00:00+00:00",
  };
  const lesson = {
    id: "l1",
    profileId: "p1",
    startedAt: "2026-12-03T01:00:00+00:00",
    endedAt: null,
    durationS: 600,
    status: "evaluated",
    learnerTurns: 12,
    learnerSeconds: 90,
    recap: "",
    cefr: "A2",
    overall: 35,
    focusVi: ["Luyện thì quá khứ đơn"],
    parts: { fluency: 41.6, accuracy: 20, comprehension: 60, unknown_part: 99 },
  };
  const game = { level: 2, xp: 30, xpNeeded: 660, streak: 1, bestStreak: 1 };
  const answer = homeSchema.parse({
    profile,
    recentLessons: [lesson],
    totalLessons: 3,
    game,
    progress: [day(2, 70, 21, 120), day(3, 40, 0, 132)],
    ledger: [line(), line({ reason: "mission_failed", delta: -21, applied: -21 })],
    ledgerMore: true,
    dayXp: 40,
    dayXpCap: 400,
  });
  const handlers = () => ({
    onStart: vi.fn(),
    onStartTopic: vi.fn(),
    onSkipTopic: vi.fn(),
    onOpenLesson: vi.fn(),
    onSeeAll: vi.fn(),
    onRetry: vi.fn(),
    onMoreXp: vi.fn(),
  });

  it("shows the charts, the XP history and the last lesson's score part by part", () => {
    const vm = homeView(answer, NOW, null);
    expect(vm.progress?.xpText).toBe("2 ngày qua: +110 XP, −21 XP");
    expect(vm.xpHistory?.rows).toHaveLength(2);
    expect(vm.last?.parts).toEqual([
      { key: "fluency", label: "Trôi chảy", value: 41.6 },
      { key: "accuracy", label: "Chính xác", value: 20 },
      { key: "comprehension", label: "Hiểu ý", value: 60 },
    ]);
    const root = document.createElement("div");
    const on = handlers();
    renderHome(root, vm, on);
    expect(root.querySelectorAll("[data-testid=progress] svg.progress-chart")).toHaveLength(2);
    const bars = root.querySelectorAll("[data-testid=last-parts] .meter");
    expect([...bars].map((b) => b.textContent)).toEqual(["Trôi chảy42", "Chính xác20", "Hiểu ý60"]);
    (root.querySelector("[data-testid=xp-book] [data-testid=load-more]") as HTMLElement).click();
    expect(on.onMoreXp).toHaveBeenCalledOnce();
  });

  it("an older server, or a learner before the first lesson, gets no empty charts", () => {
    const { parts: _parts, ...plain } = lesson; // a server from before the parts were sent
    const old = homeSchema.parse({ profile, recentLessons: [plain], totalLessons: 3, game });
    const vm = homeView(old, NOW, null);
    expect([vm.progress, vm.last?.parts]).toEqual([null, []]);
    expect(vm.xpHistory?.rows).toEqual([]);
    const fresh = homeView(
      homeSchema.parse({ profile, recentLessons: [], totalLessons: 0, game, progress: [day(3)] }),
      NOW,
      null,
    );
    expect([fresh.progress, fresh.xpHistory]).toEqual([null, null]);
  });
});
