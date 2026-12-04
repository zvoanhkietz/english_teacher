/**
 * The admin page (`#/admin`, only for the admin accounts): how satisfied learners are, the
 * problems the grader and the low ratings found, each learner at a glance, and an AI digest.
 */
import type { Digest, Kind, Overview, Status } from "../api/admin-schemas";
import { KINDS, STATUSES } from "../api/admin-schemas";
import { ApiError } from "../api/client";
import { el } from "../ui/dom";
import { lineIcon } from "../ui/icons";
import { pager } from "../ui/pager";
import { costSection, costView } from "./admin-costs";
import {
  type AdminFilters,
  type AdminTab,
  type AdminView,
  adminView,
  type CommitLink,
  DEFAULT_FILTERS,
  digestPoints,
  findLearners,
  groupBreakdown,
  groupStatus,
  type ItemRow,
  KIND_LOOK,
  type LearnerFilter,
  type LearnerRow,
  type LowRatingRow,
  liveChanged,
  NOTE_FILTER_LABEL,
  NOTE_FILTERS,
  NOTHING_TO_DIGEST,
  type NoteFilter,
  PERIODS,
  type Period,
  PRIORITY_LABEL,
  pageOf,
  STATUS_LABEL,
  TAB_LABEL,
  TABS,
  type TableId,
  withActionStatus,
  withLive,
  withStatus,
  withStatuses,
} from "./admin-view";
import { dateText } from "./format";

export interface AdminApi {
  adminOverview(days: number): Promise<Overview>;
  adminSetStatus(itemId: number, status: Status): Promise<void>;
  adminDigest(days: number): Promise<Digest>;
  /** Every note of a group at once (an older server: not offered). */
  adminSetStatuses?(itemIds: readonly number[], status: Status): Promise<void>;
  /** Where one action of the digest stands. */
  adminSetActionStatus?(index: number, status: Status): Promise<Digest>;
  /** Confirm or dismiss a commit Claude suggested for a note. */
  adminAnswerSuggestion?(itemId: number, accept: boolean): Promise<void>;
  /** Who is in a lesson with Emma right now: profile id -> since when. */
  adminLive?(): Promise<Readonly<Record<string, string>>>;
}

/** How often the page asks who is in a lesson now (only while it is open and seen). */
export const LIVE_POLL_MS = 15_000;

export interface AdminHandlers {
  readonly onTab: (tab: AdminTab) => void;
  readonly onQuery: (query: string) => void;
  /** Everyone, or only the learners in a lesson now. */
  readonly onLearnerFilter: (only: LearnerFilter) => void;
  /** Open a learner's profile to help them (read only). */
  readonly onViewProfile: (profileId: string, name: string) => void;
  readonly onPeriod: (p: Period) => void;
  readonly onKind: (k: Kind | null) => void;
  readonly onNoteFilter: (f: NoteFilter) => void;
  /** Show another page of one table. */
  readonly onPage: (table: TableId, page: number) => void;
  readonly onStatus: (itemId: number, status: Status) => void;
  /** Every note of a group at once. */
  readonly onGroupStatus: (itemIds: readonly number[], status: Status) => void;
  /** One action of the AI digest. */
  readonly onActionStatus: (index: number, status: Status) => void;
  /** The admin's answer to "this commit may have solved it". */
  readonly onSuggestion: (itemId: number, accept: boolean) => void;
  readonly onDigest: () => void;
  readonly onRetry: () => void;
}

export interface DigestState {
  readonly busy: boolean;
  readonly message: string | null;
}

const OPEN_STATUS: readonly Status[] = ["new", "doing"];

// ---------- small parts ----------
function section(title: string, icon: Parameters<typeof lineIcon>[0], body: Node[], id: string) {
  return el("section", { class: "sheet admin-card", "data-testid": id }, [
    el("h2", { class: "card-title" }, [lineIcon(icon, 18), el("span", { text: title })]),
    ...body,
  ]);
}

function chip(text: string, pressed: boolean, onClick: () => void): HTMLButtonElement {
  const b = el("button", {
    class: `chip${pressed ? " on" : ""}`,
    type: "button",
    "aria-pressed": String(pressed),
    text,
  });
  b.addEventListener("click", onClick);
  return b;
}

function kindBadge(kind: Kind): HTMLElement {
  const look = KIND_LOOK[kind];
  return el("span", { class: `kind-badge tone-${look.tone}`, text: look.label });
}

function empty(text: string): HTMLElement {
  return el("p", { class: "muted admin-empty", text });
}

/** Which page of a table is shown, and how to show another. */
interface Paging {
  readonly page: number | undefined;
  readonly onPage: (page: number) => void;
}

function paging(vm: AdminView, on: AdminHandlers, id: TableId): Paging {
  return { page: vm.filters.pages[id], onPage: (page) => on.onPage(id, page) };
}

/** A table every section uses: one header row, at most TABLE_ROWS rows with a pager under it
 * for the rest, and on a phone each row becomes a card whose cells are labelled lines
 * (styles/admin.css .admin-table). */
function table(
  testid: TableId,
  headers: readonly string[],
  rows: readonly HTMLElement[],
  paged: Paging,
  cls = "",
): HTMLElement {
  const at = pageOf(rows, paged.page);
  const nav = pager(at, paged.onPage, `${testid}-pager`);
  return el("div", { class: "admin-table-block" }, [
    el("div", { class: "admin-table-wrap" }, [
      el("table", { class: `admin-table${cls ? ` ${cls}` : ""}`, "data-testid": testid }, [
        el("thead", {}, [
          el(
            "tr",
            {},
            headers.map((h) => el("th", { scope: "col", text: h })),
          ),
        ]),
        el("tbody", {}, [...at.rows]),
      ]),
    ]),
    ...(nav ? [nav] : []),
  ]);
}

function cell(label: string, content: string | Node | readonly Node[], cls = ""): HTMLElement {
  const children =
    typeof content === "string" ? [content] : Array.isArray(content) ? content : [content as Node];
  return el("td", { "data-label": label, ...(cls ? { class: cls } : {}) }, children);
}

// ---------- sections ----------
function header(vm: AdminView, on: AdminHandlers): HTMLElement {
  const periods = el("div", { class: "chip-row", role: "group", "aria-label": "Khoảng thời gian" });
  for (const p of PERIODS)
    periods.append(chip(`${p} ngày`, vm.filters.period === p, () => on.onPeriod(p)));
  return el("header", { class: "admin-head" }, [
    el("h1", { class: "page-title", text: "Quản trị" }),
    periods,
  ]);
}

function tabBar(vm: AdminView, on: AdminHandlers): HTMLElement {
  const bar = el("nav", { class: "admin-tabs", role: "tablist", "aria-label": "Mục quản trị" });
  for (const tab of TABS) {
    const on_ = vm.filters.tab === tab;
    const b = el("button", {
      class: `admin-tab${on_ ? " on" : ""}`,
      type: "button",
      role: "tab",
      "aria-selected": String(on_),
      "data-tab": tab,
      text: TAB_LABEL[tab],
    });
    if (tab === "learners" && vm.liveCount > 0) {
      b.append(
        el("span", {
          class: "live-count",
          "data-testid": "live-count",
          title: `${vm.liveCount} học viên đang học với Emma`,
          text: String(vm.liveCount),
        }),
      );
    }
    b.addEventListener("click", () => on.onTab(tab));
    bar.append(b);
  }
  return bar;
}

function satisfaction(vm: AdminView, on: AdminHandlers): HTMLElement {
  const bars = el("div", { class: "star-bars", role: "list", "aria-label": "Phân bố số sao" });
  for (const b of vm.bars) {
    const fill = el("span", { class: "star-fill" });
    fill.style.width = `${Math.round(b.share * 100)}%`;
    bars.append(
      el(
        "div",
        { class: "star-bar", role: "listitem", "aria-label": `${b.stars} sao: ${b.count}` },
        [
          el("span", { class: "star-bar-label", text: `${b.stars} ★` }),
          el("span", { class: "star-track" }, [fill]),
          el("span", { class: "star-bar-count", text: String(b.count) }),
        ],
      ),
    );
  }
  const head = el("div", { class: "avg-line" }, [
    el("strong", { class: "avg-value", text: vm.average }),
    el("span", { class: "muted", text: ` / 5 · ${vm.ratingCount} đánh giá` }),
  ]);
  const low = vm.low.length
    ? table(
        "low-table",
        ["Lúc", "Học viên", "Sao", "Nhận xét", "Lý do (AI suy luận)"],
        vm.low.map((r) => lowItem(r)),
        paging(vm, on, "low-table"),
      )
    : empty("Không có đánh giá thấp (≤ 2 sao).");
  return section(
    "Mức hài lòng",
    "star",
    [head, bars, el("h3", { text: "Đánh giá thấp" }), low],
    "admin-ratings",
  );
}

/** A low rating: the admin reads the summary, never the learner's own lesson. */
function lowItem(r: LowRatingRow): HTMLElement {
  return el("tr", {}, [
    cell("Lúc", r.when, "nowrap muted"),
    cell("Học viên", r.who, "strong"),
    cell("Sao", "★".repeat(r.stars), "nowrap"),
    cell("Nhận xét", r.comment ? `“${r.comment}”` : "—", "low-comment"),
    cell("Lý do (AI suy luận)", r.reason, r.analysing ? "muted" : ""),
  ]);
}

function groupsSection(vm: AdminView, on: AdminHandlers): HTMLElement {
  const filters = el("div", { class: "chip-row", role: "group", "aria-label": "Loại" }, [
    chip("Tất cả", vm.filters.kind === null, () => on.onKind(null)),
    ...KINDS.map((k) => chip(KIND_LOOK[k].label, vm.filters.kind === k, () => on.onKind(k))),
  ]);
  const rows = vm.groups.map((g) =>
    el("tr", { class: g.open === 0 ? "is-closed" : "" }, [
      cell("Loại", kindBadge(g.kind), "nowrap"),
      cell("Khu vực", g.area, "strong"),
      cell("Gần nhất", g.latestVi),
      cell("Số lần", String(g.count), "num"),
      cell("Học viên", String(g.learners), "num"),
      cell("Chưa xử lý", String(g.open), "num"),
      cell("Trạng thái", [
        picker(groupStatus(g), `Trạng thái cả nhóm ${g.area}`, (s) =>
          on.onGroupStatus(g.itemIds, s),
        ),
        ...(groupBreakdown(g)
          ? [el("span", { class: "muted breakdown", text: groupBreakdown(g) })]
          : []),
        ...(g.recurred > 0
          ? [el("span", { class: "flag recurred", text: `Tái diễn (${g.recurred})` })]
          : []),
        ...(g.suggested > 0
          ? [el("span", { class: "flag suggested", text: `${g.suggested} có thể đã xong` })]
          : []),
      ]),
    ]),
  );
  const list = rows.length
    ? table(
        "group-table",
        ["Loại", "Khu vực", "Gần nhất", "Số lần", "Học viên", "Chưa xử lý", "Trạng thái"],
        rows,
        paging(vm, on, "group-table"),
      )
    : empty("Chưa có vấn đề nào.");
  return section("Vấn đề nổi bật", "flag", [filters, list], "admin-groups");
}

/** A status picker; its colour follows the status (styles/admin.css .status-select). */
function picker(current: Status, label: string, onChange: (s: Status) => void): HTMLSelectElement {
  const select = el("select", {
    "aria-label": label,
    class: `status-select is-${current}`,
    "data-testid": "status-select",
  });
  for (const s of STATUSES) {
    const option = el("option", { value: s, text: STATUS_LABEL[s] });
    option.selected = s === current;
    select.append(option);
  }
  select.addEventListener("change", () => onChange(select.value as Status));
  return select;
}

function commitChip(link: CommitLink): HTMLElement {
  return link.url
    ? el("a", {
        class: "commit",
        href: link.url,
        target: "_blank",
        rel: "noopener noreferrer",
        text: link.short,
        title: "Xem thay đổi trên GitHub",
      })
    : el("code", { class: "commit", text: link.short });
}

/** A note's status, and under it what the code says about it. */
function statusCell(item: ItemRow, on: AdminHandlers): Node[] {
  const out: Node[] = [picker(item.status, "Trạng thái", (s) => on.onStatus(item.id, s))];
  if (item.recurred) {
    out.push(
      el("span", {
        class: "flag recurred",
        text: "Tái diễn",
        title: "Đã sửa, nhưng sau đó lại có ghi chú mới giống vậy",
      }),
    );
  }
  if (item.solvedText) {
    out.push(
      el("span", { class: "solved muted" }, [
        item.solvedText,
        ...(item.solvedBy ? [" · ", commitChip(item.solvedBy)] : []),
      ]),
    );
  }
  if (item.suggestion) {
    const yes = el("button", { class: "ghost small", type: "button", text: "Đúng, xong rồi" });
    yes.addEventListener("click", () => on.onSuggestion(item.id, true));
    const no = el("button", { class: "ghost small", type: "button", text: "Không phải" });
    no.addEventListener("click", () => on.onSuggestion(item.id, false));
    out.push(
      el("div", { class: "suggestion", "data-testid": "suggestion" }, [
        el("span", { class: "flag suggested" }, ["Có thể đã xong · ", commitChip(item.suggestion)]),
        ...(item.suggestedWhy ? [el("span", { class: "muted", text: item.suggestedWhy })] : []),
        el("span", { class: "suggestion-actions" }, [yes, no]),
      ]),
    );
  }
  return out;
}

function itemsSection(vm: AdminView, on: AdminHandlers): HTMLElement {
  const filter = el("div", { class: "chip-row" }, [
    ...NOTE_FILTERS.map((f) =>
      chip(`${NOTE_FILTER_LABEL[f]} (${vm.noteCounts[f]})`, vm.filters.status === f, () =>
        on.onNoteFilter(f),
      ),
    ),
  ]);
  const rows = vm.items.map((i) =>
    el(
      "tr",
      { "data-testid": "admin-item", class: OPEN_STATUS.includes(i.status) ? "" : "is-closed" },
      [
        cell("Lúc", i.when, "nowrap muted"),
        cell("Học viên", i.profileName || "Học viên", "strong"),
        cell("Loại", kindBadge(i.kind), "nowrap"),
        cell("Nội dung", [
          el("span", { text: i.textVi }),
          ...(i.quote
            ? [el("span", { class: "item-quote", lang: "en", text: `“${i.quote}”` })]
            : []),
        ]),
        cell("Khu vực · nguồn", `${i.area || "khác"} · ${i.sourceLabel}`, "muted"),
        cell("Trạng thái", statusCell(i, on), "status-cell"),
      ],
    ),
  );
  const body: Node[] = [filter];
  body.push(
    rows.length
      ? table(
          "item-table",
          ["Lúc", "Học viên", "Loại", "Nội dung", "Khu vực · nguồn", "Trạng thái"],
          rows,
          paging(vm, on, "item-table"),
        )
      : empty("Không có ghi chú nào."),
  );
  return section("Ghi chú chi tiết", "book", body, "admin-items");
}

/** "● Live · 12 phút" while talking with Emma, "○ Offline" otherwise: every row says. */
function liveBadge(lasted: string | null): HTMLElement {
  const live = lasted !== null;
  return el(
    "span",
    {
      class: `live-badge${live ? "" : " is-off"}`,
      "data-testid": live ? "live-badge" : "offline-badge",
      title: live ? `Đang học với Emma (${lasted})` : "Không ở trong buổi học nào",
    },
    [
      el("span", { class: "live-dot", "aria-hidden": "true" }),
      el("span", { text: live ? `Live · ${lasted}` : "Offline" }),
    ],
  );
}

function learnerLine(l: LearnerRow, on: AdminHandlers): HTMLElement {
  const open = el(
    "button",
    {
      class: "ghost small",
      type: "button",
      "data-testid": "view-profile",
      "aria-label": `Xem hồ sơ của ${l.name}`,
    },
    [lineIcon("user", 16), el("span", { text: "Xem hồ sơ" })],
  );
  open.addEventListener("click", () => on.onViewProfile(l.profileId, l.name));
  const issues = l.issues.length
    ? el(
        "ul",
        { class: "learner-issues" },
        l.issues.map((t) => el("li", { text: t })),
      )
    : null;
  return el("tr", { "data-profile": l.profileId }, [
    // the flex column lives inside the cell: a <td> made flex leaves the table and its line
    el("td", { class: "learner-cell" }, [
      el("div", { class: "learner-who" }, [
        el("span", { class: "learner-name" }, [el("strong", { text: l.name }), liveBadge(l.live)]),
        el("span", { class: "muted learner-mail", title: l.account, text: l.account }),
        el("span", { class: "muted", text: l.who }),
      ]),
    ]),
    el("td", { "data-label": "Lần học gần nhất", class: "nowrap", text: l.last }),
    el("td", { "data-label": "Số buổi", class: "learner-count" }, [
      el("strong", { text: l.lessonsText }),
      el("span", { class: "muted", text: l.periodText }),
    ]),
    el("td", { "data-label": "Đánh giá", class: "nowrap", text: l.stars }),
    el("td", { "data-label": "Kỹ năng yếu nhất" }, [
      el("span", { text: l.weakest }),
      ...(issues ? [issues] : []),
    ]),
    el("td", { "data-label": "Chi phí AI", class: "num", text: l.cost || "—" }),
    el("td", { class: "learner-open" }, [open]),
  ]);
}

function learnersSection(vm: AdminView, on: AdminHandlers): HTMLElement {
  const search = el("input", {
    class: "admin-search",
    type: "search",
    placeholder: "Tìm theo tên hoặc email…",
    "aria-label": "Tìm học viên",
    "data-testid": "learner-search",
    value: vm.filters.query,
  });
  search.addEventListener("input", () => on.onQuery(search.value));
  const shown = findLearners(vm.learners, vm.filters.query, vm.filters.learners);
  const only = vm.filters.learners;
  const filter = el("div", { class: "chip-row", role: "group", "aria-label": "Lọc học viên" }, [
    chip(`Tất cả (${vm.learners.length})`, only === "all", () => on.onLearnerFilter("all")),
    chip(`Đang live (${vm.liveCount})`, only === "live", () => on.onLearnerFilter("live")),
  ]);
  const body = shown.length
    ? table(
        "learner-table",
        [
          "Học viên",
          "Lần học gần nhất",
          "Số buổi",
          "Đánh giá",
          "Kỹ năng yếu nhất",
          "Chi phí AI",
          "",
        ],
        shown.map((l) => learnerLine(l, on)),
        paging(vm, on, "learner-table"),
        "learner-table",
      )
    : empty(
        only === "live" && !vm.filters.query.trim()
          ? "Lúc này không có học viên nào đang học với Emma."
          : vm.learners.length
            ? "Không có học viên nào khớp."
            : "Chưa có học viên.",
      );
  return section(
    `Học viên (${shown.length}/${vm.learners.length})`,
    "user",
    [
      search,
      filter,
      el("p", {
        class: "muted admin-note",
        text: "“Xem hồ sơ” mở các trang của học viên như họ thấy, để hỗ trợ: chỉ xem, không đổi được gì.",
      }),
      body,
    ],
    "admin-learners",
  );
}

function digestSection(
  vm: AdminView,
  state: DigestState,
  on: AdminHandlers,
  now: Date,
): HTMLElement {
  const make = el("button", { class: "primary", type: "button", "data-testid": "make-digest" }, [
    lineIcon("sparkles", 16),
    el("span", { text: state.busy ? "Đang tóm tắt… (có thể mất một phút)" : "Tạo tóm tắt mới" }),
  ]);
  make.disabled = state.busy;
  make.addEventListener("click", on.onDigest);
  const body: Node[] = [];
  const d = vm.digest;
  if (d) {
    body.push(
      el("p", { class: "muted", text: d.createdAt ? `Tạo ${dateText(d.createdAt, now)}` : "" }),
      el(
        "ul",
        { class: "digest-points", "data-testid": "digest-summary" },
        digestPoints(d.summary_vi).map((t) => el("li", { text: t })),
      ),
      table(
        "action-table",
        ["#", "Ưu tiên", "Loại", "Việc cần làm", "Vì sao", "Trạng thái"],
        d.actions.map((a, n) =>
          el("tr", { class: OPEN_STATUS.includes(a.status) ? "" : "is-closed" }, [
            cell("#", String(n + 1), "num muted"),
            cell(
              "Ưu tiên",
              el("span", { class: `prio prio-${a.priority}`, text: PRIORITY_LABEL[a.priority] }),
              "nowrap",
            ),
            cell("Loại", kindBadge(a.kind), "nowrap"),
            cell("Việc cần làm", a.title_vi, "strong"),
            cell("Vì sao", a.why_vi, "muted"),
            cell(
              "Trạng thái",
              picker(a.status, `Trạng thái: ${a.title_vi}`, (st) => on.onActionStatus(n, st)),
            ),
          ]),
        ),
        paging(vm, on, "action-table"),
      ),
    );
  } else {
    body.push(empty("Chưa có bản tóm tắt nào."));
  }
  if (state.message)
    body.push(el("p", { class: "form-error", role: "status", text: state.message }));
  body.push(make);
  return section("Tóm tắt tuần (AI)", "sparkles", body, "admin-digest");
}

export function renderAdmin(
  root: HTMLElement,
  vm: AdminView,
  digest: DigestState,
  on: AdminHandlers,
  now: Date,
): void {
  const costs = costView(vm.aiUsage);
  if (vm.state === "forbidden") {
    root.replaceChildren(
      el("h1", { class: "page-title", text: "Quản trị" }),
      empty(vm.error ?? ""),
    );
    return;
  }
  const children: Node[] = [header(vm, on)];
  if (vm.state === "loading") children.push(el("p", { class: "muted", text: "Đang tải…" }));
  if (vm.state === "error") {
    const retry = el("button", { class: "ghost", type: "button", text: "Thử lại" });
    retry.addEventListener("click", on.onRetry);
    children.push(
      el("div", { class: "error-box", role: "alert" }, [
        el("span", { text: vm.error ?? "" }),
        retry,
      ]),
    );
  }
  if (vm.state === "ready") {
    const panes: Readonly<Record<AdminTab, readonly HTMLElement[]>> = {
      overview: [satisfaction(vm, on), digestSection(vm, digest, on, now), groupsSection(vm, on)],
      learners: [learnersSection(vm, on)],
      notes: [itemsSection(vm, on)],
      costs: costs
        ? [costSection(costs, paging(vm, on, "cost-table"))]
        : [empty("Máy chủ chưa đếm chi phí AI.")],
    };
    const tab = vm.filters.tab;
    children.push(
      tabBar(vm, on),
      el(
        "div",
        { class: `admin-grid tab-${tab}`, role: "tabpanel", "data-testid": `admin-tab-${tab}` },
        [...panes[tab]],
      ),
    );
  }
  root.replaceChildren(el("div", { class: "admin-page", "data-testid": "admin-page" }, children));
}

// ---------- the page: loads, keeps the filters, changes statuses in place ----------
export interface AdminPageDeps {
  readonly root: HTMLElement;
  readonly api: AdminApi;
  readonly now: () => Date;
  /** Still on this page? (the learner may have moved on while it loaded) */
  readonly current: () => boolean;
  /** Open a learner's profile to help them (support view, read only). */
  readonly viewProfile?: (profileId: string, name: string) => void;
}

export class AdminPage {
  private filters: AdminFilters = DEFAULT_FILTERS;
  private data: Overview | null = null;
  private error: { status: number; message: string } | null = null;
  private digest: DigestState = { busy: false, message: null };
  private liveTimer: ReturnType<typeof setInterval> | null = null;
  private livePolls = 0;

  constructor(private readonly deps: AdminPageDeps) {}

  async load(): Promise<void> {
    this.data = null;
    this.error = null;
    this.paint();
    this.watchLive();
    try {
      this.data = await this.deps.api.adminOverview(this.filters.period);
    } catch (e) {
      this.error = errorOf(e);
    }
    if (this.deps.current()) this.paint();
  }

  paint(): void {
    const vm = adminView(this.data, this.filters, this.deps.now(), this.error);
    renderAdmin(this.deps.root, vm, this.digest, this.handlers(), this.deps.now());
  }

  private set(patch: Partial<AdminFilters>, reload = false): void {
    this.filters = { ...this.filters, ...patch };
    if (reload) void this.load();
    else this.paint();
  }

  private handlers(): AdminHandlers {
    return {
      onTab: (tab) => this.set({ tab }),
      onQuery: (query) => this.query(query),
      onLearnerFilter: (learners) => this.set({ learners, pages: this.firstPage("learner-table") }),
      onViewProfile: (id, name) => this.deps.viewProfile?.(id, name),
      onPeriod: (period) => this.set({ period, pages: {} }, true),
      onKind: (kind) => this.set({ kind, pages: this.firstPage("group-table", "item-table") }),
      onNoteFilter: (status) => this.set({ status, pages: this.firstPage("item-table") }),
      onGroupStatus: (ids, status) => void this.changeStatuses(ids, status),
      onActionStatus: (index, status) => void this.changeActionStatus(index, status),
      onSuggestion: (id, accept) => void this.answerSuggestion(id, accept),
      onPage: (table, page) => this.showPage(table, page),
      onStatus: (id, status) => void this.changeStatus(id, status),
      onDigest: () => void this.makeDigest(),
      onRetry: () => void this.load(),
    };
  }

  /** Another page of a table, read from its top (the pager is at its bottom). */
  private showPage(table: TableId, page: number): void {
    this.set({ pages: { ...this.filters.pages, [table]: page } });
    const card = this.deps.root.querySelector(`[data-testid="${table}"]`)?.closest(".admin-card");
    card?.scrollIntoView?.({ block: "start", behavior: "smooth" });
  }

  /** These tables start again at their first page (what they list changed). */
  private firstPage(...tables: readonly TableId[]): AdminFilters["pages"] {
    const pages = { ...this.filters.pages };
    for (const t of tables) delete pages[t];
    return pages;
  }

  /** Typing in the search: redraw, then give the focus back to the box (it was redrawn). */
  private query(query: string): void {
    this.set({ query, pages: this.firstPage("learner-table") });
    const box = this.deps.root.querySelector<HTMLInputElement>("[data-testid=learner-search]");
    if (box) {
      box.focus();
      box.setSelectionRange(query.length, query.length);
    }
  }

  /** Every note of a group at once: shown at once, put back if the server says no. */
  async changeStatuses(itemIds: readonly number[], status: Status): Promise<void> {
    const setMany = this.deps.api.adminSetStatuses?.bind(this.deps.api);
    if (!setMany || itemIds.length === 0) return;
    const before = this.data;
    if (before) this.data = withStatuses(before, itemIds, status);
    this.paint();
    try {
      await setMany(itemIds, status);
    } catch {
      this.data = before;
      this.paint();
    }
  }

  /** The admin answered a suggestion: ask again for the overview (the note may be done). */
  async answerSuggestion(itemId: number, accept: boolean): Promise<void> {
    const answer = this.deps.api.adminAnswerSuggestion?.bind(this.deps.api);
    if (!answer) return;
    try {
      await answer(itemId, accept);
    } catch {
      // the overview below shows what the server holds
    }
    await this.reload();
  }

  /** Ask now and then who is in a lesson, while this page is open (one timer at most). */
  private watchLive(): void {
    if (this.liveTimer !== null || !this.deps.api.adminLive) return;
    this.liveTimer = setInterval(() => void this.refreshLive(), LIVE_POLL_MS);
  }

  /** Who is live now: redrawn when someone came or left, and about once a minute while
   * someone is live (their lesson's length moves on). Stops when the admin left the page. */
  async refreshLive(): Promise<void> {
    if (!this.deps.current()) {
      if (this.liveTimer !== null) clearInterval(this.liveTimer);
      this.liveTimer = null;
      return;
    }
    const ask = this.deps.api.adminLive?.bind(this.deps.api);
    if (!ask || !this.data || (typeof document !== "undefined" && document.hidden)) return;
    let live: Readonly<Record<string, string>>;
    try {
      live = await ask();
    } catch {
      return; // the next poll tries again
    }
    if (!this.data || !this.deps.current()) return;
    this.livePolls += 1;
    const changed = liveChanged(this.data, live);
    const tick = Object.keys(live).length > 0 && this.livePolls % 4 === 0;
    if (!changed && !tick) return;
    this.data = withLive(this.data, live);
    this.paintKeepingSearch();
  }

  /** Redraw, and give the focus back to the learner search if it had it. */
  private paintKeepingSearch(): void {
    const box = this.deps.root.querySelector<HTMLInputElement>("[data-testid=learner-search]");
    const typing = box !== null && box === document.activeElement;
    this.paint();
    if (typing) {
      const again = this.deps.root.querySelector<HTMLInputElement>("[data-testid=learner-search]");
      again?.focus();
      again?.setSelectionRange(again.value.length, again.value.length);
    }
  }

  /** The overview again, keeping what is on screen until it arrives. */
  private async reload(): Promise<void> {
    try {
      this.data = await this.deps.api.adminOverview(this.filters.period);
    } catch {
      return;
    }
    if (this.deps.current()) this.paint();
  }

  /** One action of the digest. */
  async changeActionStatus(index: number, status: Status): Promise<void> {
    const setOne = this.deps.api.adminSetActionStatus?.bind(this.deps.api);
    if (!setOne) return;
    const before = this.data;
    if (before) this.data = withActionStatus(before, index, status);
    this.paint();
    try {
      await setOne(index, status);
    } catch {
      this.data = before;
      this.paint();
    }
  }

  async changeStatus(itemId: number, status: Status): Promise<void> {
    const before = this.data;
    if (before) this.data = withStatus(before, itemId, status);
    this.paint();
    try {
      await this.deps.api.adminSetStatus(itemId, status);
    } catch {
      this.data = before; // the server said no: show what it really holds
      this.paint();
    }
  }

  async makeDigest(): Promise<void> {
    this.digest = { busy: true, message: null };
    this.paint();
    try {
      const made = await this.deps.api.adminDigest(this.filters.period);
      if (this.data) this.data = { ...this.data, digest: made };
      this.digest = { busy: false, message: null };
    } catch (e) {
      const message =
        e instanceof ApiError && e.status === 422 ? NOTHING_TO_DIGEST : errorOf(e).message;
      this.digest = { busy: false, message };
    }
    if (this.deps.current()) this.paint();
  }
}

function errorOf(e: unknown): { status: number; message: string } {
  if (e instanceof ApiError) return { status: e.status, message: e.messageVi };
  return { status: 0, message: "Không tải được dữ liệu. Thử lại nhé." };
}
