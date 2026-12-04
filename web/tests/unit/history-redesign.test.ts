import { describe, expect, it, vi } from "vitest";
import type { Lesson } from "../../src/api/schemas";
import { dayTitle, historyView, renderHistory } from "../../src/pages/history";

const NOW = new Date(2026, 11, 4, 11, 0);
const at = (day: number, h: number, m: number) => new Date(2026, 11, day, h, m).toISOString();
const lesson = (id: string, patch: Partial<Lesson> = {}): Lesson => ({
  id,
  profileId: "p1",
  startedAt: at(4, 10, 23),
  endedAt: null,
  durationS: 120,
  status: "evaluated",
  learnerTurns: 6,
  learnerSeconds: 60,
  recap: "",
  cefr: null,
  overall: 29,
  speaking: null,
  listening: null,
  summaryVi: null,
  focusVi: ["Luyện nói câu quá khứ đơn"],
  parts: {},
  ...patch,
});
const items = [
  lesson("a", {
    missionTitleVi: "Kể chuyện chuyến đi",
    missionType: "story_build",
    xp: -12,
    outcome: "failed",
  }),
  lesson("b", {
    startedAt: at(4, 10, 22),
    status: "skipped",
    overall: null,
    durationS: 29,
    learnerTurns: 0,
    focusVi: [],
  }),
  lesson("c", {
    startedAt: at(3, 23, 25),
    overall: 72,
    xp: 40,
    outcome: "passed",
    missionTitleVi: "Bài xếp lớp",
    exam: true,
  }),
  lesson("d", { startedAt: at(1, 9, 0), overall: 55, xp: 8 }),
];
const data = { items, meta: { total: 30, page: 1, limit: 20 } };
const on = () => ({ onOpenLesson: vi.fn(), onPage: vi.fn(), onRetry: vi.fn() });

describe("history redesign", () => {
  it("names each day plainly", () => {
    expect(dayTitle(at(4, 1, 0), NOW)).toBe("Hôm nay");
    expect(dayTitle(at(3, 23, 0), NOW)).toBe("Hôm qua");
    expect(dayTitle(at(1, 9, 0), NOW)).toBe("Thứ Ba, 01/12");
  });

  it("groups the lessons by day, with how many and how long", () => {
    const vm = historyView(data, NOW, null);
    expect(vm.days.map((d) => [d.title, d.rows.length, d.summary])).toEqual([
      ["Hôm nay", 2, "2 buổi · 2 phút"],
      ["Hôm qua", 1, "1 buổi · 2 phút"],
      ["Thứ Ba, 01/12", 1, "1 buổi · 2 phút"],
    ]);
  });

  it("says what each lesson was and how it went", () => {
    const [a, b] = historyView(data, NOW, null).days[0]?.rows ?? [];
    expect(a).toMatchObject({
      time: "10:23",
      tag: "Nhiệm vụ",
      title: "Kể chuyện chuyến đi",
      outcomeText: "Chưa đạt",
      outcomeTone: "low",
      xpText: "−12 XP",
      scoreTone: "low",
      short: false,
    });
    expect(b).toMatchObject({
      tag: "Nói tự do",
      title: "Nói tự do",
      short: true,
      scoreText: "Không chấm",
    });
    const c = historyView(data, NOW, null).days[1]?.rows[0];
    expect(c).toMatchObject({
      tag: "Kiểm tra",
      outcomeText: "Đạt",
      outcomeTone: "good",
      xpText: "+40 XP",
      scoreTone: "good",
    });
    // played in full, short of the mark: its own word, not "failed"
    const close = lesson("e", { missionTitleVi: "Đoán từ", xp: 20, outcome: "complete" });
    const row = historyView({ ...data, items: [close] }, NOW, null).days[0]?.rows[0];
    expect([row?.outcomeText, row?.outcomeTone]).toEqual(["Hoàn thành", "ok"]);
  });

  it("shows the latest score and how it moved above the chart", () => {
    const trend = [
      { lessonId: "x", startedAt: at(1, 9, 0), overall: 57, speaking: null, listening: null },
      { lessonId: "y", startedAt: at(4, 10, 23), overall: 49, speaking: null, listening: null },
    ];
    const vm = historyView(data, NOW, null, trend);
    expect(vm.latestText).toBe("49");
    expect(vm.changeText).toBe("▼ 8");
    const root = document.createElement("div");
    renderHistory(root, vm, on());
    expect(root.querySelector("[data-testid=trend] .trend-latest")?.textContent).toContain("49");
    expect(root.querySelectorAll("[data-testid=trend] .axis-x span")).toHaveLength(2);
  });

  it("filters the loaded lessons, dropping days left empty", () => {
    const root = document.createElement("div");
    renderHistory(root, historyView(data, NOW, null), on());
    const chip = (label: string) =>
      [...root.querySelectorAll<HTMLButtonElement>(".hist-chip")].find(
        (c) => c.textContent === label,
      ) as HTMLButtonElement;
    const visibleRows = () =>
      [...root.querySelectorAll<HTMLElement>("[data-lesson]")]
        .filter((r) => !r.closest("[hidden]"))
        .map((r) => r.dataset.lesson);
    chip("Nhiệm vụ").click();
    expect(visibleRows()).toEqual(["a", "c"]);
    expect(
      [...root.querySelectorAll<HTMLElement>(".hist-day")].filter((d) => !d.hidden),
    ).toHaveLength(2);
    chip("Được chấm").click();
    expect(visibleRows()).toEqual(["a", "c", "d"]);
    chip("Nói tự do").click();
    expect(visibleRows()).toEqual(["b", "d"]);
  });

  it("opens a lesson and loads older ones", () => {
    const root = document.createElement("div");
    const handlers = on();
    renderHistory(root, historyView(data, NOW, null), handlers);
    (root.querySelector('[data-lesson="c"]') as HTMLButtonElement).click();
    expect(handlers.onOpenLesson).toHaveBeenCalledWith("c");
    (root.querySelector("[data-testid=load-more]") as HTMLButtonElement).click();
    expect(handlers.onPage).toHaveBeenCalledWith(2);
  });
});
