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

/**
 * How a conversation mission stands, as the server counts it. Its turns alone do not pass it:
 * a learner left at "6/6 lượt · Đã đạt chuẩn" and the mission had not passed, at 34% of the
 * talking where 35% passes (2026-12-05).
 */
export interface TalkNow {
  readonly share: number; // percent of the talking that was the learner's
  readonly needShare: number; // the percent that passes
  readonly reached: boolean; // turns, share and the other numbers are all there
  readonly missing: string; // what is still missing, in the words of the verdict
}

export interface LessonCounts {
  readonly elapsedS: number;
  readonly turns: number;
  readonly rounds: number;
  readonly points: number; // challenge points so far
  readonly talk?: TalkNow | null; // a conversation mission: the server's own count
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
  const ss = String(s % 60).padStart(2, "0");
  if (s < 3600) return `${Math.floor(s / 60)}:${ss}`;
  const mm = String(Math.floor(s / 60) % 60).padStart(2, "0");
  return `${Math.floor(s / 3600)}:${mm}:${ss}`;
}

export function qualified(c: LessonCounts, goal: LessonGoal): boolean {
  if (c.talk) return c.talk.reached; // the server judges a conversation mission by more than turns
  return (c.elapsedS >= goal.seconds && c.turns >= goal.turns) || c.rounds >= goal.rounds;
}

/** A goal that is played in rounds only: time and turns do not make it count. */
function roundsOnly(goal: LessonGoal): boolean {
  return !Number.isFinite(goal.turns);
}

function share(have: number, need: number): number {
  return Number.isFinite(need) && need > 0 ? Math.min(1, have / need) : 0;
}

const NOT_YET = 0.95; // a share that rounds up to the one that passes has still not passed

/** How far the talking is: the mean of what the goal asks for (time, turns, share). */
function talkShare(c: LessonCounts, goal: LessonGoal): number {
  if (roundsOnly(goal)) return 0;
  const parts: number[] = [];
  if (goal.seconds > 0) parts.push(share(c.elapsedS, goal.seconds));
  if (goal.turns > 0) parts.push(share(c.turns, goal.turns));
  if (c.talk) parts.push(Math.min(share(c.talk.share, c.talk.needShare), NOT_YET));
  return parts.length > 0 ? parts.reduce((a, b) => a + b, 0) / parts.length : 1;
}

/**
 * `limitS` (> 0): a free talk that ends by itself then; the time shows how long it may last
 * ("3:12 / 15:00").
 */
export function progressView(
  c: LessonCounts,
  goal: LessonGoal,
  active: boolean,
  limitS = 0,
): ProgressView {
  if (!active) return { hidden: true, time: "", detail: "", percent: 0, done: false };
  const done = qualified(c, goal);
  const detail =
    c.rounds > 0
      ? `Vòng ${c.rounds} · ${c.points} điểm`
      : done
        ? "Đã đạt chuẩn"
        : roundsOnly(goal)
          ? `0/${goal.rounds} vòng`
          : c.talk
            ? `${Math.min(c.turns, goal.turns)}/${goal.turns} lượt · nói ${c.talk.share}% (cần ${c.talk.needShare}%)`
            : `${Math.min(c.turns, goal.turns)}/${goal.turns} lượt nói`;
  return {
    hidden: false,
    time:
      limitS > 0 ? `${clock(Math.min(c.elapsedS, limitS))} / ${clock(limitS)}` : clock(c.elapsedS),
    detail,
    percent: done
      ? 100
      : Math.round(Math.max(talkShare(c, goal), share(c.rounds, goal.rounds)) * 100),
    done,
  };
}

/** Before what a conversation mission lacks, in the question asked when it is ended early. */
export const LACKS = "Còn thiếu: ";

/** What is still missing, in a few words ("còn 1:20 và 2 lượt nói"). */
export function missingText(c: LessonCounts, goal: LessonGoal): string {
  if (c.talk) return c.talk.missing ? `${LACKS}${c.talk.missing}` : "";
  if (roundsOnly(goal)) {
    return c.rounds < goal.rounds ? `còn ${goal.rounds - c.rounds} vòng` : "";
  }
  const parts: string[] = [];
  if (c.elapsedS < goal.seconds) parts.push(clock(goal.seconds - c.elapsedS));
  if (c.turns < goal.turns) parts.push(`${goal.turns - c.turns} lượt nói`);
  return parts.length > 0 ? `còn ${parts.join(" và ")}` : "";
}

/** What this lesson's mission asks (the server says so when the lesson begins). */
export interface MissionAsk {
  readonly turns: number; // 0: it does not count turns
  readonly rounds: number; // 0: it has no rounds
}

/**
 * The goal of one lesson: the general one, or what its mission asks. A mission played in
 * rounds is done when its rounds are; one that counts turns, when its turns are said.
 */
export function goalFor(base: LessonGoal, ask: MissionAsk | null): LessonGoal {
  if (ask === null || (ask.turns <= 0 && ask.rounds <= 0)) return base;
  const never = Number.POSITIVE_INFINITY;
  if (ask.rounds > 0) return { seconds: never, turns: never, rounds: ask.rounds };
  return { seconds: 0, turns: ask.turns, rounds: never };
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

/** What kind of lesson is being ended early: each costs something different. */
export type EndingWhat = "free" | "mission" | "exam";

const EARLY_END: Readonly<Record<EndingWhat, { readonly title: string; readonly cost: string }>> = {
  free: {
    title: "Buổi học chưa đạt chuẩn",
    cost: "Kết thúc bây giờ thì buổi này chưa được tính là một ngày học",
  },
  mission: {
    title: "Nhiệm vụ chưa xong",
    cost: "Kết thúc bây giờ thì nhiệm vụ bị tính là bỏ dở hoặc chưa đạt và mất XP",
  },
  exam: {
    title: "Bài kiểm tra chưa xong",
    cost: "Kết thúc bây giờ thì bài kiểm tra bị tính là chưa xong; bài thi lên giai đoạn mới sẽ mất XP và phải chờ mới thi lại",
  },
};

/** The question asked when a lesson is ended before it counts. */
export function earlyEndText(what: EndingWhat, missing: string): string {
  if (missing.startsWith(LACKS)) return `${EARLY_END[what].cost}. ${missing}.`;
  const more = missing ? ` (${missing} nữa là đạt)` : "";
  return `${EARLY_END[what].cost}${more}.`;
}

/** Asked when the lesson is ended before it counts; "Học tiếp" is the safe default. */
export function confirmEarlyEnd(
  host: HTMLElement,
  missing: string,
  onEnd: () => void,
  what: EndingWhat = "free",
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
      el("strong", { text: EARLY_END[what].title }),
      el("p", { text: earlyEndText(what, missing) }),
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
