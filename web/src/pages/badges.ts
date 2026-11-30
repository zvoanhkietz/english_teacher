/** Badges (earned ones bright, the rest dimmed with how to get them) and the XP ledger. */
import type { Game, LedgerEntry } from "../api/schemas";
import { el, replaceChildren } from "../ui/dom";
import { badgeLook, lineIcon } from "../ui/icons";
import { ledgerList, type XpBarView, xpBar, xpBarView } from "../ui/xp";
import { dateText } from "./format";
import { errorBox } from "./profiles";

export interface BadgeTile {
  readonly id: string;
  readonly icon: string;
  readonly title: string;
  readonly description: string;
  readonly earned: boolean;
  readonly when: string;
}

export interface BadgesViewModel {
  readonly state: "loading" | "error" | "ready";
  readonly xp: XpBarView | null;
  readonly countText: string;
  readonly tiles: readonly BadgeTile[];
  readonly ledger: readonly LedgerEntry[];
  readonly bestStreakText: string;
  readonly error: string | null;
}

export function badgesView(game: Game | null, now: Date, error: string | null): BadgesViewModel {
  if (game === null) {
    return {
      state: error ? "error" : "loading",
      xp: null,
      countText: "",
      tiles: [],
      ledger: [],
      bestStreakText: "",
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
      el("strong", { text: t.title }),
      el("span", { class: "muted", text: t.earned ? t.when : t.description }),
    ],
  );
}

export function renderBadges(
  root: HTMLElement,
  vm: BadgesViewModel,
  on: { onRetry: () => void },
): void {
  const children: Node[] = [el("h1", { class: "page-title", text: "Huy hiệu và điểm" })];
  if (vm.state === "loading") children.push(el("p", { class: "muted", text: "Đang tải…" }));
  if (vm.error) children.push(errorBox(vm.error, on.onRetry));
  if (vm.xp) {
    children.push(
      el("section", { class: "sheet" }, [
        xpBar(vm.xp),
        el("p", {
          class: "muted",
          text: [vm.countText, vm.bestStreakText].filter(Boolean).join(" · "),
        }),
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
          text: "Mỗi cấp có thanh XP riêng: bị trừ thì XP giảm nhưng không xuống dưới 0 và không tụt cấp.",
        }),
        ledger,
      ]),
    );
  }
  replaceChildren(root, [
    el("div", { class: "badges-page", "data-testid": "badges-page" }, children),
  ]);
}

/** A round medal with the badge's line icon. */
export function badgeMedal(id: string): HTMLElement {
  const look = badgeLook(id);
  return el("span", { class: `badge-medal ${look.tone}`, "aria-hidden": "true" }, [
    lineIcon(look.icon, 26),
  ]);
}
