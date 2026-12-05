/**
 * Exams on the home page: the placement test for a learner who is not placed yet, and the
 * breakthrough into the next band (a full XP bar and six skills far enough into the band).
 * Also what to say when a skill is sinking. Pure view functions + small renderers (server: learner/checkpoint.py).
 */

import type { Breakthrough, Checkin, Exams, GameSummary } from "../api/schemas";
import { amountEl } from "./amounts";
import { skillLabel } from "./competency";
import { el } from "./dom";
import { dragonArt, stageName } from "./dragon";
import { lineIcon } from "./icons";

/** Mirrors server/src/tutor/learner/effort.py and checkpoint.py (shown before the exam opens). */
export const PLACEMENT_XP = 100;
export const BREAKTHROUGH_XP = 400;
export const BREAKTHROUGH_FAIL_PERCENT = 30;
export const RETRY_DAYS = 3;

/** A mission of one of these kinds is played under exam conditions. */
export function isExamKind(kind: string): boolean {
  return ["checkpoint", "placement", "final", "breakthrough"].includes(kind);
}

/** "2026-12-04" -> "04/12" (the text is returned as it is when it is not a date). */
export function shortDate(iso: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  return match ? `${match[3]}/${match[2]}` : iso;
}

export interface PlacementCardView {
  readonly title: string;
  readonly lines: readonly string[];
  readonly xpText: string;
  readonly button: string;
}

/** The card for a learner who is not placed yet; null when there is no placement test to take. */
export function placementCardView(exams: Exams | null): PlacementCardView | null {
  if (!exams?.placement) return null;
  return {
    title: "Bài xếp lớp",
    lines: [
      "Khoảng 8 phút: hỏi đáp, đọc theo, nghe một câu chuyện, rồi nói về một ngày bạn nhớ rõ.",
      "Không có đạt hay trượt: bài này đo trình độ của bạn ở từng kỹ năng.",
      "Như một bài kiểm tra: khung chat đóng, không có gợi ý.",
    ],
    xpText: `+${PLACEMENT_XP} XP`,
    button: "Làm bài xếp lớp",
  };
}

export function placementCard(vm: PlacementCardView, onStart: () => void): HTMLElement {
  const start = el(
    "button",
    { class: "primary", type: "button", "data-testid": "placement-start" },
    [lineIcon("flag", 18), el("span", { text: vm.button })],
  );
  start.addEventListener("click", onStart);
  return el("section", { class: "sheet placement-card", "data-testid": "placement" }, [
    el("header", { class: "card-head" }, [
      el("span", { class: "icon-badge violet" }, [lineIcon("flag", 18)]),
      el("h2", { class: "section-title", text: vm.title }),
      amountEl("span", { class: "today-xp" }, vm.xpText),
    ]),
    el(
      "ul",
      { class: "placement-lines" },
      vm.lines.map((line) => el("li", { text: line })),
    ),
    start,
  ]);
}

export interface ReadyLine {
  readonly skill: string;
  readonly text: string;
  readonly ready: boolean;
}

export interface BreakthroughView {
  readonly title: string;
  /** The dragon now and the one it grows into (A1..C1). */
  readonly from: string;
  readonly to: string;
  readonly open: boolean;
  /** "Thanh XP A2: đầy" or "Thanh XP A2: 3200/6600 XP". */
  readonly xpText: string;
  readonly xpFull: boolean;
  /** "Kỹ năng đủ ngưỡng: 4/6". */
  readonly skillsText: string;
  readonly skillsReady: boolean;
  /** The skills that are not there yet, with what they have and need. */
  readonly missing: readonly ReadyLine[];
  readonly button: string;
  readonly note: string;
  /** Where the radar draws the threshold ring (points), or null. */
  readonly threshold: number | null;
}

/** The XP condition: the bar full, or not needed because they already speak a level above. */
function xpLine(way: Breakthrough, bar: string): string {
  if (way.xpFull) return "Thanh XP: đầy";
  if (way.ahead) return "Bạn đang nói ở mức cao hơn: được thi sớm, không cần đầy thanh XP";
  return `Thanh XP: ${bar}`;
}

/** The way into the next band; null at the top (or with nothing from the server). */
export function breakthroughView(
  exams: Exams | null,
  game: GameSummary | null,
): BreakthroughView | null {
  const way = exams?.breakthrough;
  if (!way) return null;
  const ready = way.skills.filter((s) => s.ready).length;
  const realm = game?.realm ?? "";
  const bar = game ? `${game.bar}/${game.barNeeded} XP` : "chưa có";
  const waiting = way.retryOn !== null && !way.open;
  return {
    title: `Thi lên ${stageName(way.toBand)}`,
    from: realm || "A1",
    to: way.toBand,
    open: way.open,
    xpText: xpLine(way, bar),
    xpFull: way.xpFull || way.ahead,
    skillsText: `Kỹ năng đủ ngưỡng: ${ready}/${way.skills.length}`,
    skillsReady: way.skillsReady,
    missing: way.skills
      .filter((s) => !s.ready)
      .map((s) => ({
        skill: s.skill,
        text: `${skillLabel(s.skill)} ${s.measured ? s.points : "đang đo"}/${s.needed}`,
        ready: false,
      })),
    button: way.open
      ? "Vào thi"
      : waiting
        ? `Thi lại từ ${shortDate(way.retryOn ?? "")}`
        : "Chưa mở",
    note:
      `Đạt: rồng lớn thành ${stageName(way.toBand)}, cả sáu kỹ năng mở ${way.toBand}, +${BREAKTHROUGH_XP} XP vào thanh mới. ` +
      `Trượt: mất ${BREAKTHROUGH_FAIL_PERCENT}% thanh XP, thi lại sau ${RETRY_DAYS} ngày.`,
    threshold: way.skills[0]?.needed ?? null,
  };
}

function checkLine(done: boolean, text: string): HTMLElement {
  return el("li", { class: done ? "way-check is-done" : "way-check" }, [
    lineIcon(done ? "check" : "target", 16),
    amountEl("span", {}, text),
  ]);
}

/** The breakthrough card: what is still missing, and the button into the exam. */
export function breakthroughCard(vm: BreakthroughView, onStart: () => void): HTMLElement {
  const start = el("button", {
    class: vm.open ? "primary exam-open" : "ghost",
    type: "button",
    "data-testid": "breakthrough-start",
    text: vm.button,
  });
  start.disabled = !vm.open;
  if (vm.open) start.addEventListener("click", onStart);
  const checks = [checkLine(vm.xpFull, vm.xpText), checkLine(vm.skillsReady, vm.skillsText)];
  const body: Node[] = [el("ul", { class: "way-checks" }, checks)];
  if (vm.missing.length > 0) {
    body.push(
      el(
        "ul",
        { class: "way-missing muted" },
        vm.missing.map((m) => el("li", { "data-skill": m.skill, text: m.text })),
      ),
    );
  }
  body.push(amountEl("p", { class: "muted card-text" }, vm.note), start);
  return el(
    "section",
    {
      class: vm.open ? "sheet breakthrough is-open" : "sheet breakthrough",
      "data-testid": "breakthrough",
    },
    [
      el("header", { class: "card-head" }, [el("h2", { class: "section-title", text: vm.title })]),
      el("div", { class: "grow-line", "aria-hidden": "true" }, [
        dragonArt(vm.from, 56),
        lineIcon("chevron", 20),
        dragonArt(vm.to, 72),
      ]),
      ...body,
    ],
  );
}

/** What to say on opening the app when skills are sinking for lack of practice. */
export function decliningMessage(result: Pick<Checkin, "declining">): string | null {
  const sinking = result.declining.filter((s) => s.declining && s.lost > 0);
  if (sinking.length === 0) return null;
  const names = sinking.map((s) => `${skillLabel(s.skill)} (−${s.lost} điểm)`).join(", ");
  const what = sinking.length === 1 ? "Kỹ năng" : "Các kỹ năng";
  return `${what} ${names} đang giảm vì lâu chưa luyện. Làm nhiệm vụ ôn trong “Hôm nay” để giữ lại nhé.`;
}

/** What to say when an exam could not be opened (it is not open, or it was just taken). */
export const EXAM_NOT_OPEN =
  "Bài kiểm tra này chưa mở: có thể bạn vừa thi xong hoặc đang chờ ngày thi lại. Trang chủ đã cập nhật.";
