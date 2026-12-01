/** Effort: the XP level, badges (earned ones bright, the rest dimmed) and the XP ledger. */

import type { Game, GameSummary, LedgerEntry } from "../api/schemas";
import { amountEl } from "../ui/amounts";
import { el, replaceChildren } from "../ui/dom";
import { dragonArt, stageName } from "../ui/dragon";
import { badgeLook, lineIcon } from "../ui/icons";
import { infoTip } from "../ui/info-tip";
import { loadMoreButton } from "../ui/load-more";
import { ledgerList, type XpBarView, xpBar, xpBarView } from "../ui/xp";
import { dateText } from "./format";
import { errorBox } from "./profiles";

export const LEDGER_NOTE =
  "XP là điểm nỗ lực: có khi đạt nhiệm vụ, mất khi trượt, bỏ dở hoặc học thiếu ngày đã cam kết. " +
  "Mất XP có thể tụt Lv, nhưng rồng không bao giờ nhỏ lại. Mỗi ngày XP tính đủ tới 250, một nửa tới 400.";

export interface BadgeTile {
  readonly id: string;
  readonly icon: string;
  readonly title: string;
  readonly description: string;
  readonly earned: boolean;
  readonly when: string;
  /** How to earn it, and how far along the learner is (when the app knows). */
  readonly howTo: readonly string[];
}

const STREAK_BADGES: Readonly<Record<string, number>> = { streak_3: 3, streak_7: 7, streak_30: 30 };

/** How to earn a badge: its description, then the progress the app can count. */
export function howToEarn(
  id: string,
  description: string,
  summary: GameSummary,
  earned: boolean,
): readonly string[] {
  const lines = [description];
  if (earned) return [...lines, "Bạn đã có huy hiệu này."];
  const streak = STREAK_BADGES[id];
  if (streak !== undefined) {
    lines.push(`Chuỗi hiện tại: ${summary.streak}/${streak} ngày liên tiếp có buổi học được tính.`);
  }
  const level = /^level_(\d+)$/.exec(id);
  if (level?.[1]) lines.push(`Huy hiệu của thang XP cũ (Lv ${level[1]}).`);
  if (id.startsWith("realm_")) {
    lines.push(`Rồng của bạn: ${stageName(summary.realm)}, Lv ${summary.level}/${summary.floors}.`);
  }
  if (id.startsWith("roadmap_")) lines.push("Xem tiến độ từng kỹ năng ở trang Lộ trình.");
  return lines;
}

export interface BadgesViewModel {
  readonly state: "loading" | "error" | "ready";
  readonly xp: XpBarView | null;
  readonly countText: string;
  readonly tiles: readonly BadgeTile[];
  readonly ledger: readonly LedgerEntry[];
  readonly bestStreakText: string;
  readonly totalText: string;
  /** Older ledger lines are waiting behind "Xem thêm". */
  readonly moreLedger: boolean;
  readonly error: string | null;
}

export function badgesView(
  game: Game | null,
  now: Date,
  error: string | null,
  moreLedger = false,
): BadgesViewModel {
  if (game === null) {
    return {
      state: error ? "error" : "loading",
      xp: null,
      countText: "",
      tiles: [],
      ledger: [],
      bestStreakText: "",
      totalText: "",
      moreLedger: false,
      error,
    };
  }
  const tiles = game.badges.map((b) => ({
    id: b.id,
    icon: b.icon,
    title: b.titleVi,
    description: b.descriptionVi,
    earned: b.earnedAt !== null,
    when: b.earnedAt ? dateText(b.earnedAt, now) : "",
    howTo: howToEarn(b.id, b.descriptionVi, game.summary, b.earnedAt !== null),
  }));
  const earned = tiles.filter((t) => t.earned);
  return {
    state: "ready",
    xp: xpBarView(game.summary),
    countText: `Đã có ${earned.length}/${tiles.length} huy hiệu`,
    // earned first (in the order they came), then the ones still to get
    tiles: [...earned, ...tiles.filter((t) => !t.earned)],
    ledger: game.ledger,
    bestStreakText:
      game.summary.bestStreak > 0 ? `Chuỗi dài nhất: ${game.summary.bestStreak} ngày` : "",
    totalText: `Tổng cộng ${game.summary.totalXp} XP`,
    moreLedger: moreLedger && game.ledger.length > 0,
    error,
  };
}

function tile(t: BadgeTile): HTMLElement {
  return el(
    "div",
    {
      class: t.earned ? "badge-tile earned" : "badge-tile",
      "data-badge": t.id,
      "aria-label": `${t.title}${t.earned ? ", đã đạt" : ", chưa đạt"}`,
    },
    [
      badgeMedal(t.id),
      el("span", { class: "badge-title" }, [
        el("strong", { text: t.title }),
        infoTip(`Cách đạt huy hiệu ${t.title}`, t.howTo),
      ]),
      el("span", { class: "muted", text: t.earned ? t.when : t.description }),
    ],
  );
}

export function renderBadges(
  root: HTMLElement,
  vm: BadgesViewModel,
  on: { onRetry: () => void; onMore?: () => void },
): void {
  const children: Node[] = [el("h1", { class: "page-title", text: "Huy hiệu và điểm" })];
  if (vm.state === "loading") children.push(el("p", { class: "muted", text: "Đang tải…" }));
  if (vm.error) children.push(errorBox(vm.error, on.onRetry));
  if (vm.xp) {
    children.push(
      el("section", { class: "sheet" }, [
        xpBar(vm.xp),
        amountEl(
          "p",
          { class: "muted" },
          [vm.totalText, vm.countText, vm.bestStreakText].filter(Boolean).join(" · "),
        ),
      ]),
    );
    children.push(
      el("section", { class: "sheet" }, [
        el("div", { class: "badge-grid", "data-testid": "badges" }, vm.tiles.map(tile)),
      ]),
    );
    const ledger =
      vm.ledger.length > 0
        ? ledgerList(vm.ledger)
        : el("p", { class: "muted", text: "Chưa có điểm nào. Học buổi đầu tiên để nhận XP." });
    children.push(
      el("section", { class: "sheet" }, [
        el("h2", { class: "section-title", text: "Sổ điểm" }),
        el("p", {
          class: "muted",
          text: LEDGER_NOTE,
        }),
        ledger,
        ...(vm.moreLedger && on.onMore ? [loadMoreButton(on.onMore)] : []),
      ]),
    );
  }
  replaceChildren(root, [
    el("div", { class: "badges-page", "data-testid": "badges-page" }, children),
  ]);
}

/** A round medal with the badge's line icon (a dragon stage: its drawing). */
export function badgeMedal(id: string): HTMLElement {
  const look = badgeLook(id);
  const stage = /^realm_([A-C][12])$/.exec(id)?.[1];
  return el("span", { class: `badge-medal ${look.tone}`, "aria-hidden": "true" }, [
    stage ? dragonArt(stage, 40) : lineIcon(look.icon, 26),
  ]);
}
