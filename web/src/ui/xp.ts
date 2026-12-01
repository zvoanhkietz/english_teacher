/**
 * Effort: the XP bar, the effort level, the streak and the XP ledger (pure view functions +
 * small renderers). XP says what the learner did, never what they can do (ui/competency.ts).
 */
import type { GameSummary, LedgerEntry } from "../api/schemas";
import { el } from "./dom";
import { lineIcon } from "./icons";

export interface XpBarView {
  readonly levelText: string;
  /** The long name, where there is room (the effort level: "Cấp 3"). */
  readonly title: string;
  readonly xpText: string;
  readonly percent: number;
  readonly streakText: string;
  readonly streakDays: string;
}

export function xpBarView(g: GameSummary): XpBarView {
  const needed = Math.max(1, g.xpNeeded);
  return {
    levelText: `Cấp ${g.level}`,
    title: `Cấp ${g.level}`,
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
        "aria-label": `${vm.title}: ${vm.xpText}`,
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
  // effort rules (server: learner/effort.py)
  mission_done: () => "Đạt nhiệm vụ",
  mission_excellent: () => "Đạt nhiệm vụ xuất sắc",
  mission_failed: () => "Chưa đạt nhiệm vụ",
  mission_abandoned: () => "Bỏ dở nhiệm vụ",
  free_practice: (d) => (d ? `Nói tự do ${d} phút` : "Nói tự do"),
  daily_set: () => "Đủ ba nhiệm vụ trong ngày",
  weekly_quest: () => "Hoàn thành nhiệm vụ tuần",
  weekly_missed: () => "Tuần trước chưa xong nhiệm vụ tuần",
  missed_days: (d) => `Tuần trước thiếu ${d || "vài"} ngày học đã cam kết`,
  migrated: (d) => (d ? `Chuyển sang thang cấp mới (cấp ${d})` : "Chuyển sang thang cấp mới"),
  checkpoint_passed: () => "Qua bài kiểm tra lên bậc",
  checkpoint_failed: () => "Chưa qua bài kiểm tra lên bậc",
  placement_done: () => "Hoàn thành bài xếp lớp",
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
    text: explain ? explain(entry.detail) : OTHER_REASON,
    deltaText: signed(entry.applied),
    kind,
    note: capped ? `(luật trừ ${signed(entry.delta)}, XP đã chạm mốc giữ)` : "",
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
