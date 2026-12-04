/**
 * All finished lessons of a learner, newest first, grouped by day; "Xem buổi cũ hơn" adds the
 * next, older page. Each lesson says what it was (a mission, an exam or free talk), how it went
 * and the XP it moved. Redesigned 2026-12-04.
 */
import type { Lesson, PageMeta, TrendPoint } from "../api/schemas";
import { type ChartPoint, lineChart } from "../ui/chart";
import { el, replaceChildren } from "../ui/dom";
import { lineIcon } from "../ui/icons";
import { loadMoreButton } from "../ui/load-more";
import { dateText, type LessonRow, lessonRow } from "./format";
import { groupByDay, type HistoryDay, type HistoryRow, type Tone } from "./history-rows";
import { errorBox } from "./profiles";

export { dayTitle } from "./history-rows";

export const HISTORY_PAGE_SIZE = 20;

export interface HistoryView {
  readonly state: "loading" | "error" | "ready";
  readonly rows: readonly LessonRow[];
  readonly days: readonly HistoryDay[];
  readonly emptyText: string | null;
  /** "57 buổi đã học" */
  readonly totalText: string;
  /** "20/57 buổi" when not all are shown. */
  readonly countText: string;
  /** The page "Xem thêm" loads; null when everything is shown. */
  readonly nextPage: number | null;
  readonly error: string | null;
  /** Overall score of the latest graded lessons, oldest first (needs two to draw a line). */
  readonly trend: readonly ChartPoint[];
  readonly trendText: string;
  readonly latestText: string;
  /** "▲ 12", "▼ 8" or "= 0" */
  readonly changeText: string;
  readonly changeTone: Tone | null;
}

export function trendSummary(points: readonly ChartPoint[]): string {
  if (points.length < 2) return "";
  const first = points[0]?.value ?? 0;
  const last = points.at(-1)?.value ?? 0;
  const diff = Math.round(last - first);
  if (diff > 0) return `Tăng ${diff} điểm qua ${points.length} buổi gần nhất`;
  if (diff < 0) return `Giảm ${-diff} điểm qua ${points.length} buổi gần nhất`;
  return `Giữ nguyên qua ${points.length} buổi gần nhất`;
}

function change(points: readonly ChartPoint[]): [string, Tone | null] {
  if (points.length < 2) return ["", null];
  const diff = Math.round((points.at(-1)?.value ?? 0) - (points[0]?.value ?? 0));
  if (diff > 0) return [`▲ ${diff}`, "good"];
  if (diff < 0) return [`▼ ${-diff}`, "low"];
  return ["= 0", "ok"];
}

export function historyView(
  data: { readonly items: readonly Lesson[]; readonly meta: PageMeta } | null,
  now: Date,
  error: string | null,
  trend: readonly TrendPoint[] = [],
): HistoryView {
  const points = trend.map((t) => ({ label: dateText(t.startedAt, now), value: t.overall }));
  const [changeText, changeTone] = change(points);
  const latest = points.at(-1);
  const common = {
    trend: points,
    trendText: trendSummary(points),
    latestText: latest ? String(Math.round(latest.value)) : "",
    changeText,
    changeTone,
    error,
  };
  if (data === null) {
    return {
      state: error ? "error" : "loading",
      rows: [],
      days: [],
      emptyText: null,
      totalText: "",
      countText: "",
      nextPage: null,
      ...common,
      trend: [],
    };
  }
  const { total, page } = data.meta;
  const shown = data.items.length;
  return {
    state: "ready",
    rows: data.items.map((x) => lessonRow(x, now)),
    days: groupByDay(data.items, now),
    emptyText: total === 0 ? "Chưa có buổi học nào." : null,
    totalText: total > 0 ? `${total} buổi đã học` : "",
    countText: shown < total ? `${shown}/${total} buổi` : "",
    nextPage: shown < total ? page + 1 : null,
    ...common,
  };
}

export interface HistoryHandlers {
  readonly onOpenLesson: (id: string) => void;
  readonly onPage: (page: number) => void;
  readonly onRetry: () => void;
}

function trendCard(vm: HistoryView): HTMLElement {
  const first = vm.trend[0]?.label ?? "";
  const last = vm.trend.at(-1)?.label ?? "";
  return el("figure", { class: "trend sheet", "data-testid": "trend" }, [
    el("div", { class: "trend-head" }, [
      el("div", { class: "trend-latest" }, [
        el("strong", { text: vm.latestText }),
        el("span", { class: "muted", text: "điểm buổi gần nhất" }),
      ]),
      el("span", { class: `trend-change tone-${vm.changeTone ?? "ok"}`, text: vm.changeText }),
      el("figcaption", { class: "muted", text: vm.trendText }),
    ]),
    el("div", { class: "trend-plot" }, [
      el("div", { class: "axis-y", "aria-hidden": "true" }, [
        el("span", { text: "100" }),
        el("span", { text: "50" }),
        el("span", { text: "0" }),
      ]),
      lineChart(vm.trend, "Điểm tổng các buổi gần đây"),
    ]),
    el("div", { class: "axis-x", "aria-hidden": "true" }, [
      el("span", { text: first }),
      el("span", { text: last }),
    ]),
  ]);
}

const FILTERS: readonly [string, (r: HistoryRow) => boolean][] = [
  ["Tất cả", () => true],
  ["Được chấm", (r) => r.scored],
  ["Nhiệm vụ", (r) => r.mission],
  ["Nói tự do", (r) => !r.mission],
];

function filterChips(list: HTMLElement, rows: ReadonlyMap<string, HistoryRow>): HTMLElement {
  const bar = el("div", { class: "hist-chips", role: "group", "aria-label": "Lọc buổi học" });
  const apply = (index: number) => {
    const keep = FILTERS[index]?.[1] ?? (() => true);
    for (const chip of bar.querySelectorAll<HTMLElement>(".hist-chip")) {
      chip.setAttribute("aria-pressed", String(chip.dataset.filter === String(index)));
    }
    for (const day of list.querySelectorAll<HTMLElement>(".hist-day")) {
      let any = false;
      for (const item of day.querySelectorAll<HTMLElement>("[data-lesson]")) {
        const row = rows.get(item.dataset.lesson ?? "");
        const show = row ? keep(row) : true;
        item.hidden = !show;
        any ||= show;
      }
      day.hidden = !any;
    }
  };
  FILTERS.forEach(([label], index) => {
    const chip = el("button", {
      class: "hist-chip",
      type: "button",
      "data-filter": String(index),
      "aria-pressed": String(index === 0),
      text: label,
    });
    chip.addEventListener("click", () => apply(index));
    bar.append(chip);
  });
  return bar;
}

function lessonItem(row: HistoryRow, onOpen: (id: string) => void): HTMLElement {
  const score = row.scored
    ? el("span", { class: `hist-score tone-${row.scoreTone}`, text: String(row.score) })
    : el("span", { class: "hist-score none", text: row.scoreText });
  const head = el("span", { class: "hist-title" }, [
    // free talk needs no tag: its title says it
    ...(row.mission ? [el("span", { class: "hist-tag mission", text: row.tag })] : []),
    el("strong", { text: row.title }),
    ...(row.outcomeText
      ? [el("span", { class: `hist-outcome tone-${row.outcomeTone}`, text: row.outcomeText })]
      : []),
  ]);
  const meta = [row.meta, row.xpText].filter(Boolean).join(" · ");
  const item = el(
    "button",
    { class: `hist-row${row.short ? " short" : ""}`, type: "button", "data-lesson": row.id },
    [
      el("span", { class: "hist-time", text: row.time }),
      el("span", { class: "hist-main" }, [
        head,
        el("span", { class: "hist-meta muted", text: meta }),
        ...(row.short ? [] : [el("span", { class: "hist-recap", text: row.recap })]),
      ]),
      score,
      lineIcon("chevron", 16),
    ],
  );
  item.addEventListener("click", () => onOpen(row.id));
  return item;
}

function dayList(vm: HistoryView, onOpen: (id: string) => void): HTMLElement {
  return el(
    "div",
    { class: "hist-days", "data-testid": "lesson-list" },
    vm.days.map((day) =>
      el("section", { class: "hist-day" }, [
        el("h2", { class: "hist-day-head" }, [
          el("span", { text: day.title }),
          el("span", { class: "muted", text: day.summary }),
        ]),
        el(
          "div",
          { class: "hist-rows" },
          day.rows.map((r) => lessonItem(r, onOpen)),
        ),
      ]),
    ),
  );
}

export function renderHistory(root: HTMLElement, vm: HistoryView, on: HistoryHandlers): void {
  const children: Node[] = [
    el("header", { class: "page-head hist-head" }, [
      el("h1", { class: "page-title", text: "Lịch sử học" }),
      ...(vm.totalText ? [el("span", { class: "muted", text: vm.totalText })] : []),
    ]),
  ];
  if (vm.state === "loading") children.push(el("p", { class: "muted", text: "Đang tải…" }));
  if (vm.error) children.push(errorBox(vm.error, on.onRetry));
  if (vm.trend.length >= 2) children.push(trendCard(vm));
  if (vm.emptyText) children.push(el("p", { class: "muted", text: vm.emptyText }));
  if (vm.days.length > 0) {
    const list = dayList(vm, on.onOpenLesson);
    const rows = new Map(vm.days.flatMap((d) => d.rows.map((r) => [r.id, r] as const)));
    children.push(el("section", { class: "sheet hist-list" }, [filterChips(list, rows), list]));
  }
  const next = vm.nextPage;
  if (next !== null) {
    children.push(
      el("div", { class: "pager" }, [
        el("span", { class: "muted", text: vm.countText }),
        loadMoreButton(() => on.onPage(next), "Xem buổi cũ hơn"),
      ]),
    );
  }
  replaceChildren(root, [el("div", { class: "history", "data-testid": "history" }, children)]);
}
