/** XP bar, level, streak and the XP ledger (pure view functions + small renderers). */
import type { GameSummary, LedgerEntry } from "../api/schemas";
import { el } from "./dom";
import { lineIcon } from "./icons";

export interface XpBarView {
  readonly levelText: string;
  readonly xpText: string;
  readonly percent: number;
  readonly streakText: string;
  readonly streakDays: string;
}

export function xpBarView(g: GameSummary): XpBarView {
  const needed = Math.max(1, g.xpNeeded);
  return {
    levelText: `Cấp ${g.level}`,
    xpText: `${g.xp}/${needed} XP`,
    percent: Math.max(0, Math.min(100, Math.round((g.xp / needed) * 100))),
    streakText: g.streak > 0 ? `Chuỗi ${g.streak} ngày` : "",
    streakDays: String(g.streak),
  };
}

export function xpBar(vm: XpBarView, compact = false): HTMLElement {
  const fill = el("span", { class: "xp-fill" });
  fill.style.width = `${vm.percent}%`;
  const children: Node[] = [
    el("span", { class: "xp-level", text: vm.levelText }),
    el(
      "span",
      {
        class: "xp-track",
        role: "progressbar",
        "aria-label": `${vm.levelText}: ${vm.xpText}`,
        "aria-valuemin": "0",
        "aria-valuemax": "100",
        "aria-valuenow": String(vm.percent),
      },
      [fill],
    ),
  ];
  if (!compact) children.push(el("span", { class: "xp-text muted", text: vm.xpText }));
  if (vm.streakText) {
    children.push(el("span", { class: "xp-streak" }, [lineIcon("flame", 16), vm.streakText]));
  }
  return el(
    "div",
    { class: compact ? "xp-bar compact" : "xp-bar", "data-testid": "xp-bar" },
    children,
  );
}

const REASONS: Readonly<Record<string, (d: string) => string>> = {
  lesson_done: () => "Hoàn thành buổi học",
  spoken_minutes: (d) => `Bạn nói ${d} phút`,
  score: (d) => `Điểm buổi học ${d}`,
  mission_done: () => "Hoàn thành nhiệm vụ",
  challenge: (d) => `Điểm thử thách ${d}`,
  first_of_day: () => "Buổi đầu tiên trong ngày",
  streak: (d) => `Chuỗi ${d} ngày liên tiếp`,
  hints: (d) => `Dùng gợi ý ${d} lần`,
  vi_turns: (d) => `Nói tiếng Việt ${d} lượt`,
  old_mistakes: (d) => `Lặp lại lỗi cũ ${d} lần`,
  abandoned: () => "Buổi học chưa đủ 3 phút hoặc 5 lượt nói",
  mission_failed: () => "Chưa đạt nhiệm vụ",
  missed_day: () => "Bỏ lỡ một ngày học",
};

export interface LedgerLine {
  readonly text: string;
  readonly deltaText: string;
  readonly kind: "gain" | "loss" | "none";
  readonly note: string;
}

/** "+20", "−3" (a real minus sign); signs and words carry the meaning, not only the colour. */
export function signed(n: number): string {
  if (n > 0) return `+${n}`;
  if (n < 0) return `−${-n}`;
  return "0";
}

export function ledgerLine(entry: LedgerEntry): LedgerLine {
  const explain = REASONS[entry.reason];
  const kind = entry.applied > 0 ? "gain" : entry.applied < 0 ? "loss" : "none";
  const capped = entry.delta < 0 && entry.applied !== entry.delta;
  return {
    text: explain ? explain(entry.detail) : entry.reason,
    deltaText: signed(entry.applied),
    kind,
    note: capped ? `(luật trừ ${signed(entry.delta)}, XP đã về 0)` : "",
  };
}

export function ledgerTotal(entries: readonly LedgerEntry[]): number {
  return entries.reduce((sum, e) => sum + e.applied, 0);
}

export function ledgerList(entries: readonly LedgerEntry[]): HTMLElement {
  const items = entries.map((e) => {
    const line = ledgerLine(e);
    return el("li", { class: `ledger-line ${line.kind}` }, [
      el("span", { class: "ledger-delta", text: line.deltaText }),
      el("span", { class: "ledger-text", text: line.text }),
      el("span", { class: "ledger-note muted", text: line.note }),
    ]);
  });
  return el("ul", { class: "ledger", "data-testid": "ledger" }, items);
}
