/** The admin page's view-models (pure): what to show from `/api/admin/overview`. */
import type {
  AiUsage,
  Digest,
  FeedbackItem,
  Group,
  Kind,
  LearnerCard,
  Overview,
  Status,
} from "../api/admin-schemas";
import { SKILL_LOOK } from "../ui/competency";
import { dateText } from "./format";

export const PERIODS = [7, 30, 90] as const;
export type Period = (typeof PERIODS)[number];
export const ITEMS_PAGE = 20;

export const KIND_LOOK: Readonly<Record<Kind, { readonly label: string; readonly tone: string }>> =
  {
    issue: { label: "Học viên gặp khó", tone: "coral" },
    problem: { label: "Lỗi hệ thống", tone: "bad" },
    improve: { label: "Cần cải thiện", tone: "sky" },
    enhance: { label: "Tính năng mới", tone: "violet" },
  };
export const STATUS_LABEL: Readonly<Record<Status, string>> = {
  new: "Mới",
  doing: "Đang xử lý",
  done: "Xong",
  ignored: "Bỏ qua",
};
export const PRIORITY_LABEL = { high: "Ưu tiên cao", medium: "Ưu tiên vừa", low: "Ưu tiên thấp" };
export const NO_ACCESS = "Không có quyền xem trang quản trị.";
export const NOTHING_TO_DIGEST = "Chưa có gì để tóm tắt trong khoảng thời gian này.";

/** What the learner picked on the page (kept while the data reloads). */
export interface AdminFilters {
  readonly period: Period;
  readonly kind: Kind | null; // null: every kind
  readonly openOnly: boolean; // "Mới" and "Đang xử lý"
  readonly shown: number; // items shown ("Xem thêm" adds a page)
}

export const DEFAULT_FILTERS: AdminFilters = {
  period: 30,
  kind: null,
  openOnly: true,
  shown: ITEMS_PAGE,
};

export interface StarBar {
  readonly stars: number;
  readonly count: number;
  readonly share: number; // 0..1 of the largest bar
}

export interface LowRatingRow {
  readonly lessonId: string;
  readonly who: string;
  readonly when: string;
  readonly stars: number;
  readonly comment: string;
  readonly reason: string;
  readonly analysing: boolean;
}

export interface ItemRow extends FeedbackItem {
  readonly kindLabel: string;
  readonly tone: string;
  readonly when: string;
  readonly sourceLabel: string;
}

export interface LearnerRow {
  readonly name: string;
  readonly account: string;
  readonly activity: string;
  readonly stars: string;
  readonly weakest: string;
  readonly issues: readonly string[];
}

export interface AdminView {
  readonly state: "loading" | "ready" | "error" | "forbidden";
  readonly error: string | null;
  readonly filters: AdminFilters;
  readonly average: string;
  readonly ratingCount: number;
  readonly bars: readonly StarBar[];
  readonly low: readonly LowRatingRow[];
  readonly groups: readonly Group[];
  readonly items: readonly ItemRow[];
  readonly moreItems: boolean;
  readonly learners: readonly LearnerRow[];
  readonly digest: Digest | null;
  /** What Claude costs per learner; null from a server that does not count it. */
  readonly aiUsage: AiUsage | null;
}

export function starBars(stars: Readonly<Record<string, number>>): readonly StarBar[] {
  const counts = [5, 4, 3, 2, 1].map((n) => ({ stars: n, count: stars[String(n)] ?? 0 }));
  const top = Math.max(1, ...counts.map((c) => c.count));
  return counts.map((c) => ({ ...c, share: c.count / top }));
}

export function filterItems(items: readonly FeedbackItem[], f: AdminFilters): FeedbackItem[] {
  return items.filter(
    (i) =>
      (f.kind === null || i.kind === f.kind) &&
      (!f.openOnly || i.status === "new" || i.status === "doing"),
  );
}

export function filterGroups(groups: readonly Group[], kind: Kind | null): Group[] {
  return groups.filter((g) => kind === null || g.kind === kind);
}

function itemRow(item: FeedbackItem, now: Date): ItemRow {
  const look = KIND_LOOK[item.kind];
  return {
    ...item,
    kindLabel: look.label,
    tone: look.tone,
    when: item.at ? dateText(item.at, now) : "",
    sourceLabel: item.source === "rating" ? "từ đánh giá thấp" : "từ bài chấm",
  };
}

function learnerRow(card: LearnerCard): LearnerRow {
  const skill = card.weakest ? (SKILL_LOOK[card.weakest.skill]?.label ?? card.weakest.skill) : "";
  return {
    name: card.name,
    account: card.account ?? "Trên máy Mac",
    activity: `${card.lessons} buổi · ${card.minutes} phút`,
    stars: card.averageStars === null ? "Chưa đánh giá" : `${card.averageStars.toFixed(1)} ★`,
    weakest: card.weakest ? `Yếu nhất: ${skill} (${card.weakest.band})` : "Chưa đo kỹ năng",
    issues: card.issues.slice(0, 3),
  };
}

function lowRow(r: Overview["ratings"]["low"][number], now: Date): LowRatingRow {
  return {
    lessonId: r.lessonId,
    who: r.profileName || "Học viên",
    when: r.at ? dateText(r.at, now) : "",
    stars: r.stars,
    comment: r.comment,
    reason: r.reasonVi ?? "Đang phân tích…",
    analysing: r.reasonVi === null,
  };
}

const EMPTY_VIEW = {
  average: "—",
  ratingCount: 0,
  bars: starBars({}),
  low: [],
  groups: [],
  items: [],
  moreItems: false,
  learners: [],
  digest: null,
  aiUsage: null,
} as const;

export function adminView(
  data: Overview | null,
  filters: AdminFilters,
  now: Date,
  error: { status: number; message: string } | null,
): AdminView {
  if (error?.status === 404) {
    return { ...EMPTY_VIEW, state: "forbidden", error: NO_ACCESS, filters };
  }
  if (!data) {
    return {
      ...EMPTY_VIEW,
      state: error ? "error" : "loading",
      error: error?.message ?? null,
      filters,
    };
  }
  const items = filterItems(data.items, filters);
  return {
    state: "ready",
    error: null,
    filters,
    average: data.ratings.average === null ? "—" : data.ratings.average.toFixed(1),
    ratingCount: data.ratings.count,
    bars: starBars(data.ratings.stars),
    low: data.ratings.low.map((r) => lowRow(r, now)),
    groups: filterGroups(data.groups, filters.kind),
    items: items.slice(0, filters.shown).map((i) => itemRow(i, now)),
    moreItems: items.length > filters.shown,
    learners: data.learners.map(learnerRow),
    digest: data.digest,
    aiUsage: data.aiUsage,
  };
}

/** The overview after one note's status changed (in place, no reload). */
export function withStatus(data: Overview, itemId: number, status: Status): Overview {
  const items = data.items.map((i) => (i.id === itemId ? { ...i, status } : i));
  return { ...data, items };
}
