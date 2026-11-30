/** Small pure formatters shared by the pages (Vietnamese UI). */
import type { Lesson } from "../api/schemas";

export interface LessonRow {
  readonly id: string;
  readonly dateText: string;
  readonly durationText: string;
  readonly turnsText: string;
  readonly recap: string;
  readonly level: string | null;
  /** "78 điểm", "Đang chấm…", "Không chấm" or "" */
  readonly scoreText: string;
  readonly score: number | null;
}

export function scoreText(lesson: Lesson): string {
  if (lesson.overall !== null) return `${Math.round(lesson.overall)} điểm`;
  if (lesson.status === "recorded") return "Đang chấm…";
  if (lesson.status === "skipped") return "Không chấm";
  return "";
}

export function durationText(seconds: number): string {
  const total = Math.max(0, Math.round(seconds));
  if (total < 60) return `${total} giây`;
  const minutes = Math.floor(total / 60);
  const rest = total % 60;
  return rest >= 30 ? `${minutes + 1} phút` : `${minutes} phút`;
}

/** "Hôm nay 20:30", "Hôm qua 09:05" or "30/11 20:30" in the viewer's own time zone. */
export function dateText(iso: string, now: Date): string {
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return "";
  const time = `${pad(at.getHours())}:${pad(at.getMinutes())}`;
  const days = Math.round((startOfDay(now) - startOfDay(at)) / 86_400_000);
  if (days === 0) return `Hôm nay ${time}`;
  if (days === 1) return `Hôm qua ${time}`;
  return `${pad(at.getDate())}/${pad(at.getMonth() + 1)} ${time}`;
}

export function lessonRow(lesson: Lesson, now: Date): LessonRow {
  return {
    id: lesson.id,
    dateText: dateText(lesson.startedAt, now),
    durationText: durationText(lesson.durationS),
    turnsText: `${lesson.learnerTurns} lượt nói`,
    recap: rowLine(lesson),
    level: lesson.cefr,
    scoreText: scoreText(lesson),
    score: lesson.overall === null ? null : Math.round(lesson.overall),
  };
}

/** A stable colour per profile name, for the avatar circle. */
export function avatarHue(name: string): number {
  let hash = 0;
  for (const ch of name) hash = (hash * 31 + (ch.codePointAt(0) ?? 0)) % 360;
  return hash;
}

export function initial(name: string): string {
  const first = [...name.trim()][0];
  return first ? first.toUpperCase() : "?";
}

function pad(n: number): string {
  return String(n).padStart(2, "0");
}

function startOfDay(d: Date): number {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
}

const ROW_LINE_CHARS = 90;

/** One short line per lesson in lists: what to practise, or what happened to the lesson. */
export function rowLine(lesson: Lesson): string {
  const focus = lesson.focusVi[0];
  if (focus) return `Cần luyện: ${shorten(focus)}`;
  if (lesson.status === "skipped") return "Buổi ngắn, chưa chấm điểm";
  if (lesson.status === "recorded") return "Emma đang chấm buổi này";
  if (lesson.status === "failed") return "Chưa chấm được bằng AI";
  return shorten(firstSentence(lesson.summaryVi || lesson.recap));
}

function firstSentence(text: string): string {
  const cut = text.search(/[.!?](\s|$)/);
  return cut === -1 ? text : text.slice(0, cut + 1);
}

function shorten(text: string): string {
  const flat = text.trim();
  return flat.length <= ROW_LINE_CHARS ? flat : `${flat.slice(0, ROW_LINE_CHARS - 1).trimEnd()}…`;
}
