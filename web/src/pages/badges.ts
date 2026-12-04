/**
 * Effort: the XP level, the badges and the XP ledger. Single badges are tiles (earned ones
 * bright); a family of tiered badges is one card. Its tiers are the roadmap's lands (A1 the
 * fields ... C1 the sky): the medal shows the land reached, then the way to the next land and
 * the XP each one pays.
 */

import type { Badge, Game, GameSummary, LedgerEntry } from "../api/schemas";
import { amountEl } from "../ui/amounts";
import { landDot, landMedal, landOf } from "../ui/badge-art";
import { el, replaceChildren } from "../ui/dom";
import { dragonArt, stageName } from "../ui/dragon";
import { badgeLook, lineIcon } from "../ui/icons";
import { infoTip } from "../ui/info-tip";
import { loadMoreButton } from "../ui/load-more";
import { ledgerList, type XpBarView, xpBar, xpBarView } from "../ui/xp";
import { dateText } from "./format";
import { errorBox } from "./profiles";

export const LEDGER_NOTE =
  "XP là điểm nỗ lực: có khi đạt nhiệm vụ (làm đủ mà chưa đạt: nửa XP, một lần), mất khi trượt hoặc " +
  "bỏ dở lần đầu, hay khi học thiếu ngày đã cam kết. Mất XP có thể tụt Lv, nhưng rồng không bao giờ " +
  "nhỏ lại. Mỗi ngày XP tính đủ tới 250, một nửa tới 400. Thanh đầy vẫn giữ thêm tới 30% làm dự trữ.";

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

export interface TierStep {
  readonly id: string;
  readonly name: string;
  readonly goal: number;
  readonly xp: number;
  readonly earned: boolean;
}

export interface FamilyCard {
  readonly key: string;
  /** the first tier's id: what badgeLook knows the family by */
  readonly lookId: string;
  readonly title: string;
  /** highest tier earned (0 = Đồng), -1 when none yet */
  readonly tier: number;
  readonly tierText: string;
  readonly goalText: string;
  /** the next land ("B1 · Đồi rừng"), what it asks and the XP it pays ("" / 0 once all are earned) */
  readonly nextName: string;
  readonly nextText: string;
  readonly nextXp: number;
  /** "23/50", toward the next tier ("" once the last tier is earned) */
  readonly progressText: string;
  readonly percent: number;
  readonly steps: readonly TierStep[];
}

export interface BadgeGroup {
  readonly title: string;
  readonly cards: readonly FamilyCard[];
}

export interface BadgesViewModel {
  readonly state: "loading" | "error" | "ready";
  readonly xp: XpBarView | null;
  readonly countText: string;
  readonly tiles: readonly BadgeTile[];
  /** the tiered families, by group, in the server's order */
  readonly groups: readonly BadgeGroup[];
  readonly ledger: readonly LedgerEntry[];
  readonly bestStreakText: string;
  readonly totalText: string;
  /** Older ledger lines are waiting behind "Xem thêm". */
  readonly moreLedger: boolean;
  readonly error: string | null;
}

/** "1.5" hours, "23" lessons: whole numbers stay whole. */
function amount(value: number): string {
  return Number.isInteger(value) ? String(value) : value.toFixed(1);
}

export function familyCard(tiers: readonly Badge[], value: number): FamilyCard {
  const steps = tiers.map((b) => ({
    id: b.id,
    name: b.tierName ?? "",
    goal: b.goal ?? 0,
    xp: b.xp ?? 0,
    earned: b.earnedAt !== null,
  }));
  const tier = steps.reduce((best, step, i) => (step.earned ? i : best), -1);
  const next = tiers[tier + 1];
  const first = tiers[0] as Badge;
  const goal = next?.goal ?? 0;
  const shown = Math.min(value, goal);
  return {
    key: first.family ?? first.id,
    lookId: first.id,
    title: (first.titleVi.split(" · ")[0] ?? first.titleVi).trim(),
    tier,
    tierText: tier >= 0 ? (steps[tier]?.name ?? "") : "Chưa đạt land nào",
    goalText: next
      ? `${next.tierName}: ${next.descriptionVi} · +${next.xp} XP`
      : "Đã đạt bậc cao nhất",
    nextName: next?.tierName ?? "",
    nextText: next ? next.descriptionVi : "Đã đạt bậc cao nhất",
    nextXp: next?.xp ?? 0,
    progressText: next ? `${amount(Math.floor(shown * 10) / 10)}/${goal}` : "",
    percent: next ? Math.round((100 * Math.max(0, shown)) / Math.max(1, goal)) : 100,
    steps,
  };
}

export function badgeGroups(
  badges: readonly Badge[],
  progress: Readonly<Record<string, number>>,
): readonly BadgeGroup[] {
  const families = new Map<string, Badge[]>();
  for (const b of badges) {
    const key = b.family ?? b.id;
    families.set(key, [...(families.get(key) ?? []), b]);
  }
  const groups = new Map<string, FamilyCard[]>();
  for (const [key, tiers] of families) {
    const group = tiers[0]?.group ?? "Khác";
    const sorted = [...tiers].sort((a, b) => (a.tier ?? 0) - (b.tier ?? 0));
    groups.set(group, [...(groups.get(group) ?? []), familyCard(sorted, progress[key] ?? 0)]);
  }
  return [...groups].map(([title, cards]) => ({ title, cards }));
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
      groups: [],
      ledger: [],
      bestStreakText: "",
      totalText: "",
      moreLedger: false,
      error,
    };
  }
  const singles = game.badges.filter((b) => !b.family);
  const tiles = singles.map((b) => ({
    id: b.id,
    icon: b.icon,
    title: b.titleVi,
    description: b.descriptionVi,
    earned: b.earnedAt !== null,
    when: b.earnedAt ? dateText(b.earnedAt, now) : "",
    howTo: howToEarn(b.id, b.descriptionVi, game.summary, b.earnedAt !== null),
  }));
  const earned = tiles.filter((t) => t.earned);
  const tierBadges = game.badges.filter((b) => b.family);
  const all = game.badges.length;
  const got = game.badges.filter((b) => b.earnedAt !== null).length;
  return {
    state: "ready",
    xp: xpBarView(game.summary),
    countText: `Đã có ${got}/${all} huy hiệu`,
    // earned first (in the order they came), then the ones still to get
    tiles: [...earned, ...tiles.filter((t) => !t.earned)],
    groups: badgeGroups(tierBadges, game.progress ?? {}),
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

/** One land on the trail: its dot, the goal under it; the XP is in its tooltip. */
function tierStep(step: TierStep, i: number, next: number): HTMLElement {
  const land = landOf(i);
  const state = step.earned ? " earned" : i === next ? " next" : "";
  const item = el(
    "li",
    {
      class: `tier-step${state}`,
      title: `${step.name}: mốc ${step.goal}, +${step.xp} XP${step.earned ? " (đã đạt)" : ""}`,
    },
    [
      landDot(i, 28),
      el("span", { class: "tier-goal", text: String(step.goal) }),
      el("span", { class: "tier-name", text: land.band }),
    ],
  );
  item.style.setProperty("--land", land.ring);
  return item;
}

function familyEl(card: FamilyCard): HTMLElement {
  const bar = el("div", {
    class: "tier-bar",
    role: "progressbar",
    "aria-valuemin": "0",
    "aria-valuemax": "100",
    "aria-valuenow": String(card.percent),
    "aria-label": `${card.title}: ${card.progressText || "xong"}`,
  });
  bar.style.setProperty("--p", `${card.percent}%`);
  const chip = el("span", {
    class: `tier-chip${card.tier < 0 ? " none" : ""}`,
    text: card.tierText,
  });
  const article = el(
    "article",
    {
      class: "family-card",
      "data-family": card.key,
      "data-tier": String(card.tier),
      "aria-label": `${card.title}, ${card.tierText}`,
    },
    [
      el("div", { class: "family-head" }, [
        el("span", { class: "family-medal" }, [
          landMedal(card.key, Math.max(0, card.tier), 72, card.tier >= 0),
        ]),
        el("span", { class: "family-name" }, [el("strong", { text: card.title }), chip]),
      ]),
      el("p", { class: "family-goal", title: card.goalText }, [
        ...(card.nextName ? [el("span", { class: "family-next", text: card.nextName })] : []),
        el("span", { class: "muted", text: card.nextText }),
      ]),
      ...(card.progressText
        ? [
            el("div", { class: "tier-progress" }, [
              bar,
              el("span", { class: "tier-count", text: card.progressText }),
              el("span", { class: "tier-reward", text: `+${card.nextXp} XP` }),
            ]),
          ]
        : []),
      el(
        "ol",
        { class: "tier-steps", "aria-label": "Các land" },
        card.steps.map((step, i) => tierStep(step, i, card.tier + 1)),
      ),
    ],
  );
  if (card.tier >= 0) article.style.setProperty("--land", landOf(card.tier).ring);
  return article;
}

function groupEls(groups: readonly BadgeGroup[]): HTMLElement[] {
  return groups.map((g) =>
    el("section", { class: "sheet badge-group" }, [
      el("h2", { class: "section-title", text: g.title }),
      el("div", { class: "family-grid", "data-testid": "badge-families" }, g.cards.map(familyEl)),
    ]),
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
        el("h2", { class: "section-title", text: "Cột mốc" }),
        el("div", { class: "badge-grid", "data-testid": "badges" }, vm.tiles.map(tile)),
      ]),
      ...groupEls(vm.groups),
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
export function badgeMedal(
  id: string,
  tier: number | null = null,
  family: string | null = null,
): HTMLElement {
  if (family && tier !== null) {
    return el("span", { class: "family-medal", "aria-hidden": "true" }, [landMedal(family, tier)]);
  }
  const look = badgeLook(id);
  const stage = /^realm_([A-C][12])$/.exec(id)?.[1];
  return el("span", { class: `badge-medal ${look.tone}`, "aria-hidden": "true" }, [
    stage ? dragonArt(stage, 40) : lineIcon(look.icon, 26),
  ]);
}
