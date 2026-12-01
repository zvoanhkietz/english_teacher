/**
 * The course on the home page: how a course works when none runs, the running course (its fund,
 * the AI fees, the missions, the final exam), and the sheets to register, extend or give up.
 * Server rules: learner/tuition.py (mirrored numbers are marked).
 */
import type { Course } from "../api/course-schemas";
import { amountEl } from "./amounts";
import { el } from "./dom";
import { shortDate } from "./exams";
import { courseTitle, credit, vnd } from "./statement";

/** Mirrors server/src/tutor/learner/tuition.py (explained before a course exists). */
export const AI_FEE = 10;
export const AI_FEE_DAILY_MAX = 4;
export const FEE_SHARE = 0.1;

export const HOW_IT_WORKS: readonly string[] = [
  "Học phí tính theo mục tiêu và số tháng, nạp từ ví vào quỹ của khoá.",
  `Mỗi buổi học trừ ${AI_FEE} credit phí dùng AI (tối đa ${AI_FEE_DAILY_MAX} buổi mỗi ngày).`,
  "Thi cuối khoá đạt: hoàn phần còn lại của quỹ theo % nhiệm vụ đã làm và điểm thi; hệ thống giữ 10%.",
  "Thi trượt được thi lại một lần (mất 10% học phí). Bỏ cuộc hoặc hết hạn mà chưa thi: không hoàn.",
];

export interface CourseActions {
  readonly onRegister: () => void;
  readonly onExam: () => void;
  readonly onExtend: () => void;
  readonly onAbandon: () => void;
}

export const NO_COURSE_ACTIONS: CourseActions = {
  onRegister: () => undefined,
  onExam: () => undefined,
  onExtend: () => undefined,
  onAbandon: () => undefined,
};

export interface RunningCourseView {
  readonly mode: "running";
  readonly title: string;
  readonly tone: "teal" | "coral" | "sun";
  readonly daysText: string;
  readonly fundText: string;
  readonly fundPercent: number;
  readonly aiText: string;
  readonly missionsText: string;
  readonly missionsPercent: number;
  readonly examOpen: boolean;
  readonly examText: string;
  readonly attemptsText: string;
  readonly extendText: string | null;
  readonly extendedText: string | null; // "Đã gia hạn 10 ngày"
}

export interface NoCourseView {
  readonly mode: "none";
  readonly title: string;
  readonly tone: "teal" | "coral" | "sun";
  readonly balanceText: string;
  readonly lines: readonly string[];
}

export type CourseCardView = RunningCourseView | NoCourseView;

function percent(have: number, whole: number): number {
  return Math.max(0, Math.min(100, Math.round((have / Math.max(1, whole)) * 100)));
}

function examText(c: Course): string {
  if (c.examOpen) return `Đã mở thi cuối khoá (cần ${c.passMark} điểm).`;
  if (c.examOpensOn) return `Mở thi từ ${shortDate(c.examOpensOn)}.`;
  return c.attempts >= c.maxAttempts ? "Đã thi hết lượt." : "Chưa mở thi.";
}

export function runningCourseView(c: Course): RunningCourseView {
  const lessons = Math.round(c.aiFees / AI_FEE);
  const best = c.bestScore === null ? "" : ` · điểm cao nhất ${c.bestScore}`;
  return {
    mode: "running",
    title: courseTitle(c),
    tone: c.daysLeft <= 7 ? "coral" : "teal",
    daysText:
      c.daysLeft > 0
        ? `Còn ${c.daysLeft} ngày (đến ${shortDate(c.endsOn)})`
        : "Hôm nay là ngày cuối",
    fundText: `Quỹ còn ${credit(c.fundLeft)} / ${credit(c.tuition)} credit`,
    fundPercent: percent(c.fundLeft, c.tuition),
    aiText: `Phí dùng AI: ${credit(c.aiFees)} credit (${lessons} buổi)`,
    missionsText: `Nhiệm vụ đạt: ${c.missionsPassed} / ${c.missionsNeeded}`,
    missionsPercent: percent(c.missionsPassed, c.missionsNeeded),
    examOpen: c.examOpen,
    examText: examText(c),
    attemptsText: `Lượt thi: ${c.attempts}/${c.maxAttempts}${best}${
      c.attempts >= c.maxAttempts
        ? ` · phí thi lại ${credit(c.extendFee)} credit đã trừ vào quỹ`
        : ""
    }`,
    extendText: c.canExtend
      ? `Gia hạn (−${credit(c.extendFee || Math.round(c.tuition * FEE_SHARE))} credit)`
      : null,
    extendedText:
      c.extraDays > 0
        ? `Đã gia hạn ${c.extraDays} ngày · phí ${credit(c.extendFee)} credit, đã trừ vào quỹ`
        : null,
  };
}

export function courseCardView(course: Course | null, balance: number): CourseCardView {
  if (course !== null && course.status === "active") return runningCourseView(course);
  return {
    mode: "none",
    title: "Khoá học",
    tone: "sun",
    balanceText: `Ví: ${credit(balance)} credit (≈ ${vnd(balance)})`,
    lines: HOW_IT_WORKS,
  };
}

function bar(label: string, text: string, value: number, tone: string): HTMLElement {
  const fill = el("span", { class: "mini-fill" });
  fill.style.width = `${value}%`;
  return el("div", { class: "course-row" }, [
    amountEl("span", { class: "course-row-text" }, text),
    el(
      "span",
      {
        class: `mini-bar ${tone}`,
        role: "progressbar",
        "aria-label": `${label}: ${text}`,
        "aria-valuemin": "0",
        "aria-valuemax": "100",
        "aria-valuenow": String(value),
      },
      [fill],
    ),
  ]);
}

function button(text: string, cls: string, testid: string, run: () => void): HTMLButtonElement {
  const b = amountEl("button", { class: cls, type: "button", "data-testid": testid }, text);
  b.addEventListener("click", run);
  return b;
}

function noCourseBody(vm: NoCourseView, on: CourseActions): Node[] {
  return [
    amountEl("p", { class: "course-balance", "data-testid": "course-balance" }, vm.balanceText),
    el(
      "ul",
      { class: "course-how" },
      vm.lines.map((line) => amountEl("li", {}, line)),
    ),
    button("Đăng ký khoá học", "primary", "course-register", on.onRegister),
  ];
}

function runningBody(vm: RunningCourseView, on: CourseActions): Node[] {
  const exam = vm.examOpen
    ? button("Thi cuối khoá", "primary", "course-exam", on.onExam)
    : el("p", { class: "muted course-exam-wait", text: vm.examText });
  const actions: Node[] = [];
  if (vm.extendedText) actions.push(amountEl("p", { class: "muted" }, vm.extendedText));
  if (vm.extendText)
    actions.push(button(vm.extendText, "ghost small", "course-extend", on.onExtend));
  actions.push(button("Bỏ khoá học", "ghost small danger", "course-abandon", on.onAbandon));
  return [
    el("p", { class: "course-days", text: vm.daysText }),
    bar("Quỹ khoá học", vm.fundText, vm.fundPercent, "sun"),
    amountEl("p", { class: "muted course-ai" }, vm.aiText),
    bar("Nhiệm vụ", vm.missionsText, vm.missionsPercent, "teal"),
    el("div", { class: "course-exam" }, [
      el("p", { class: "course-attempts", text: vm.attemptsText }),
      ...(vm.examOpen ? [el("p", { class: "muted", text: vm.examText })] : []),
      exam,
    ]),
    el("div", { class: "course-actions" }, actions),
  ];
}

export function courseBody(vm: CourseCardView, on: CourseActions): Node[] {
  return vm.mode === "none" ? noCourseBody(vm, on) : runningBody(vm, on);
}

/** A small modal that asks once more; `danger` paints the confirm button red. */
export function confirmSheet(
  host: HTMLElement,
  ask: { title: string; lines: readonly string[]; confirm: string; danger?: boolean },
  onConfirm: () => void,
): HTMLElement {
  const close = () => overlay.remove();
  const yes = button(ask.confirm, ask.danger ? "primary danger" : "primary", "confirm-yes", () => {
    close();
    onConfirm();
  });
  const no = button("Thôi", "ghost", "confirm-no", close);
  const sheet = el(
    "section",
    {
      class: "challenge-sheet confirm-sheet",
      role: "dialog",
      "aria-modal": "true",
      "aria-label": ask.title,
    },
    [
      el("h2", { class: "sheet-title", text: ask.title }),
      ...ask.lines.map((line) => amountEl("p", {}, line)),
      el("div", { class: "form-actions sheet-actions" }, [yes, no]),
    ],
  );
  const overlay = el("div", { class: "sheet-overlay", "data-testid": "confirm" }, [sheet]);
  overlay.addEventListener("keydown", (event) => {
    if (event.key === "Escape") close();
  });
  host.append(overlay);
  yes.focus();
  return overlay;
}

export function abandonQuestion(c: { tuition: number }): {
  title: string;
  lines: string[];
  confirm: string;
  danger: boolean;
} {
  return {
    title: "Bỏ khoá học?",
    lines: [
      "Khoá học sẽ kết thúc ngay và bạn KHÔNG được hoàn credit nào.",
      `Toàn bộ ${credit(c.tuition)} credit học phí đã nạp sẽ mất.`,
    ],
    confirm: "Bỏ khoá học, không hoàn credit",
    danger: true,
  };
}
