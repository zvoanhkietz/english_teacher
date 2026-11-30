/**
 * On the call screen: how long the lesson has run and how far it is from "counting" (enough
 * minutes and turns, or enough challenge rounds), so the red button never ends a lesson that was
 * about to count. Plus the question asked when it is pressed too early.
 */
import { el } from "./dom";
import { lineIcon } from "./icons";

export interface LessonGoal {
  readonly seconds: number;
  readonly turns: number;
  readonly rounds: number;
}

export const DEFAULT_GOAL: LessonGoal = { seconds: 180, turns: 5, rounds: 3 };

export interface LessonCounts {
  readonly elapsedS: number;
  readonly turns: number;
  readonly rounds: number;
  readonly points: number; // challenge points so far
}

export interface ProgressView {
  readonly hidden: boolean;
  readonly time: string;
  readonly detail: string;
  readonly percent: number;
  readonly done: boolean;
}

export function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export function qualified(c: LessonCounts, goal: LessonGoal): boolean {
  return (c.elapsedS >= goal.seconds && c.turns >= goal.turns) || c.rounds >= goal.rounds;
}

export function progressView(c: LessonCounts, goal: LessonGoal, active: boolean): ProgressView {
  if (!active) return { hidden: true, time: "", detail: "", percent: 0, done: false };
  const done = qualified(c, goal);
  const byTalk = (Math.min(1, c.elapsedS / goal.seconds) + Math.min(1, c.turns / goal.turns)) / 2;
  const byRounds = Math.min(1, c.rounds / goal.rounds);
  const detail =
    c.rounds > 0
      ? `Vòng ${c.rounds} · ${c.points} điểm`
      : done
        ? "Đã đạt chuẩn"
        : `${Math.min(c.turns, goal.turns)}/${goal.turns} lượt nói`;
  return {
    hidden: false,
    time: clock(c.elapsedS),
    detail,
    percent: done ? 100 : Math.round(Math.max(byTalk, byRounds) * 100),
    done,
  };
}

/** What is still missing, in a few words ("còn 1:20 và 2 lượt nói"). */
export function missingText(c: LessonCounts, goal: LessonGoal): string {
  const parts: string[] = [];
  if (c.elapsedS < goal.seconds) parts.push(clock(goal.seconds - c.elapsedS));
  if (c.turns < goal.turns) parts.push(`${goal.turns - c.turns} lượt nói`);
  return parts.length > 0 ? `còn ${parts.join(" và ")}` : "";
}

export interface ProgressElements {
  readonly progress: HTMLElement;
  readonly progressTime: HTMLElement;
  readonly progressDetail: HTMLElement;
}

export function buildProgress(): ProgressElements {
  const progressTime = el("strong", { class: "progress-time" });
  const progressDetail = el("span", { class: "progress-detail" });
  const progress = el(
    "div",
    { class: "pill lesson-progress", "data-testid": "lesson-progress", role: "status" },
    [el("span", { class: "progress-ring" }), progressTime, progressDetail],
  );
  progress.hidden = true;
  return { progress, progressTime, progressDetail };
}

export function renderProgress(ui: ProgressElements, vm: ProgressView): void {
  ui.progress.hidden = vm.hidden;
  if (vm.hidden) return;
  ui.progress.dataset.done = String(vm.done);
  ui.progress.style.setProperty("--p", String(vm.percent));
  if (ui.progressTime.textContent !== vm.time) ui.progressTime.textContent = vm.time;
  if (ui.progressDetail.textContent !== vm.detail) ui.progressDetail.textContent = vm.detail;
}

/** Asked when the lesson is ended before it counts; "Học tiếp" is the safe default. */
export function confirmEarlyEnd(
  host: HTMLElement,
  missing: string,
  onEnd: () => void,
): HTMLElement {
  host.querySelector(".end-confirm")?.remove();
  const stay = el("button", { class: "primary", type: "button", "data-testid": "keep-learning" }, [
    lineIcon("mic", 18),
    el("span", { text: "Học tiếp" }),
  ]);
  const end = el("button", { class: "ghost", type: "button", "data-testid": "end-anyway" }, [
    el("span", { text: "Vẫn kết thúc" }),
  ]);
  const box = el(
    "div",
    { class: "end-confirm", role: "alertdialog", "aria-label": "Kết thúc sớm?" },
    [
      el("strong", { text: "Buổi học chưa đạt chuẩn" }),
      el("p", {
        text: `Kết thúc bây giờ sẽ bị trừ 10 XP${missing ? ` (${missing} nữa là đạt)` : ""}.`,
      }),
      el("div", { class: "form-actions" }, [stay, end]),
    ],
  );
  stay.addEventListener("click", () => box.remove());
  end.addEventListener("click", () => {
    box.remove();
    onEnd();
  });
  host.append(box);
  stay.focus();
  return box;
}
