import { describe, expect, it } from "vitest";
import type { Badge } from "../../src/api/schemas";
import { badgeGroups, badgesView, familyCard, renderBadges } from "../../src/pages/badges";

const tier = (n: number, goal: number, earnedAt: string | null = null): Badge => ({
  id: `lessons_${goal}`,
  titleVi: `Chăm học · ${["A1 Cánh đồng", "A2 Thị trấn", "B1 Đồi rừng"][n]}`,
  descriptionVi: `${goal} buổi học đạt chuẩn`,
  icon: "📚",
  earnedAt,
  xp: [20, 40, 70][n],
  family: "lessons",
  tier: n,
  tierName: ["A1 · Cánh đồng", "A2 · Thị trấn", "B1 · Đồi rừng"][n],
  goal,
  group: "Chăm chỉ",
});
const lessons = [tier(0, 10, "2026-12-01T00:00:00Z"), tier(1, 50), tier(2, 100)];

describe("tiered badges", () => {
  it("shows the land reached and the way to the next one", () => {
    const card = familyCard(lessons, 23);
    expect(card.title).toBe("Chăm học");
    expect([card.tier, card.tierText]).toEqual([0, "A1 · Cánh đồng"]);
    expect(card.goalText).toBe("A2 · Thị trấn: 50 buổi học đạt chuẩn · +40 XP");
    expect([card.nextName, card.nextText, card.nextXp]).toEqual([
      "A2 · Thị trấn",
      "50 buổi học đạt chuẩn",
      40,
    ]);
    expect([card.progressText, card.percent]).toEqual(["23/50", 46]);
    expect(card.steps.map((s) => s.earned)).toEqual([true, false, false]);
  });

  it("says so once the last tier is earned, and before the first one", () => {
    const done = lessons.map((b) => ({ ...b, earnedAt: "2026-12-01T00:00:00Z" }));
    expect(familyCard(done, 130)).toMatchObject({ tier: 2, progressText: "", percent: 100 });
    const none = familyCard([tier(0, 10), tier(1, 50), tier(2, 100)], 1.25);
    expect([none.tier, none.tierText, none.progressText]).toEqual([
      -1,
      "Chưa đạt land nào",
      "1.2/10",
    ]);
  });

  it("groups the families and renders one card each, singles stay tiles", () => {
    const first: Badge = {
      id: "first_lesson",
      titleVi: "Buổi học đầu tiên",
      descriptionVi: "Hoàn thành buổi học đầu tiên",
      icon: "🌱",
      earnedAt: null,
    };
    const groups = badgeGroups(lessons, { lessons: 23 });
    expect(groups.map((g) => [g.title, g.cards.length])).toEqual([["Chăm chỉ", 1]]);
    const game = {
      summary: {
        level: 1,
        xp: 0,
        xpNeeded: 440,
        realm: "A1",
        floors: 10,
        bar: 0,
        barNeeded: 4400,
        full: false,
        streak: 0,
        bestStreak: 0,
        totalXp: 0,
      },
      badges: [first, ...lessons],
      ledger: [],
      quest: null,
      progress: { lessons: 23 },
    };
    const root = document.createElement("div");
    renderBadges(root, badgesView(game as never, new Date(), null), { onRetry: () => undefined });
    expect(root.querySelectorAll(".badge-tile")).toHaveLength(1);
    const card = root.querySelector("[data-family=lessons]") as HTMLElement;
    expect(card.querySelector(".tier-count")?.textContent).toBe("23/50");
    expect(card.querySelectorAll(".tier-step.earned")).toHaveLength(1);
    expect(card.querySelectorAll("svg.land-dot")).toHaveLength(3);
    expect(card.querySelector("svg.land-medal")?.classList.contains("locked")).toBe(false);
    expect(root.textContent).toContain("Đã có 1/4 huy hiệu");
  });
});
