/**
 * The admin page (`#/admin`, only for the admin accounts): how satisfied learners are, the
 * problems the grader and the low ratings found, each learner at a glance, and an AI digest.
 */
import type { Digest, Kind, Overview, Status } from "../api/admin-schemas";
import { KINDS, STATUSES } from "../api/admin-schemas";
import { ApiError } from "../api/client";
import { el } from "../ui/dom";
import { lineIcon } from "../ui/icons";
import { loadMoreButton } from "../ui/load-more";
import { costSection, costView } from "./admin-costs";
import {
  type AdminFilters,
  type AdminTab,
  type AdminView,
  adminView,
  DEFAULT_FILTERS,
  findLearners,
  ITEMS_PAGE,
  type ItemRow,
  KIND_LOOK,
  type LearnerRow,
  type LowRatingRow,
  NOTHING_TO_DIGEST,
  PERIODS,
  type Period,
  PRIORITY_LABEL,
  STATUS_LABEL,
  TAB_LABEL,
  TABS,
  withStatus,
} from "./admin-view";
import { dateText } from "./format";

export interface AdminApi {
  adminOverview(days: number): Promise<Overview>;
  adminSetStatus(itemId: number, status: Status): Promise<void>;
  adminDigest(days: number): Promise<Digest>;
}

export interface AdminHandlers {
  readonly onTab: (tab: AdminTab) => void;
  readonly onQuery: (query: string) => void;
  /** Open a learner's profile to help them (read only). */
  readonly onViewProfile: (profileId: string, name: string) => void;
  readonly onPeriod: (p: Period) => void;
  readonly onKind: (k: Kind | null) => void;
  readonly onOpenOnly: (open: boolean) => void;
  readonly onMore: () => void;
  readonly onStatus: (itemId: number, status: Status) => void;
  readonly onDigest: () => void;
  readonly onRetry: () => void;
}

export interface DigestState {
  readonly busy: boolean;
  readonly message: string | null;
}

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
    b.addEventListener("click", () => on.onTab(tab));
    bar.append(b);
  }
  return bar;
}

function satisfaction(vm: AdminView): HTMLElement {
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
    ? el(
        "ul",
        { class: "low-list" },
        vm.low.map((r) => lowItem(r)),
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
  return el("li", { class: "low-item" }, [
    el("div", { class: "low-head" }, [
      el("strong", { text: `${r.who} · ${"★".repeat(r.stars)}` }),
      el("span", { class: "muted", text: r.when }),
    ]),
    r.comment ? el("p", { class: "low-comment", text: `“${r.comment}”` }) : el("span"),
    el("p", { class: `low-reason${r.analysing ? " muted" : ""}` }, [
      el("strong", { text: "Lý do (AI suy luận): " }),
      r.reason,
    ]),
  ]);
}

function groupsSection(vm: AdminView, on: AdminHandlers): HTMLElement {
  const filters = el("div", { class: "chip-row", role: "group", "aria-label": "Loại" }, [
    chip("Tất cả", vm.filters.kind === null, () => on.onKind(null)),
    ...KINDS.map((k) => chip(KIND_LOOK[k].label, vm.filters.kind === k, () => on.onKind(k))),
  ]);
  const rows = vm.groups.map((g) =>
    el("li", { class: "group-row" }, [
      el("div", { class: "group-head" }, [kindBadge(g.kind), el("strong", { text: g.area })]),
      el("p", { text: g.latestVi }),
      el("p", {
        class: "muted",
        text: `${g.count} lần · ${g.learners} học viên · ${g.open} chưa xử lý`,
      }),
    ]),
  );
  const list = rows.length ? el("ul", { class: "group-list" }, rows) : empty("Chưa có vấn đề nào.");
  return section("Vấn đề nổi bật", "flag", [filters, list], "admin-groups");
}

function statusSelect(item: ItemRow, on: AdminHandlers): HTMLSelectElement {
  const select = el("select", { "aria-label": "Trạng thái" });
  for (const s of STATUSES) {
    const option = el("option", { value: s, text: STATUS_LABEL[s] });
    option.selected = s === item.status;
    select.append(option);
  }
  select.addEventListener("change", () => on.onStatus(item.id, select.value as Status));
  return select;
}

function itemsSection(vm: AdminView, on: AdminHandlers): HTMLElement {
  const filter = el("div", { class: "chip-row" }, [
    chip("Chưa xử lý", vm.filters.openOnly, () => on.onOpenOnly(true)),
    chip("Tất cả", !vm.filters.openOnly, () => on.onOpenOnly(false)),
  ]);
  const rows = vm.items.map((i) =>
    el("li", { class: "item-row", "data-testid": "admin-item" }, [
      el("div", { class: "group-head" }, [
        kindBadge(i.kind),
        el("span", { class: "muted", text: `${i.profileName || "Học viên"} · ${i.when}` }),
      ]),
      el("p", { text: i.textVi }),
      i.quote ? el("p", { class: "item-quote", lang: "en", text: `“${i.quote}”` }) : el("span"),
      el("div", { class: "item-foot" }, [
        el("span", { class: "muted", text: `${i.area || "khác"} · ${i.sourceLabel}` }),
        statusSelect(i, on),
      ]),
    ]),
  );
  const body: Node[] = [filter];
  body.push(rows.length ? el("ul", { class: "item-list" }, rows) : empty("Không có ghi chú nào."));
  if (vm.moreItems) body.push(loadMoreButton(on.onMore));
  return section("Ghi chú chi tiết", "book", body, "admin-items");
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
    el("td", { class: "learner-who" }, [
      el("strong", { text: l.name }),
      el("span", { class: "muted", text: l.account }),
      el("span", { class: "muted", text: l.who }),
    ]),
    el("td", { "data-label": "Lần học gần nhất", text: l.last }),
    el("td", { "data-label": "Số buổi", text: l.activity }),
    el("td", { "data-label": "Đánh giá", text: l.stars }),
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
  const shown = findLearners(vm.learners, vm.filters.query);
  const body = shown.length
    ? el("table", { class: "learner-table", "data-testid": "learner-table" }, [
        el("thead", {}, [
          el(
            "tr",
            {},
            [
              "Học viên",
              "Lần học gần nhất",
              "Số buổi",
              "Đánh giá",
              "Kỹ năng yếu nhất",
              "Chi phí AI",
              "",
            ].map((h) => el("th", { scope: "col", text: h })),
          ),
        ]),
        el(
          "tbody",
          {},
          shown.map((l) => learnerLine(l, on)),
        ),
      ])
    : empty(vm.learners.length ? "Không có học viên nào khớp." : "Chưa có học viên.");
  return section(
    `Học viên (${shown.length}/${vm.learners.length})`,
    "user",
    [
      search,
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
      el("p", { text: d.summary_vi }),
      el(
        "ol",
        { class: "action-list" },
        d.actions.map((a) =>
          el("li", { class: "action-row" }, [
            el("div", { class: "group-head" }, [
              el("span", { class: `prio prio-${a.priority}`, text: PRIORITY_LABEL[a.priority] }),
              kindBadge(a.kind),
            ]),
            el("strong", { text: a.title_vi }),
            el("p", { class: "muted", text: a.why_vi }),
          ]),
        ),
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
      overview: [satisfaction(vm), digestSection(vm, digest, on, now), groupsSection(vm, on)],
      learners: [learnersSection(vm, on)],
      notes: [itemsSection(vm, on)],
      costs: costs ? [costSection(costs)] : [empty("Máy chủ chưa đếm chi phí AI.")],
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

  constructor(private readonly deps: AdminPageDeps) {}

  async load(): Promise<void> {
    this.data = null;
    this.error = null;
    this.paint();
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
      onViewProfile: (id, name) => this.deps.viewProfile?.(id, name),
      onPeriod: (period) => this.set({ period, shown: ITEMS_PAGE }, true),
      onKind: (kind) => this.set({ kind, shown: ITEMS_PAGE }),
      onOpenOnly: (openOnly) => this.set({ openOnly, shown: ITEMS_PAGE }),
      onMore: () => this.set({ shown: this.filters.shown + ITEMS_PAGE }),
      onStatus: (id, status) => void this.changeStatus(id, status),
      onDigest: () => void this.makeDigest(),
      onRetry: () => void this.load(),
    };
  }

  /** Typing in the search: redraw, then give the focus back to the box (it was redrawn). */
  private query(query: string): void {
    this.set({ query });
    const box = this.deps.root.querySelector<HTMLInputElement>("[data-testid=learner-search]");
    if (box) {
      box.focus();
      box.setSelectionRange(query.length, query.length);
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
