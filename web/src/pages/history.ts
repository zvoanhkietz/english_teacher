/** All finished lessons of a learner, newest first, a page at a time. */
import type { Lesson, PageMeta, TrendPoint } from "../api/schemas";
import { type ChartPoint, lineChart } from "../ui/chart";
import { el, replaceChildren } from "../ui/dom";
import { dateText, type LessonRow, lessonRow } from "./format";
import { lessonList } from "./home";
import { errorBox } from "./profiles";

export const HISTORY_PAGE_SIZE = 20;

export interface HistoryView {
  readonly state: "loading" | "error" | "ready";
  readonly rows: readonly LessonRow[];
  readonly emptyText: string | null;
  readonly pageText: string;
  readonly prevPage: number | null;
  readonly nextPage: number | null;
  readonly error: string | null;
  /** Overall score of the latest graded lessons, oldest first (needs two to draw a line). */
  readonly trend: readonly ChartPoint[];
  readonly trendText: string;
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

export function historyView(
  data: { readonly items: readonly Lesson[]; readonly meta: PageMeta } | null,
  now: Date,
  error: string | null,
  trend: readonly TrendPoint[] = [],
): HistoryView {
  const points = trend.map((t) => ({ label: dateText(t.startedAt, now), value: t.overall }));
  if (data === null) {
    return {
      state: error ? "error" : "loading",
      rows: [],
      emptyText: null,
      pageText: "",
      prevPage: null,
      nextPage: null,
      error,
      trend: [],
      trendText: "",
    };
  }
  const { total, page, limit } = data.meta;
  const pages = Math.max(1, Math.ceil(total / limit));
  return {
    state: "ready",
    rows: data.items.map((x) => lessonRow(x, now)),
    emptyText: total === 0 ? "Chưa có buổi học nào." : null,
    pageText: pages > 1 ? `Trang ${page}/${pages}` : "",
    prevPage: page > 1 ? page - 1 : null,
    nextPage: page < pages ? page + 1 : null,
    error,
    trend: points,
    trendText: trendSummary(points),
  };
}

export interface HistoryHandlers {
  readonly onOpenLesson: (id: string) => void;
  readonly onPage: (page: number) => void;
  readonly onRetry: () => void;
}

export function renderHistory(root: HTMLElement, vm: HistoryView, on: HistoryHandlers): void {
  const children: Node[] = [el("h1", { class: "page-title", text: "Lịch sử học" })];
  if (vm.state === "loading") children.push(el("p", { class: "muted", text: "Đang tải…" }));
  if (vm.error) children.push(errorBox(vm.error, on.onRetry));
  if (vm.trend.length >= 2) {
    children.push(
      el("figure", { class: "trend", "data-testid": "trend" }, [
        lineChart(vm.trend, "Điểm tổng các buổi gần đây"),
        el("figcaption", { class: "muted", text: vm.trendText }),
      ]),
    );
  }
  if (vm.emptyText) children.push(el("p", { class: "muted", text: vm.emptyText }));
  if (vm.rows.length > 0) children.push(lessonList(vm.rows, on.onOpenLesson));
  if (vm.pageText) {
    const prev = el("button", { class: "ghost", type: "button", text: "← Mới hơn" });
    const next = el("button", { class: "ghost", type: "button", text: "Cũ hơn →" });
    prev.disabled = vm.prevPage === null;
    next.disabled = vm.nextPage === null;
    prev.addEventListener("click", () => vm.prevPage !== null && on.onPage(vm.prevPage));
    next.addEventListener("click", () => vm.nextPage !== null && on.onPage(vm.nextPage));
    children.push(
      el("div", { class: "pager" }, [
        prev,
        el("span", { class: "muted", text: vm.pageText }),
        next,
      ]),
    );
  }
  replaceChildren(root, [
    el("div", { class: "history sheet", "data-testid": "history" }, children),
  ]);
}
