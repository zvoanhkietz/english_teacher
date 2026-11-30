/** Minutes practised on each of the last seven days, as rounded bars with the daily goal. */
import { el } from "./dom";

const WEEKDAY = ["CN", "T2", "T3", "T4", "T5", "T6", "T7"];

export interface DayBar {
  readonly label: string;
  readonly minutes: number;
  readonly percent: number; // bar height, 0..100
  readonly today: boolean;
  readonly reached: boolean; // the daily goal was met
}

export function dayBars(
  days: readonly { readonly day: string; readonly minutes: number }[],
  goal: number,
): DayBar[] {
  const top = Math.max(goal, ...days.map((d) => d.minutes), 1);
  return days.map((d, i) => ({
    label: WEEKDAY[new Date(`${d.day}T12:00:00`).getDay()] ?? "",
    minutes: d.minutes,
    percent: Math.round((d.minutes / top) * 100),
    today: i === days.length - 1,
    reached: d.minutes >= goal && goal > 0,
  }));
}

export function activityChart(bars: readonly DayBar[], goal: number): HTMLElement {
  const columns = bars.map((b) => {
    const fill = el("span", { class: "bar-fill" });
    fill.style.height = `${Math.max(b.percent, b.minutes > 0 ? 6 : 0)}%`;
    return el(
      "div",
      {
        class: `bar${b.today ? " today" : ""}${b.reached ? " reached" : ""}`,
        title: `${b.label}: ${b.minutes} phút`,
      },
      [
        el("span", { class: "bar-value", text: b.minutes > 0 ? String(b.minutes) : "" }),
        el("span", { class: "bar-track" }, [fill]),
        el("span", { class: "bar-label", text: b.label }),
      ],
    );
  });
  return el(
    "div",
    {
      class: "activity",
      role: "img",
      "aria-label": `Số phút học 7 ngày qua, mục tiêu ${goal} phút mỗi ngày: ${bars
        .map((b) => `${b.label} ${b.minutes}`)
        .join(", ")}`,
    },
    columns,
  );
}
