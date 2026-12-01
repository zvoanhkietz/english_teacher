/**
 * Exams on the home page: the placement test for a learner who is not placed yet, and the test
 * that opens the next band of a skill that reached the top of its band. Also what to say when
 * a skill is sinking. Pure view functions + small renderers (server: learner/checkpoint.py).
 */
import type { Checkin, Exams } from "../api/schemas";
import { skillLabel } from "./competency";
import { el } from "./dom";
import { lineIcon } from "./icons";

/** Mirrors server/src/tutor/learner/effort.py and checkpoint.py (shown before the exam opens). */
export const PLACEMENT_XP = 100;
export const CHECKPOINT_XP = 400;
export const CHECKPOINT_FAILED_XP = 100;
export const RETRY_DAYS = 3;

/** A mission of one of these kinds is played under exam conditions. */
export function isExamKind(kind: string): boolean {
  return kind === "checkpoint" || kind === "placement" || kind === "final";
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
      "Không có đạt hay trượt: bài này đo bạn đang ở bậc nào trong từng kỹ năng.",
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
      el("span", { class: "today-xp", text: vm.xpText }),
    ]),
    el(
      "ul",
      { class: "placement-lines" },
      vm.lines.map((line) => el("li", { text: line })),
    ),
    start,
  ]);
}

export interface GateView {
  readonly skill: string;
  readonly label: string;
  readonly open: boolean;
  /** "Thi lên B1" or "Thi lại từ 04/12". */
  readonly button: string;
  /** What is won and lost, or why it waits. */
  readonly note: string;
}

/** One line per skill at the top of its band: its exam, open or waiting after a failed try. */
export function gateViews(exams: Exams | null): readonly GateView[] {
  return (exams?.gates ?? []).map((g) => {
    const waiting = !g.open;
    return {
      skill: g.skill,
      label: skillLabel(g.skill),
      open: g.open,
      button: waiting
        ? `Thi lại từ ${g.retryOn ? shortDate(g.retryOn) : "vài ngày nữa"}`
        : `Thi lên ${g.toBand}`,
      note: waiting
        ? `Lần thi trước chưa đạt: chờ ${RETRY_DAYS} ngày rồi thi lại.`
        : `Đạt: +${CHECKPOINT_XP} XP và mở bậc ${g.toBand}. Trượt: −${CHECKPOINT_FAILED_XP} XP, chờ ${RETRY_DAYS} ngày.`,
    };
  });
}

/** The exams under the competency card; null when no skill is at the top of its band. */
export function gateList(
  gates: readonly GateView[],
  onExam: (skill: string) => void,
): HTMLElement | null {
  if (gates.length === 0) return null;
  const rows = gates.map((g) => {
    const button = el("button", {
      class: g.open ? "primary small exam-open" : "ghost small",
      type: "button",
      "data-testid": "exam-start",
      text: g.button,
    });
    button.disabled = !g.open;
    if (g.open) button.addEventListener("click", () => onExam(g.skill));
    return el("li", { class: g.open ? "exam-gate" : "exam-gate waiting", "data-exam": g.skill }, [
      el("span", { class: "exam-skill", text: g.label }),
      button,
      el("span", { class: "muted exam-note", text: g.note }),
    ]);
  });
  return el("div", { class: "exam-gates", "data-testid": "exam-gates" }, [
    el("strong", { class: "exam-gates-title" }, [
      lineIcon("flag", 16),
      el("span", { text: "Bài kiểm tra lên bậc" }),
    ]),
    el("ul", { class: "exam-gate-list" }, rows),
  ]);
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
