/** One lesson as the history list shows it, and the days it is grouped by (pure). */
import type { Lesson } from "../api/schemas";
import { durationText, rowLine, scoreText } from "./format";

export type Tone = "good" | "ok" | "low";

export interface HistoryRow {
  readonly id: string;
  readonly time: string;
  /** "Nhiệm vụ", "Kiểm tra" or "Nói tự do" */
  readonly tag: string;
  readonly title: string;
  readonly outcomeText: string;
  readonly outcomeTone: Tone | null;
  readonly meta: string;
  readonly xpText: string;
  readonly recap: string;
  readonly score: number | null;
  readonly scoreText: string;
  readonly scoreTone: Tone | null;
  /** Too short to be graded: shown as one quiet line. */
  readonly short: boolean;
  readonly scored: boolean;
  readonly mission: boolean;
}

export interface HistoryDay {
  readonly title: string;
  readonly summary: string;
  readonly rows: readonly HistoryRow[];
}

const FREE_TALK = "Nói tự do";
const WEEKDAYS = ["Chủ nhật", "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy"];
const OUTCOME: Record<string, [string, Tone]> = {
  passed: ["Đạt", "good"],
  complete: ["Hoàn thành", "ok"],
  failed: ["Chưa đạt", "low"],
  abandoned: ["Bỏ dở", "ok"],
};

export function scoreTone(score: number | null): Tone | null {
  if (score === null) return null;
  if (score >= 70) return "good";
  return score >= 50 ? "ok" : "low";
}

function pad(n: number): string {
  return String(n).padStart(2, "0");
}

function dayStart(d: Date): number {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
}

/** "Hôm nay", "Hôm qua" or "Thứ Ba, 01/12" in the viewer's own time zone. */
export function dayTitle(iso: string, now: Date): string {
  const at = new Date(iso);
  const days = Math.round((dayStart(now) - dayStart(at)) / 86_400_000);
  if (days === 0) return "Hôm nay";
  if (days === 1) return "Hôm qua";
  return `${WEEKDAYS[at.getDay()]}, ${pad(at.getDate())}/${pad(at.getMonth() + 1)}`;
}

function xpText(xp: number | null | undefined): string {
  if (!xp) return "";
  return xp > 0 ? `+${xp} XP` : `−${-xp} XP`;
}

export function historyRow(lesson: Lesson): HistoryRow {
  const at = new Date(lesson.startedAt);
  const mission = Boolean(lesson.missionTitleVi);
  const [outcomeText, outcomeTone] = OUTCOME[lesson.outcome ?? ""] ?? ["", null];
  const score = lesson.overall === null ? null : Math.round(lesson.overall);
  const meta = [durationText(lesson.durationS), `${lesson.learnerTurns} lượt nói`, lesson.cefr]
    .filter(Boolean)
    .join(" · ");
  return {
    id: lesson.id,
    time: `${pad(at.getHours())}:${pad(at.getMinutes())}`,
    tag: lesson.exam ? "Kiểm tra" : mission ? "Nhiệm vụ" : FREE_TALK,
    title: lesson.missionTitleVi || FREE_TALK,
    outcomeText,
    outcomeTone,
    meta,
    xpText: xpText(lesson.xp),
    recap: rowLine(lesson),
    score,
    scoreText: scoreText(lesson),
    scoreTone: scoreTone(score),
    short: lesson.status === "skipped",
    scored: score !== null,
    mission,
  };
}

/** Lessons (newest first) grouped by day, each day with how many and how long. */
export function groupByDay(lessons: readonly Lesson[], now: Date): HistoryDay[] {
  const days: { title: string; lessons: Lesson[] }[] = [];
  for (const lesson of lessons) {
    const title = dayTitle(lesson.startedAt, now);
    const last = days.at(-1);
    if (last && last.title === title) last.lessons.push(lesson);
    else days.push({ title, lessons: [lesson] });
  }
  return days.map((d) => ({
    title: d.title,
    summary: `${d.lessons.length} buổi · ${durationText(d.lessons.reduce((s, l) => s + l.durationS, 0))}`,
    rows: d.lessons.map(historyRow),
  }));
}
