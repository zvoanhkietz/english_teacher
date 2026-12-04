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

const none = {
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
  totalXp: 0,
};

describe("XP", () => {
  it("shows the level bar, the streak and signed numbers", () => {
    const vm = xpBarView({
      ...none,
      level: 4,
      xp: 55,
      xpNeeded: 220,
      realm: "A2",
      floors: 10,
      bar: 700,
      barNeeded: 6600,
      full: false,
      streak: 5,
      bestStreak: 6,
    });
    expect(vm).toEqual({
      levelText: "Fledgling · Lv 4/10",
      chipText: "Lv 4",
      stage: "A2",
      title: "Fledgling · Lv 4/10",
      xpText: "700/6600 XP",
      percent: 11,
      streakText: "Chuỗi 5 ngày",
      streakDays: "5",
    });
    expect(xpBarView(none).streakText).toBe("");
    const bar = xpBar(vm);
    expect(bar.querySelector('[role="progressbar"]')?.getAttribute("aria-label")).toBe(
      "Fledgling · Lv 4/10: 700/6600 XP",
    );
    expect(bar.querySelector('[role="progressbar"]')?.getAttribute("aria-valuenow")).toBe("11");
    const full = xpBarView({ ...none, level: 10, bar: 6600, full: true });
    expect([full.xpText, full.percent]).toEqual(["Thanh đầy (6600 XP) · chờ thi lên Flyer", 100]);
    const saved = xpBarView({ ...none, level: 10, bar: 6600, full: true, reserve: 350 });
    expect(saved.xpText).toBe("Thanh đầy (6600 XP) · dự trữ +350 · chờ thi lên Flyer");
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
    expect(floored.note).toBe("(luật trừ −15, thanh XP đã về Lv 1)");
    const topped = ledgerLine(entry({ reason: "mission_done", delta: 70, applied: 30 }));
    expect(topped.note).toBe("(luật cộng +70, thanh XP và phần dự trữ đã đầy)");
    const capped = entry({
      reason: "mission_done",
      detail: "80/65 · đủ XP hôm nay",
      delta: 25,
      applied: 25,
    });
    expect(ledgerLine(capped).note).toBe("(đã đủ XP hôm nay: phần thêm giảm hoặc không tính)");
    expect(ledgerLine(entry({ reason: "abandoned", delta: -10, applied: 0 })).kind).toBe("none");
    // a reason from a newer server is still a sentence, never a code
    expect(ledgerLine(entry({ reason: "new_rule" })).text).toBe("Thay đổi XP khác");
    const list = ledgerList([entry({}), entry({ reason: "streak", detail: "4", delta: 20 })]);
    expect(list.textContent).toContain("Chuỗi 4 ngày liên tiếp");
    expect(ledgerTotal([entry({}), entry({ applied: -5 })])).toBe(15);
  });

  it("names every rule of the effort ledger", () => {
    const text = (reason: string, detail = "") => ledgerLine(entry({ reason, detail })).text;
    expect([
      text("mission_done", "72/65"),
      text("mission_excellent"),
      text("mission_complete", "60/75"),
      text("mission_failed"),
      text("mission_abandoned"),
      text("free_practice", "2,5"),
      text("daily_set"),
      text("weekly_quest"),
      text("weekly_missed"),
      text("missed_days", "3"),
      text("migrated", "3→2"),
      text("breakthrough_passed"),
      text("breakthrough_passed", "350"),
    ]).toEqual([
      "Đạt nhiệm vụ",
      "Đạt nhiệm vụ xuất sắc",
      "Hoàn thành nhiệm vụ (nửa XP)",
      "Chưa đạt nhiệm vụ",
      "Bỏ dở nhiệm vụ",
      "Nói tự do 2,5 phút",
      "Đủ ba nhiệm vụ trong ngày",
      "Hoàn thành nhiệm vụ tuần",
      "Tuần trước chưa xong nhiệm vụ tuần",
      "Tuần trước thiếu 3 ngày học đã cam kết",
      "Chuyển sang thanh XP của rồng",
      "Rồng lớn thêm một giai đoạn",
      "Rồng lớn thêm một giai đoạn (mang sang 350 XP dự trữ)",
    ]);
    const lost = ledgerLine(entry({ reason: "mission_abandoned", delta: -35, applied: -35 }));
    expect([lost.deltaText, lost.kind]).toEqual(["−35", "loss"]);
  });

  it("tells the learner what a week short of the commitment cost", () => {
    const game = { ...none, bestStreak: 2 };
    expect(checkinMessage({ changes: [], game })).toBeNull();
    const days = entry({ reason: "missed_days", detail: "4", delta: -160, applied: -140 });
    const quest = entry({ reason: "weekly_missed", delta: -100, applied: 0 });
    expect(checkinMessage({ changes: [days, quest], game })).toBe(
      "Tuần trước bạn học thiếu 4 ngày so với cam kết: −140 XP. " +
        "Tuần này làm đủ nhiệm vụ để lấy lại nhé!",
    );
    const zero = checkinMessage({ changes: [{ ...quest }], game });
    expect(zero).toContain("Tuần trước bạn chưa xong nhiệm vụ tuần");
    expect(zero).toContain("XP đã ở mốc giữ");
  });
});

describe("badges page and lesson XP", () => {
  const game: Game = {
    summary: {
      level: 2,
      xp: 30,
      xpNeeded: 170,
      realm: "A2",
      floors: 10,
      bar: 700,
      barNeeded: 6600,
      full: false,
      streak: 1,
      bestStreak: 3,
      totalXp: 180,
    },
    quest: null,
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
        parts: {},
      },
      turns: [],
      mistakes: [],
      metrics: null,
      report: null,
      mission: null,
      xp: [entry({}), entry({ reason: "hints", detail: "1", delta: -3, applied: -3 })],
      badges: [game.badges[1] as Game["badges"][number]],
      evidence: [],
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
