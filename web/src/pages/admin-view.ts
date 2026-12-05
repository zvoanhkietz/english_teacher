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
/** At most this many rows a table shows at once; the rest are on its next pages. */
export const TABLE_ROWS = 20;

/** Every paged table of the admin page. */
export type TableId =
  | "low-table"
  | "group-table"
  | "item-table"
  | "learner-table"
  | "action-table"
  | "cost-table";

/** One page of a table's rows. */
export interface Page<T> {
  readonly rows: readonly T[];
  readonly page: number; // 1-based, always within 1..pages
  readonly pages: number; // at least 1
  readonly total: number;
  readonly from: number; // the first row shown, 1-based (0 when there is none)
  readonly to: number;
}

/** The rows of one page; a page past the end shows the last one (rows were removed). */
export function pageOf<T>(rows: readonly T[], page = 1, size = TABLE_ROWS): Page<T> {
  const pages = Math.max(1, Math.ceil(rows.length / size));
  const at = Math.min(pages, Math.max(1, Math.floor(page) || 1));
  const start = (at - 1) * size;
  const shown = rows.slice(start, start + size);
  return {
    rows: shown,
    page: at,
    pages,
    total: rows.length,
    from: shown.length ? start + 1 : 0,
    to: start + shown.length,
  };
}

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

export type NoteFilter = "open" | "all" | Status;

/** Which learners the learners tab lists: everyone, or those in a lesson with Emma now. */
export type LearnerFilter = "all" | "live";
export const NOTE_FILTERS: readonly NoteFilter[] = [
  "open",
  "new",
  "doing",
  "done",
  "ignored",
  "all",
];
export const NOTE_FILTER_LABEL: Readonly<Record<NoteFilter, string>> = {
  open: "Chưa xử lý",
  new: "Mới",
  doing: "Đang xử lý",
  done: "Xong",
  ignored: "Bỏ qua",
  all: "Tất cả",
};
const OPEN: readonly Status[] = ["new", "doing"];

export function matchesStatus(status: Status, f: NoteFilter): boolean {
  if (f === "all") return true;
  if (f === "open") return OPEN.includes(status);
  return status === f;
}

export interface AdminFilters {
  readonly tab: AdminTab;
  /** Learners whose name or account contains this (case and accents ignored). */
  readonly query: string;
  readonly period: Period;
  readonly kind: Kind | null; // null: every kind
  /** Which notes are listed: still open ("Mới" and "Đang xử lý"), all, or one status. */
  readonly status: NoteFilter;
  readonly learners: LearnerFilter;
  /** The page each table is on (1 when it is not here). */
  readonly pages: Readonly<Partial<Record<TableId, number>>>;
}

export const DEFAULT_FILTERS: AdminFilters = {
  tab: "overview",
  query: "",
  period: 30,
  kind: null,
  status: "open",
  learners: "all",
  pages: {},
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

/** The commit that solved a note, or that may have: how it is shown and where it links. */
export interface CommitLink {
  readonly short: string;
  readonly url: string | null;
}

export function commitLink(sha: string, base: string | null): CommitLink | null {
  if (!sha) return null;
  return { short: sha.slice(0, 7), url: base ? `${base}/commit/${sha}` : null };
}

export interface ItemRow extends FeedbackItem {
  readonly kindLabel: string;
  readonly tone: string;
  readonly when: string;
  readonly sourceLabel: string;
  /** "Đã sửa 03/12 · fix: …" for a solved note; "" otherwise. */
  readonly solvedText: string;
  readonly solvedBy: CommitLink | null;
  readonly suggestion: CommitLink | null;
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
  /** The same in two lines for the table: "12 buổi", "3 trong kỳ · 41 phút" */
  readonly lessonsText: string;
  readonly periodText: string;
  readonly stars: string;
  readonly weakest: string;
  readonly issues: readonly string[];
  /** What Claude cost for this learner in the period, if known ("$0.42"). */
  readonly cost: string;
  /** In a lesson with Emma right now: for how long ("12 phút", "vừa vào"); null: not now. */
  readonly live: string | null;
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
  /** How many notes each filter chip would list. */
  readonly noteCounts: Readonly<Record<NoteFilter, number>>;
  readonly learners: readonly LearnerRow[];
  /** How many learners are in a lesson with Emma right now. */
  readonly liveCount: number;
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
    (i) => (f.kind === null || i.kind === f.kind) && matchesStatus(i.status, f.status),
  );
}

export function filterGroups(groups: readonly Group[], kind: Kind | null): Group[] {
  return groups.filter((g) => kind === null || g.kind === kind);
}

function solvedText(item: FeedbackItem, now: Date): string {
  if (item.status !== "done") return "";
  const when = item.resolvedAt ? dateText(item.resolvedAt, now) : "";
  const what = item.resolvedNote || (item.resolvedBy ? "" : "đánh dấu tay");
  return ["Đã sửa", when, what].filter(Boolean).join(" · ");
}

const SOURCE_LABEL: Record<FeedbackItem["source"], string> = {
  grader: "từ bài chấm",
  rating: "từ đánh giá thấp",
  emma: "Emma báo ngay trong buổi học",
};

function itemRow(item: FeedbackItem, now: Date, base: string | null): ItemRow {
  const look = KIND_LOOK[item.kind];
  const open = item.status === "new" || item.status === "doing";
  return {
    ...item,
    kindLabel: look.label,
    tone: look.tone,
    when: item.at ? dateText(item.at, now) : "",
    sourceLabel: SOURCE_LABEL[item.source],
    solvedText: solvedText(item, now),
    solvedBy: item.status === "done" ? commitLink(item.resolvedBy, base) : null,
    suggestion: open ? commitLink(item.suggestedBy, base) : null,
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
    lessonsText: `${card.totalLessons} buổi`,
    periodText: `${card.lessons} trong kỳ · ${card.minutes} phút`,
    stars: card.averageStars === null ? "Chưa đánh giá" : `${card.averageStars.toFixed(1)} ★`,
    weakest: card.weakest ? `${skill} (${card.weakest.band})` : "Chưa đo",
    issues: card.issues.slice(0, 3),
    cost: used ? `$${used.costUsd.toFixed(2)}` : "",
    live: card.liveSince ? liveFor(card.liveSince, now) : null,
    haystack: plain(`${card.name} ${account}`),
  };
}

/** How long a lesson going on now has lasted: "vừa vào", "12 phút", "1 giờ 5 phút". */
export function liveFor(since: string, now: Date): string {
  const at = Date.parse(since);
  const minutes = Number.isNaN(at) ? 0 : Math.max(0, Math.floor((now.getTime() - at) / 60_000));
  if (minutes < 1) return "vừa vào";
  if (minutes < 60) return `${minutes} phút`;
  const rest = minutes % 60;
  return `${Math.floor(minutes / 60)} giờ${rest ? ` ${rest} phút` : ""}`;
}

/** The overview with who is in a lesson now, as GET /api/admin/live last said. */
export function withLive(data: Overview, live: Readonly<Record<string, string>>): Overview {
  return {
    ...data,
    learners: data.learners.map((l) => ({ ...l, liveSince: live[l.profileId] ?? null })),
  };
}

/** Did who is live change (someone came or left)? */
export function liveChanged(data: Overview, live: Readonly<Record<string, string>>): boolean {
  return data.learners.some((l) => (l.liveSince ?? null) !== (live[l.profileId] ?? null));
}

/** The learners the search (and the live filter) let through, most recently active first. */
export function findLearners(
  rows: readonly LearnerRow[],
  query: string,
  only: LearnerFilter = "all",
): LearnerRow[] {
  const wanted = plain(query.trim());
  return rows.filter(
    (r) => (only === "all" || r.live !== null) && (!wanted || r.haystack.includes(wanted)),
  );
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
  noteCounts: { open: 0, new: 0, doing: 0, done: 0, ignored: 0, all: 0 },
  learners: [],
  liveCount: 0,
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
    items: items.map((i) => itemRow(i, now, data.commitBase)),
    noteCounts: noteCounts(data.items, filters.kind),
    learners: [...data.learners]
      // a steady order: learners coming and going live do not move the rows (filter instead)
      .sort((a, b) => (b.lastLessonAt ?? "").localeCompare(a.lastLessonAt ?? ""))
      .map((l) => learnerRow(l, now, data.aiUsage)),
    liveCount: data.learners.filter((l) => l.liveSince !== null).length,
    digest: data.digest,
    aiUsage: data.aiUsage,
  };
}

/** How many notes of each filter there are (for the counts on the filter chips). */
export function noteCounts(
  items: readonly FeedbackItem[],
  kind: Kind | null,
): Readonly<Record<NoteFilter, number>> {
  const shown = items.filter((i) => kind === null || i.kind === kind);
  const count = (f: NoteFilter) => shown.filter((i) => matchesStatus(i.status, f)).length;
  return Object.fromEntries(NOTE_FILTERS.map((f) => [f, count(f)])) as Record<NoteFilter, number>;
}

/** One word for a whole group: still open (being worked on, or new), or closed (done, ignored). */
export function groupStatus(g: Group): Status {
  const n = (s: Status) => g.statuses[s] ?? 0;
  if (g.open > 0) return n("doing") > 0 ? "doing" : "new";
  return n("done") >= n("ignored") ? "done" : "ignored";
}

/** "2 mới · 1 xong" when a group's notes do not all stand in the same place; else "". */
export function groupBreakdown(g: Group): string {
  const parts = STATUS_ORDER.flatMap((s) => {
    const n = g.statuses[s] ?? 0;
    return n > 0 ? [`${n} ${STATUS_LABEL[s].toLowerCase()}`] : [];
  });
  return parts.length > 1 ? parts.join(" · ") : "";
}
const STATUS_ORDER: readonly Status[] = ["new", "doing", "done", "ignored"];

/** The overview after notes changed status (in place, no reload): the notes and their groups. */
export function withStatuses(data: Overview, itemIds: readonly number[], status: Status): Overview {
  const changed = new Set(itemIds);
  const items = data.items.map((i) => (changed.has(i.id) ? { ...i, status } : i));
  const groups = data.groups.map((g) => {
    if (!g.itemIds.some((id) => changed.has(id))) return g;
    const statuses: Record<string, number> = {};
    for (const id of g.itemIds) {
      const now = changed.has(id) ? status : items.find((i) => i.id === id)?.status;
      if (now) statuses[now] = (statuses[now] ?? 0) + 1;
    }
    const open = (statuses.new ?? 0) + (statuses.doing ?? 0);
    return { ...g, statuses, open };
  });
  return { ...data, items, groups };
}

/** The overview after one note's status changed. */
export function withStatus(data: Overview, itemId: number, status: Status): Overview {
  return withStatuses(data, [itemId], status);
}

/** The overview after one action of the digest changed status. */
export function withActionStatus(data: Overview, index: number, status: Status): Overview {
  if (!data.digest) return data;
  const actions = data.digest.actions.map((a, n) => (n === index ? { ...a, status } : a));
  return { ...data, digest: { ...data.digest, actions } };
}

/** The weekly summary as points: one per line as the AI now writes it (2026-12-04), or an older
 *  one-paragraph summary cut into its sentences (a new sentence starts with a capital). */
export function digestPoints(summary: string): string[] {
  const lines = summary
    .split("\n")
    .map((l) => l.replace(/^\s*[-•*]\s*/, "").trim())
    .filter(Boolean);
  if (lines.length !== 1) return lines;
  return (lines[0] ?? "")
    .split(/(?<=[.!?])\s+(?=\p{Lu})/u)
    .map((s) => s.trim())
    .filter(Boolean);
}
