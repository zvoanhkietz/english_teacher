/**
 * Effort: the XP bar, the effort level, the streak and the XP ledger (pure view functions +
 * small renderers). XP says what the learner did, never what they can do (ui/competency.ts).
 */

import type { GameSummary, LedgerEntry } from "../api/schemas";
import { amountEl } from "./amounts";
import { el } from "./dom";
import { nextStageName, stageName } from "./dragon";
import { lineIcon } from "./icons";

export interface XpBarView {
  readonly levelText: string;
  /** The learner's band (A1..C1): which dragon to draw. */
  readonly stage: string;
  /** The short name for the top bar on a phone ("Lv 6"). */
  readonly chipText: string;
  /** The long name, where there is room ("Flyer · Lv 6/10"). */
  readonly title: string;
  readonly xpText: string;
  readonly percent: number;
  readonly streakText: string;
  readonly streakDays: string;
}

/** The XP bar of the learner's dragon stage, climbed level by level ("Flyer · Lv 6/10"). */
export function xpBarView(g: GameSummary): XpBarView {
  const needed = Math.max(1, g.barNeeded);
  const name = `${stageName(g.realm)} · Lv ${g.level}/${g.floors}`;
  const next = nextStageName(g.realm);
  const waiting = next ? `chờ thi lên ${next}` : "rồng đã trưởng thành";
  const saved = (g.reserve ?? 0) > 0 ? ` · dự trữ +${g.reserve}` : "";
  return {
    levelText: name,
    stage: g.realm,
    chipText: `Lv ${g.level}`,
    title: name,
    xpText: g.full ? `Thanh đầy (${g.bar} XP)${saved} · ${waiting}` : `${g.bar}/${needed} XP`,
    percent: Math.max(0, Math.min(100, Math.round((g.bar / needed) * 100))),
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
        "aria-label": `${vm.title}: ${vm.xpText}`,
        "aria-valuemin": "0",
        "aria-valuemax": "100",
        "aria-valuenow": String(vm.percent),
      },
      [fill],
    ),
  ];
  if (!compact) children.push(amountEl("span", { class: "xp-text muted" }, vm.xpText));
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
  // effort rules (server: learner/effort.py)
  mission_done: () => "Đạt nhiệm vụ",
  mission_excellent: () => "Đạt nhiệm vụ xuất sắc",
  mission_complete: () => "Hoàn thành nhiệm vụ (nửa XP)",
  mission_failed: () => "Chưa đạt nhiệm vụ",
  mission_abandoned: () => "Bỏ dở nhiệm vụ",
  free_practice: (d) => (d ? `Nói tự do ${d} phút` : "Nói tự do"),
  daily_set: () => "Đủ ba nhiệm vụ trong ngày",
  weekly_quest: () => "Hoàn thành nhiệm vụ tuần",
  weekly_missed: () => "Tuần trước chưa xong nhiệm vụ tuần",
  missed_days: (d) => `Tuần trước thiếu ${d || "vài"} ngày học đã cam kết`,
  migrated: () => "Chuyển sang thanh XP của rồng",
  // XP given back by hand, its detail says why (a lesson lost to a fault of the app)
  refund: (d) => (d ? `Hoàn XP: ${d}` : "Hoàn XP"),
  // its detail: the reserve the old bar held, moved into the new one (not earned again)
  breakthrough_passed: (d) =>
    d ? `Rồng lớn thêm một giai đoạn (mang sang ${d} XP dự trữ)` : "Rồng lớn thêm một giai đoạn",
  breakthrough_failed: () => "Chưa qua bài thi lên giai đoạn mới",
  checkpoint_passed: () => "Qua bài kiểm tra kỹ năng",
  checkpoint_failed: () => "Chưa qua bài kiểm tra kỹ năng",
  placement_done: () => "Hoàn thành bài xếp lớp",
  badge: (d) => (d ? `Huy hiệu ${d}` : "Đạt huy hiệu mới"),
  final_passed: () => "Đạt bài thi cuối khoá",
  final_failed: () => "Chưa đạt bài thi cuối khoá",
  // rules of the old ledger: still shown for lessons from before
  lesson_done: () => "Hoàn thành buổi học",
  spoken_minutes: (d) => `Bạn nói ${d} phút`,
  score: (d) => `Điểm buổi học ${d}`,
  challenge: (d) => `Điểm thử thách ${d}`,
  first_of_day: () => "Buổi đầu tiên trong ngày",
  streak: (d) => `Chuỗi ${d} ngày liên tiếp`,
  hints: (d) => `Dùng gợi ý ${d} lần`,
  vi_turns: (d) => `Nói tiếng Việt ${d} lượt`,
  old_mistakes: (d) => `Lặp lại lỗi cũ ${d} lần`,
  abandoned: () => "Buổi học chưa đủ 3 phút hoặc 5 lượt nói",
  missed_day: () => "Bỏ lỡ một ngày học",
};
/** A reason this app does not know (a newer server): still a sentence, never a code. */
const OTHER_REASON = "Thay đổi XP khác";
/** Added by the server to a line the day's XP cap cut (learner/effort.py daily_cap). */
export const DAILY_CAP_MARK = "đủ XP hôm nay";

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
  return {
    text: explain ? explain(entry.detail) : OTHER_REASON,
    deltaText: signed(entry.applied),
    kind,
    note: ledgerNote(entry),
  };
}

/** Why a line moved less than its rule says: the bar was empty or full, or the day's XP. */
function ledgerNote(entry: LedgerEntry): string {
  if (entry.delta < 0 && entry.applied !== entry.delta) {
    return `(luật trừ ${signed(entry.delta)}, thanh XP đã về Lv 1)`;
  }
  if (entry.delta > 0 && entry.applied !== entry.delta) {
    return `(luật cộng ${signed(entry.delta)}, thanh XP và phần dự trữ đã đầy)`;
  }
  if (entry.detail.includes(DAILY_CAP_MARK))
    return "(đã đủ XP hôm nay: phần thêm giảm hoặc không tính)";
  return "";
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
