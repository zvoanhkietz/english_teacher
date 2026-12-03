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
/** The page's tabs: an overview, the learners (support), the notes, what Claude costs. */
export const TABS = ["overview", "learners", "notes", "costs"] as const;
export type AdminTab = (typeof TABS)[number];
export const TAB_LABEL: Readonly<Record<AdminTab, string>> = {
  overview: "Tổng quan",
  learners: "Học viên",
  notes: "Góp ý",
  costs: "Chi phí AI",
};

export interface AdminFilters {
  readonly tab: AdminTab;
  /** Learners whose name or account contains this (case and accents ignored). */
  readonly query: string;
  readonly period: Period;
  readonly kind: Kind | null; // null: every kind
  readonly openOnly: boolean; // "Mới" and "Đang xử lý"
  readonly shown: number; // items shown ("Xem thêm" adds a page)
}

export const DEFAULT_FILTERS: AdminFilters = {
  tab: "overview",
  query: "",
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
  readonly profileId: string;
  readonly name: string;
  readonly account: string;
  /** "Người lớn · A2", "Trẻ em · chưa xếp lớp" */
  readonly who: string;
  /** "Hôm nay 10:50", "Chưa học buổi nào" */
  readonly last: string;
  /** "12 buổi (3 trong kỳ · 41 phút)" */
  readonly activity: string;
  readonly stars: string;
  readonly weakest: string;
  readonly issues: readonly string[];
  /** What Claude cost for this learner in the period, if known ("$0.42"). */
  readonly cost: string;
  /** Lower-case, without accents: what the search looks in. */
  readonly haystack: string;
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

/** For searching: lower case, accents gone ("Trung" finds "trung", "Kiệt" finds "kiet"). */
export function plain(text: string): string {
  return text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .toLowerCase();
}

function learnerRow(card: LearnerCard, now: Date, costs: AiUsage | null): LearnerRow {
  const skill = card.weakest ? (SKILL_LOOK[card.weakest.skill]?.label ?? card.weakest.skill) : "";
  const account = card.account ?? "Trên máy Mac";
  const used = costs?.learners.find((l) => l.profileId === card.profileId);
  return {
    profileId: card.profileId,
    name: card.name,
    account,
    who: `${card.kind === "child" ? "Trẻ em" : "Người lớn"} · ${card.cefr ?? "chưa xếp lớp"}`,
    last: card.lastLessonAt ? dateText(card.lastLessonAt, now) : "Chưa học buổi nào",
    activity: `${card.totalLessons} buổi (${card.lessons} trong kỳ · ${card.minutes} phút)`,
    stars: card.averageStars === null ? "Chưa đánh giá" : `${card.averageStars.toFixed(1)} ★`,
    weakest: card.weakest ? `${skill} (${card.weakest.band})` : "Chưa đo",
    issues: card.issues.slice(0, 3),
    cost: used ? `$${used.costUsd.toFixed(2)}` : "",
    haystack: plain(`${card.name} ${account}`),
  };
}

/** The learners the search lets through, most recently active first. */
export function findLearners(rows: readonly LearnerRow[], query: string): LearnerRow[] {
  const wanted = plain(query.trim());
  return rows.filter((r) => !wanted || r.haystack.includes(wanted));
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
    learners: [...data.learners]
      .sort((a, b) => (b.lastLessonAt ?? "").localeCompare(a.lastLessonAt ?? ""))
      .map((l) => learnerRow(l, now, data.aiUsage)),
    digest: data.digest,
    aiUsage: data.aiUsage,
  };
}

/** The overview after one note's status changed (in place, no reload). */
export function withStatus(data: Overview, itemId: number, status: Status): Overview {
  const items = data.items.map((i) => (i.id === itemId ? { ...i, status } : i));
  return { ...data, items };
}
