import { describe, expect, it } from "vitest";
import type { Game, LedgerEntry } from "../../src/api/schemas";
import { checkinMessage } from "../../src/coach";
import { badgesView, renderBadges } from "../../src/pages/badges";
import { lessonDetailView, renderLessonDetail } from "../../src/pages/lesson-detail";
import { ledgerLine, ledgerList, ledgerTotal, signed, xpBar, xpBarView } from "../../src/ui/xp";

const entry = (patch: Partial<LedgerEntry>): LedgerEntry => ({
  lessonId: "l1",
  reason: "lesson_done",
  detail: "",
  delta: 20,
  applied: 20,
  levelAfter: 1,
  xpAfter: 20,
  at: "2026-12-01T10:00:00Z",
  ...patch,
});

describe("XP", () => {
  it("shows the level bar, the streak and signed numbers", () => {
    const vm = xpBarView({ level: 4, xp: 55, xpNeeded: 220, streak: 5, bestStreak: 6 });
    expect(vm).toEqual({
      levelText: "Cấp 4",
      xpText: "55/220 XP",
      percent: 25,
      streakText: "Chuỗi 5 ngày",
      streakDays: "5",
    });
    expect(xpBarView({ level: 1, xp: 0, xpNeeded: 100, streak: 0, bestStreak: 0 }).streakText).toBe(
      "",
    );
    const bar = xpBar(vm);
    expect(bar.querySelector('[role="progressbar"]')?.getAttribute("aria-valuenow")).toBe("25");
    expect(xpBar(vm, true).querySelector(".xp-text")).toBeNull();
    expect([signed(5), signed(-3), signed(0)]).toEqual(["+5", "−3", "0"]);
  });

  it("explains each ledger line in Vietnamese, including a penalty that hit 0", () => {
    expect(ledgerLine(entry({ reason: "hints", detail: "3", delta: -9, applied: -9 }))).toEqual({
      text: "Dùng gợi ý 3 lần",
      deltaText: "−9",
      kind: "loss",
      note: "",
    });
    const floored = ledgerLine(entry({ reason: "missed_day", delta: -15, applied: -4 }));
    expect(floored.note).toBe("(luật trừ −15, XP đã về 0)");
    expect(ledgerLine(entry({ reason: "abandoned", delta: -10, applied: 0 })).kind).toBe("none");
    expect(ledgerLine(entry({ reason: "new_rule" })).text).toBe("new_rule");
    const list = ledgerList([entry({}), entry({ reason: "streak", detail: "4", delta: 20 })]);
    expect(list.textContent).toContain("Chuỗi 4 ngày liên tiếp");
    expect(ledgerTotal([entry({}), entry({ applied: -5 })])).toBe(15);
  });

  it("tells the learner what missed days cost", () => {
    const game = { level: 1, xp: 0, xpNeeded: 100, streak: 0, bestStreak: 2 };
    expect(checkinMessage({ changes: [], game })).toBeNull();
    const zero = entry({ reason: "missed_day", delta: -15, applied: 0 });
    expect(checkinMessage({ changes: [zero], game })).toContain("XP của cấp này đã ở 0");
  });
});

describe("badges page and lesson XP", () => {
  const game: Game = {
    summary: { level: 2, xp: 30, xpNeeded: 140, streak: 1, bestStreak: 3 },
    badges: [
      {
        id: "streak_3",
        titleVi: "Chuỗi 3 ngày",
        descriptionVi: "3 ngày",
        icon: "🔥",
        earnedAt: null,
      },
      {
        id: "first_lesson",
        titleVi: "Buổi đầu",
        descriptionVi: "x",
        icon: "🌱",
        earnedAt: "2026-12-01T10:00:00Z",
      },
    ],
    ledger: [entry({})],
  };

  it("puts earned badges first and dims the rest", () => {
    const vm = badgesView(game, new Date(2026, 11, 2), null);
    expect(vm.countText).toBe("Đã có 1/2 huy hiệu");
    expect(vm.bestStreakText).toBe("Chuỗi dài nhất: 3 ngày");
    expect(vm.tiles.map((t) => [t.id, t.earned])).toEqual([
      ["first_lesson", true],
      ["streak_3", false],
    ]);
    const root = document.createElement("div");
    renderBadges(root, vm, { onRetry: () => undefined });
    expect(root.querySelectorAll(".badge-tile.earned")).toHaveLength(1);
    expect(root.querySelector("[data-badge=streak_3]")?.textContent).toContain("3 ngày");
    expect(root.querySelector("[data-testid=ledger]")).not.toBeNull();
    expect(badgesView(null, new Date(), "x").state).toBe("error");
  });

  it("the lesson report lists its XP and the badges it earned", () => {
    const detail = {
      lesson: {
        id: "l1",
        profileId: "p1",
        startedAt: "2026-12-01T10:00:00Z",
        endedAt: null,
        durationS: 300,
        status: "evaluated" as const,
        learnerTurns: 5,
        learnerSeconds: 60,
        recap: "",
        cefr: null,
        overall: null,
        speaking: null,
        listening: null,
        summaryVi: null,
        focusVi: [],
      },
      turns: [],
      mistakes: [],
      metrics: null,
      report: null,
      mission: null,
      xp: [entry({}), entry({ reason: "hints", detail: "1", delta: -3, applied: -3 })],
      badges: [game.badges[1] as Game["badges"][number]],
    };
    const root = document.createElement("div");
    const noop = () => undefined;
    renderLessonDetail(root, lessonDetailView(detail, new Date(), null), {
      onBack: noop,
      onStart: noop,
      onRetry: noop,
      onRegrade: noop,
      onHome: noop,
    });
    const block = root.querySelector("[data-testid=lesson-xp]");
    expect(block?.textContent).toContain("Điểm kinh nghiệm: +17 XP");
    expect(root.querySelector("[data-testid=new-badges]")?.textContent).toContain("Buổi đầu");
  });
});
