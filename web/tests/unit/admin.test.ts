import { describe, expect, it, vi } from "vitest";
import {
  type Digest,
  type FeedbackItem,
  itemSchema,
  type LearnerCard,
  type Overview,
  overviewSchema,
  type Status,
} from "../../src/api/admin-schemas";
import { ApiClient, ApiError } from "../../src/api/client";
import { AdminPage, LIVE_POLL_MS, renderAdmin } from "../../src/pages/admin";
import {
  type AdminTab,
  adminView,
  commitLink,
  DEFAULT_FILTERS,
  filterItems,
  findLearners,
  groupBreakdown,
  groupStatus,
  liveChanged,
  liveFor,
  matchesStatus,
  NO_ACCESS,
  NOTHING_TO_DIGEST,
  noteCounts,
  pageOf,
  plain,
  starBars,
  TABLE_ROWS,
  TABS,
  withLive,
  withStatus,
  withStatuses,
} from "../../src/pages/admin-view";
import { parseRoute, routeHref } from "../../src/router";
import { accountMenuView } from "../../src/ui/account-menu";
import { el } from "../../src/ui/dom";
import {
  askedFor,
  LOW_THANKS,
  markAsked,
  openRatingSheet,
  RatingPrompt,
  rateLaterButton,
  STAR_LABELS,
  shouldAsk,
  starLabels,
  starText,
} from "../../src/ui/rating";

const NOW = new Date("2026-12-01T10:00:00Z");

function memoryStore(): Storage {
  const data = new Map<string, string>();
  return {
    get length() {
      return data.size;
    },
    clear: () => data.clear(),
    getItem: (k) => data.get(k) ?? null,
    key: (i) => [...data.keys()][i] ?? null,
    removeItem: (k) => void data.delete(k),
    setItem: (k, v) => void data.set(k, v),
  };
}

function overview(patch: Partial<Overview> = {}): Overview {
  return overviewSchema.parse({
    days: 30,
    ratings: {
      count: 3,
      average: 3.3,
      stars: { "1": 1, "4": 1, "5": 1 },
      low: [
        {
          lessonId: "l1",
          profileName: "Lan",
          stars: 1,
          comment: "Nhanh quá",
          reasonVi: null,
          at: "2026-12-01T03:00:00Z",
        },
      ],
    },
    groups: [
      {
        kind: "problem",
        area: "speed",
        count: 3,
        learners: 2,
        open: 2,
        latestVi: "Emma nói nhanh.",
      },
      {
        kind: "enhance",
        area: "topics",
        count: 1,
        learners: 1,
        open: 1,
        latestVi: "Muốn luyện phỏng vấn.",
      },
    ],
    items: [
      {
        id: 1,
        kind: "problem",
        area: "speed",
        textVi: "Emma nói nhanh.",
        quote: "What?",
        source: "rating",
        status: "new",
        profileName: "Lan",
        at: "2026-12-01T03:00:00Z",
      },
      {
        id: 2,
        kind: "enhance",
        area: "topics",
        textVi: "Muốn luyện phỏng vấn.",
        source: "grader",
        status: "done",
      },
    ],
    learners: [
      {
        profileId: "p1",
        name: "Lan",
        account: "lan@x.vn",
        lessons: 4,
        minutes: 52,
        averageStars: 2.5,
        issues: ["Không hiểu câu hỏi"],
        weakest: { skill: "listening", band: "A2" },
      },
    ],
    digest: null,
    ...patch,
  });
}

describe("the lesson rating", () => {
  it("names every star and uses the server's names when it has all five", () => {
    expect(STAR_LABELS).toEqual([
      "Rất không hài lòng",
      "Không hài lòng",
      "Bình thường",
      "Hài lòng",
      "Rất hài lòng",
    ]);
    expect(starText(4)).toBe("4 sao · Hài lòng");
    expect(starLabels(null)).toBe(STAR_LABELS);
    expect(
      starLabels([
        { stars: 2, label: "B" },
        { stars: 1, label: "A" },
      ]),
    ).toBe(STAR_LABELS);
    const five = [5, 4, 3, 2, 1].map((n) => ({ stars: n, label: `L${n}` }));
    expect(starLabels(five)).toEqual(["L1", "L2", "L3", "L4", "L5"]);
  });

  it("asks once per lesson, and only when the learner spoke", () => {
    const store = memoryStore();
    expect(shouldAsk(store, "l1", 0)).toBe(false);
    expect(shouldAsk(store, "l1", 3)).toBe(true);
    markAsked(store, "l1", 0);
    expect(askedFor(store, "l1")).toBe(0);
    expect(shouldAsk(store, "l1", 3)).toBe(false);
    markAsked(store, "l1", 5);
    expect(askedFor(store, "l1")).toBe(5);
    expect(shouldAsk(null, "l2", 3)).toBe(true); // no storage: still asks
    const broken = { getItem: () => "{nope", setItem: () => {} } as unknown as Storage;
    expect(askedFor(broken, "x")).toBeUndefined();
  });

  it("picks a star by tap or arrow keys, the comment is optional, low stars say thanks", async () => {
    const host = el("div");
    document.body.append(host);
    const send = vi.fn(async () => {});
    const onSent = vi.fn();
    openRatingSheet(host, { labels: STAR_LABELS, send, onLater: vi.fn(), onSent });
    const sheet = host.querySelector("[data-testid=rating-sheet]") as HTMLElement;
    const submit = [...sheet.querySelectorAll("button")].find((b) => b.textContent === "Gửi");
    expect(submit?.disabled).toBe(true);
    const stars = sheet.querySelectorAll<HTMLButtonElement>(".star");
    expect(stars[3]?.getAttribute("aria-label")).toBe("4 sao: Hài lòng");
    stars[1]?.click();
    expect(sheet.querySelector(".star-chosen")?.textContent).toBe("2 sao · Không hài lòng");
    expect((sheet.querySelector(".low-thanks") as HTMLElement).hidden).toBe(false);
    expect(sheet.querySelector(".low-thanks")?.textContent).toBe(LOW_THANKS);
    const group = sheet.querySelector("[role=radiogroup]") as HTMLElement;
    group.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true }));
    expect(stars[2]?.getAttribute("aria-checked")).toBe("true");
    expect((sheet.querySelector(".low-thanks") as HTMLElement).hidden).toBe(true);
    submit?.click();
    await vi.waitFor(() => expect(onSent).toHaveBeenCalledWith(3));
    expect(send).toHaveBeenCalledWith(3, "");
    expect(host.querySelector("[data-testid=rating-sheet]")).toBeNull();
    host.remove();
  });

  it("keeps the sheet and says so when sending fails", async () => {
    const host = el("div");
    openRatingSheet(host, {
      labels: STAR_LABELS,
      send: async () => {
        throw new Error("down");
      },
      onLater: vi.fn(),
      onSent: vi.fn(),
    });
    (host.querySelectorAll(".star")[4] as HTMLButtonElement).click();
    const area = host.querySelector("textarea") as HTMLTextAreaElement;
    area.value = "  Rất vui  ";
    [...host.querySelectorAll("button")].find((b) => b.textContent === "Gửi")?.click();
    await vi.waitFor(() =>
      expect(host.querySelector(".form-error")?.hasAttribute("hidden")).toBe(false),
    );
    expect(host.querySelector("[data-testid=rating-sheet]")).not.toBeNull();
  });

  it("the prompt asks after a lesson once, and 'Để sau' leaves the report button", async () => {
    const host = el("div");
    const store = memoryStore();
    const rate = vi.fn(async () => ({}));
    const onChange = vi.fn();
    const prompt = new RatingPrompt({
      host,
      store,
      scale: async () => [],
      learnerTurns: async (id) => (id === "silent" ? 0 : 4),
      rate,
      onChange,
    });
    await prompt.afterLesson("silent");
    expect(host.querySelector("[data-testid=rating-sheet]")).toBeNull();
    await prompt.afterLesson("l1");
    expect(host.querySelector("[data-testid=rating-sheet]")).not.toBeNull();
    [...host.querySelectorAll("button")].find((b) => b.textContent === "Để sau")?.click();
    expect(askedFor(store, "l1")).toBe(0);
    expect(onChange).toHaveBeenCalledWith("l1");
    await prompt.afterLesson("l1");
    expect(host.querySelector("[data-testid=rating-sheet]")).toBeNull(); // asked once
    await prompt.open("l1"); // from the report button
    expect(host.querySelector("[data-testid=rating-sheet]")).not.toBeNull();
    const open = vi.fn();
    expect(rateLaterButton(undefined, open).textContent).toBe("Đánh giá buổi này");
    const done = rateLaterButton(5, open);
    expect(done.textContent).toContain("5 sao · Rất hài lòng");
    done.click();
    expect(open).toHaveBeenCalledOnce();
  });
});

describe("the admin page", () => {
  it("has its own route and only admins see it in the menu", () => {
    expect(parseRoute("#/admin")).toEqual({ name: "admin" });
    expect(routeHref({ name: "admin" })).toBe("#/admin");
    const me = { email: "a@x.vn", local: false, logoutUrl: null, isAdmin: true };
    expect(accountMenuView(me, "Kiet").isAdmin).toBe(true);
    expect(accountMenuView({ ...me, isAdmin: false }, "Kiet").isAdmin).toBe(false);
  });

  it("draws the star bars from the largest count, five to one", () => {
    const bars = starBars({ "5": 4, "4": 2, "1": 1 });
    expect(bars.map((b) => [b.stars, b.count])).toEqual([
      [5, 4],
      [4, 2],
      [3, 0],
      [2, 0],
      [1, 1],
    ]);
    expect(bars[1]?.share).toBe(0.5);
    expect(starBars({}).every((b) => b.share === 0)).toBe(true);
  });

  it("labels a safety alert as Emma's own, sent during the lesson", () => {
    const data = overview();
    const first = data.items[0];
    if (!first) throw new Error("no item");
    const alert = { ...first, area: "safety", source: "emma" as const };
    const vm = adminView({ ...data, items: [alert] }, DEFAULT_FILTERS, NOW, null);
    expect(vm.items[0]?.sourceLabel).toBe("Emma báo ngay trong buổi học");
    expect(itemSchema.parse({ ...alert, source: "emma" }).source).toBe("emma");
  });

  it("filters by kind and keeps only open notes by default", () => {
    const data = overview();
    const vm = adminView(data, DEFAULT_FILTERS, NOW, null);
    expect(vm.state).toBe("ready");
    expect(vm.items.map((i) => i.id)).toEqual([1]);
    expect(vm.items[0]?.kindLabel).toBe("Lỗi hệ thống");
    expect(vm.items[0]?.sourceLabel).toBe("từ đánh giá thấp");
    expect(vm.low[0]?.reason).toBe("Đang phân tích…");
    expect(vm.learners[0]?.weakest).toBe("Nghe (A2)");
    expect(vm.average).toBe("3.3");
    const all = { ...DEFAULT_FILTERS, status: "all" as const };
    expect(filterItems(data.items, all)).toHaveLength(2);
    const enhance = adminView(data, { ...all, kind: "enhance" }, NOW, null);
    expect(enhance.groups.map((g) => g.area)).toEqual(["topics"]);
    expect(enhance.items.map((i) => i.id)).toEqual([2]);
    const many = overviewSchema.parse({
      ...data,
      items: Array.from({ length: 25 }, (_, i) => ({ id: i + 1, kind: "issue", textVi: "x" })),
    });
    const first = adminView(many, DEFAULT_FILTERS, NOW, null);
    expect(first.items).toHaveLength(25); // every note: the table pages them
    const root = el("div");
    renderAdmin(
      root,
      { ...first, filters: { ...first.filters, tab: "notes" } },
      { busy: false, message: null },
      handlers(),
      NOW,
    );
    expect(root.querySelectorAll("[data-testid=item-table] tbody tr")).toHaveLength(TABLE_ROWS);
    expect(root.querySelector("[data-testid=item-table-pager]")?.textContent).toContain(
      "Trang 1/2",
    );
  });

  it("a 404 means no access, another error can be retried", () => {
    const no = adminView(null, DEFAULT_FILTERS, NOW, { status: 404, message: "x" });
    expect(no.state).toBe("forbidden");
    const root = el("div");
    renderAdmin(root, no, { busy: false, message: null }, handlers(), NOW);
    expect(root.textContent).toContain(NO_ACCESS);
    const down = adminView(null, DEFAULT_FILTERS, NOW, { status: 500, message: "Lỗi" });
    const on = handlers();
    renderAdmin(root, down, { busy: false, message: null }, on, NOW);
    (root.querySelector(".error-box button") as HTMLButtonElement).click();
    expect(on.onRetry).toHaveBeenCalledOnce();
  });

  it("renders every section and reacts to its controls", () => {
    const root = el("div");
    const on = handlers();
    const digest = overview({
      digest: {
        createdAt: "2026-12-01T09:00:00Z",
        summary_vi: "Học đều.",
        actions: [
          {
            kind: "improve",
            priority: "high",
            title_vi: "Nói chậm",
            why_vi: "Hai người.",
            status: "new",
          },
        ],
      },
    });
    const draw = (tab: AdminTab) =>
      renderAdmin(
        root,
        adminView(digest, { ...DEFAULT_FILTERS, tab }, NOW, null),
        { busy: true, message: null },
        on,
        NOW,
      );
    // each tab holds its own sections, and only those
    const sections: Readonly<Record<AdminTab, readonly string[]>> = {
      overview: ["admin-ratings", "admin-digest", "admin-groups"],
      learners: ["admin-learners"],
      notes: ["admin-items"],
      costs: [],
    };
    const all = Object.values(sections).flat();
    for (const tab of TABS) {
      draw(tab);
      for (const id of all) {
        const there = root.querySelector(`[data-testid=${id}]`) !== null;
        expect([tab, id, there]).toEqual([tab, id, sections[tab].includes(id)]);
      }
      expect(root.querySelector(`[data-tab=${tab}]`)?.getAttribute("aria-selected")).toBe("true");
    }
    (root.querySelector("[data-tab=learners]") as HTMLButtonElement).click();
    expect(on.onTab).toHaveBeenCalledWith("learners");
    draw("overview");
    const order = [...root.querySelectorAll("[role=tabpanel] > [data-testid]")].map((e) =>
      e.getAttribute("data-testid"),
    );
    expect(order).toEqual(["admin-ratings", "admin-digest", "admin-groups"]); // satisfaction first
    draw("overview");
    expect(root.textContent).toContain("Ưu tiên cao");
    expect((root.querySelector("[data-testid=make-digest]") as HTMLButtonElement).disabled).toBe(
      true,
    );
    [...root.querySelectorAll<HTMLButtonElement>(".chip")]
      .find((b) => b.textContent === "7 ngày")
      ?.click();
    expect(on.onPeriod).toHaveBeenCalledWith(7);
    [...root.querySelectorAll<HTMLButtonElement>(".chip")]
      .find((b) => b.textContent === "Tính năng mới")
      ?.click();
    expect(on.onKind).toHaveBeenCalledWith("enhance");
    draw("notes");
    const select = root.querySelector("[data-testid=admin-item] select") as HTMLSelectElement;
    select.value = "done";
    select.dispatchEvent(new Event("change"));
    expect(on.onStatus).toHaveBeenCalledWith(1, "done");
    // a low rating offers no way into the learner's own lesson
    expect([...root.querySelectorAll("button")].some((b) => b.textContent === "Xem buổi học")).toBe(
      false,
    );
  });

  it("changes a status in place and puts it back when the server refuses", async () => {
    const data = overview();
    expect(withStatus(data, 1, "doing").items[0]?.status).toBe("doing");
    const api = {
      adminOverview: vi.fn(async () => data),
      adminSetStatus: vi.fn(async () => {
        throw new ApiError("x", "x", 422);
      }),
      adminDigest: vi.fn(async (): Promise<Digest> => {
        throw new ApiError("validation", "x", 422);
      }),
    };
    const root = el("div");
    const page = new AdminPage({
      root,
      api,
      now: () => NOW,
      current: () => true,
    });
    await page.load();
    (root.querySelector("[data-tab=notes]") as HTMLButtonElement).click(); // the notes tab
    expect(root.querySelectorAll("[data-testid=admin-item]")).toHaveLength(1);
    await page.changeStatus(1, "done");
    expect(api.adminSetStatus).toHaveBeenCalledWith(1, "done");
    expect(root.querySelectorAll("[data-testid=admin-item]")).toHaveLength(1); // put back
    (root.querySelector("[data-tab=overview]") as HTMLButtonElement).click();
    await page.makeDigest();
    expect(root.textContent).toContain(NOTHING_TO_DIGEST);
    api.adminDigest.mockResolvedValueOnce({ createdAt: "", summary_vi: "Tốt.", actions: [] });
    await page.makeDigest();
    expect(root.textContent).toContain("Tốt.");
  });

  it("the client calls the admin and rating endpoints", async () => {
    const calls: Array<[string, RequestInit]> = [];
    const reply = (data: unknown) =>
      new Response(JSON.stringify({ success: true, data, error: null, meta: null }), {
        status: 200,
      });
    const api = new ApiClient({
      fetchToken: async () => "t",
      fetch: async (url, init) => {
        calls.push([url, init]);
        if (url.endsWith("/rating")) return reply({ stars: 4, label: "Hài lòng", comment: "" });
        if (url.includes("/overview")) return reply(overview());
        if (url.includes("/digest")) return reply({ createdAt: "", summary_vi: "x", actions: [] });
        if (url.endsWith("/rating-scale")) return reply([{ stars: 1, label: "A" }]);
        return reply(null);
      },
    });
    expect((await api.rate("l1", 4, "ok")).label).toBe("Hài lòng");
    expect((await api.adminOverview(7)).items).toHaveLength(2);
    await api.adminSetStatus(1, "done");
    expect((await api.adminDigest(7)).summary_vi).toBe("x");
    expect(await api.ratingScale()).toHaveLength(1);
    expect(calls.map(([u, i]) => `${i.method} ${u}`)).toEqual([
      "POST /api/lessons/l1/rating",
      "GET /api/admin/overview?days=7",
      "PATCH /api/admin/feedback/1",
      "POST /api/admin/digest?days=7",
      "GET /api/rating-scale",
    ]);
  });
});

function handlers() {
  return {
    onPeriod: vi.fn(),
    onKind: vi.fn(),
    onNoteFilter: vi.fn(),
    onGroupStatus: vi.fn(),
    onActionStatus: vi.fn(),
    onSuggestion: vi.fn(),
    onPage: vi.fn(),
    onStatus: vi.fn(),
    onDigest: vi.fn(),
    onRetry: vi.fn(),
    onTab: vi.fn(),
    onQuery: vi.fn(),
    onLearnerFilter: vi.fn(),
    onViewProfile: vi.fn(),
  };
}

describe("the learners tab: find a learner and open their profile to help", () => {
  const card = (patch: Partial<LearnerCard>): LearnerCard => ({
    profileId: "p1",
    name: "Trung",
    account: "trung@example.com",
    lessons: 1,
    minutes: 3,
    averageStars: null,
    issues: [],
    weakest: null,
    kind: "adult",
    cefr: null,
    createdAt: "2026-12-03T03:49:00Z",
    totalLessons: 1,
    lastLessonAt: "2026-12-03T03:50:53Z",
    liveSince: null,
    ...patch,
  });
  const data = () =>
    overview({
      learners: [
        card({
          profileId: "p0",
          name: "Kiệt",
          account: null,
          lastLessonAt: "2026-12-02T15:00:00Z",
        }),
        card({}),
        card({
          profileId: "p2",
          name: "Helen",
          account: "mom@example.com",
          kind: "child",
          cefr: "A2",
          lastLessonAt: null,
        }),
      ],
    });

  it("lists the most recently active first, with what support needs to know", () => {
    const vm = adminView(data(), { ...DEFAULT_FILTERS, tab: "learners" }, NOW, null);
    expect(vm.learners.map((l) => l.name)).toEqual(["Trung", "Kiệt", "Helen"]);
    expect(vm.learners[0]).toMatchObject({
      account: "trung@example.com",
      who: "Người lớn · chưa xếp lớp",
      activity: "1 buổi (1 trong kỳ · 3 phút)",
      weakest: "Chưa đo",
    });
    expect(vm.learners[1]?.account).toBe("Trên máy Mac");
    expect(vm.learners[2]).toMatchObject({ who: "Trẻ em · A2", last: "Chưa học buổi nào" });
  });

  it("marks who is in a lesson with Emma, without moving the rows, and counts them on the tab", () => {
    const now = new Date(Date.parse("2026-12-03T08:12:30Z"));
    const live = withLive(data(), { p2: "2026-12-03T08:00:00Z" });
    const vm = adminView(live, { ...DEFAULT_FILTERS, tab: "learners" }, now, null);
    expect(vm.learners.map((l) => [l.name, l.live])).toEqual([
      ["Trung", null],
      ["Kiệt", null],
      ["Helen", "12 phút"], // where she always is: coming and going does not reorder
    ]);
    expect(vm.liveCount).toBe(1);
    const root = el("div");
    renderAdmin(root, vm, { busy: false, message: null }, handlers(), now);
    const badges = root.querySelectorAll("[data-testid=live-badge]");
    expect([...badges].map((b) => b.textContent)).toEqual(["Live · 12 phút"]);
    expect(badges[0]?.closest("tr")?.getAttribute("data-profile")).toBe("p2");
    const off = root.querySelectorAll("[data-testid=offline-badge]"); // every other row says too
    expect([...off].map((b) => b.textContent)).toEqual(["Offline", "Offline"]);
    expect(findLearners(vm.learners, "", "live").map((l) => l.name)).toEqual(["Helen"]);
    expect(findLearners(vm.learners, "trung", "live")).toEqual([]);
    expect(root.querySelector("[data-tab=learners] [data-testid=live-count]")?.textContent).toBe(
      "1",
    );
    expect(liveChanged(live, { p2: "2026-12-03T08:00:00Z" })).toBe(false);
    expect(liveChanged(live, {})).toBe(true); // she left
    const quiet = adminView(data(), DEFAULT_FILTERS, now, null);
    expect(quiet.liveCount).toBe(0);
    renderAdmin(root, quiet, { busy: false, message: null }, handlers(), now);
    expect(root.querySelector("[data-testid=live-count]")).toBeNull();
  });

  it("says how long a live lesson has lasted", () => {
    const now = new Date(Date.parse("2026-12-03T10:00:00Z"));
    expect(liveFor("2026-12-03T09:59:40Z", now)).toBe("vừa vào");
    expect(liveFor("2026-12-03T09:45:00Z", now)).toBe("15 phút");
    expect(liveFor("2026-12-03T08:55:00Z", now)).toBe("1 giờ 5 phút");
    expect(liveFor("2026-12-03T09:00:00Z", now)).toBe("1 giờ");
    expect(liveFor("not a time", now)).toBe("vừa vào");
  });

  it("asks who is live while the page is open, redraws when it changed, stops when left", async () => {
    vi.useFakeTimers();
    try {
      const root = el("div");
      let here = true;
      let live: Record<string, string> = {};
      const api = {
        adminOverview: vi.fn(async () => data()),
        adminSetStatus: vi.fn(async () => undefined),
        adminDigest: vi.fn(
          async (): Promise<Digest> => ({ createdAt: "", summary_vi: "", actions: [] }),
        ),
        adminLive: vi.fn(async () => live),
      };
      const page = new AdminPage({ root, api, now: () => NOW, current: () => here });
      await page.load();
      (root.querySelector("[data-tab=learners]") as HTMLButtonElement).click();
      expect(root.querySelector("[data-testid=live-badge]")).toBeNull();
      live = { p1: NOW.toISOString() };
      await vi.advanceTimersByTimeAsync(LIVE_POLL_MS);
      expect(api.adminLive).toHaveBeenCalledTimes(1);
      expect(root.querySelector("[data-profile=p1] [data-testid=live-badge]")).not.toBeNull();
      expect(root.querySelector("[data-testid=live-count]")?.textContent).toBe("1");
      const chip = (label: string) =>
        [...root.querySelectorAll("[data-testid=admin-learners] .chip")].find((b) =>
          b.textContent?.startsWith(label),
        ) as HTMLButtonElement;
      chip("Đang live").click();
      expect(chip("Đang live").textContent).toBe("Đang live (1)");
      expect(root.querySelectorAll("[data-testid=learner-table] tbody tr")).toHaveLength(1);
      live = {};
      await vi.advanceTimersByTimeAsync(LIVE_POLL_MS);
      expect(root.querySelector("[data-testid=live-badge]")).toBeNull(); // the lesson ended
      expect(root.querySelector("[data-testid=admin-learners]")?.textContent).toContain(
        "Lúc này không có học viên nào đang học với Emma.",
      );
      chip("Tất cả").click();
      expect(root.querySelectorAll("[data-testid=learner-table] tbody tr")).toHaveLength(3);
      here = false; // the admin went to another page
      await vi.advanceTimersByTimeAsync(LIVE_POLL_MS * 3);
      expect(api.adminLive).toHaveBeenCalledTimes(2);
    } finally {
      vi.useRealTimers();
    }
  });

  it("finds a learner by name or email, without caring for accents or capitals", () => {
    const rows = adminView(data(), DEFAULT_FILTERS, NOW, null).learners;
    expect(findLearners(rows, "kiet").map((l) => l.name)).toEqual(["Kiệt"]);
    expect(findLearners(rows, "TRUNG@").map((l) => l.name)).toEqual(["Trung"]);
    expect(findLearners(rows, "  ").map((l) => l.name)).toHaveLength(3);
    expect(findLearners(rows, "nobody")).toEqual([]);
    expect(plain("Đặng Kiệt")).toBe("dang kiet");
  });

  it("opens a learner's profile from its row, and the search keeps the typing going", async () => {
    const root = el("div");
    document.body.append(root);
    const viewProfile = vi.fn();
    const api = {
      adminOverview: vi.fn(async () => data()),
      adminSetStatus: vi.fn(async () => undefined),
      adminDigest: vi.fn(
        async (): Promise<Digest> => ({ createdAt: "", summary_vi: "", actions: [] }),
      ),
    };
    const page = new AdminPage({ root, api, now: () => NOW, current: () => true, viewProfile });
    await page.load();
    (root.querySelector("[data-tab=learners]") as HTMLButtonElement).click();
    expect(root.querySelectorAll("[data-testid=learner-table] tbody tr")).toHaveLength(3);
    const search = root.querySelector("[data-testid=learner-search]") as HTMLInputElement;
    search.value = "hel";
    search.dispatchEvent(new Event("input"));
    expect(root.querySelectorAll("[data-testid=learner-table] tbody tr")).toHaveLength(1);
    const again = root.querySelector("[data-testid=learner-search]") as HTMLInputElement;
    expect([again.value, document.activeElement === again]).toEqual(["hel", true]);
    (
      root.querySelector("[data-profile=p2] [data-testid=view-profile]") as HTMLButtonElement
    ).click();
    expect(viewProfile).toHaveBeenCalledWith("p2", "Helen");
    search.remove();
    root.remove();
  });
});

describe("where each problem stands", () => {
  const item = (id: number, st: Status, area = "speed"): FeedbackItem => ({
    id,
    lessonId: `l${id}`,
    profileName: "Lan",
    kind: "problem",
    area,
    textVi: `Ghi chú ${id}`,
    quote: "",
    source: "grader",
    status: st,
    at: "2026-12-02T10:00:00Z",
    resolvedAt: null,
    resolvedBy: "",
    resolvedNote: "",
    suggestedBy: "",
    suggestedWhy: "",
    recurred: false,
  });
  const data = () =>
    overview({
      items: [item(1, "new"), item(2, "done"), item(3, "doing", "asr"), item(4, "ignored", "asr")],
      groups: [
        {
          kind: "problem",
          area: "speed",
          count: 2,
          learners: 1,
          open: 1,
          latestVi: "Nhanh quá",
          itemIds: [1, 2],
          statuses: { new: 1, done: 1 },
          recurred: 0,
          suggested: 0,
        },
      ],
      digest: {
        createdAt: "2026-12-02T10:00:00Z",
        summary_vi: "",
        actions: [
          { kind: "improve", priority: "high", title_vi: "Nói chậm", why_vi: "", status: "new" },
        ],
      },
    });

  it("lists the notes of one status, with how many each chip holds", () => {
    const counts = noteCounts(data().items, null);
    expect(counts).toEqual({ open: 2, new: 1, doing: 1, done: 1, ignored: 1, all: 4 });
    const done = adminView(data(), { ...DEFAULT_FILTERS, status: "done" }, NOW, null);
    expect(done.items.map((i) => i.id)).toEqual([2]);
    const open = adminView(data(), DEFAULT_FILTERS, NOW, null);
    expect(open.items.map((i) => i.id).sort()).toEqual([1, 3]);
    expect(matchesStatus("ignored", "open")).toBe(false);
  });

  it("a group says where it stands as a whole, and how its notes are split", () => {
    const [g] = data().groups;
    if (!g) throw new Error("no group");
    expect([groupStatus(g), groupBreakdown(g)]).toEqual(["new", "1 mới · 1 xong"]);
    const closed = withStatuses(data(), [1, 2], "done").groups[0];
    if (!closed) throw new Error("no group");
    expect([closed.open, closed.statuses, groupStatus(closed), groupBreakdown(closed)]).toEqual([
      0,
      { done: 2 },
      "done",
      "",
    ]);
    expect(withStatuses(data(), [1, 2], "done").items.find((i) => i.id === 1)?.status).toBe("done");
  });

  it("changes a whole group, a digest action and a note from the page, and puts them back if refused", async () => {
    const root = el("div");
    const api = {
      adminOverview: vi.fn(async () => data()),
      adminSetStatus: vi.fn(async () => undefined),
      adminDigest: vi.fn(
        async (): Promise<Digest> => ({ createdAt: "", summary_vi: "", actions: [] }),
      ),
      adminSetStatuses: vi.fn(async () => undefined),
      adminSetActionStatus: vi.fn(async (): Promise<Digest> => {
        throw new ApiError("x", "x", 500);
      }),
    };
    const page = new AdminPage({ root, api, now: () => NOW, current: () => true });
    await page.load();
    const groupPicker = root.querySelector(
      "[data-testid=group-table] [data-testid=status-select]",
    ) as HTMLSelectElement;
    expect(groupPicker.value).toBe("new");
    expect(root.querySelector("[data-testid=group-table]")?.textContent).toContain(
      "1 mới · 1 xong",
    );
    groupPicker.value = "done";
    groupPicker.dispatchEvent(new Event("change"));
    await Promise.resolve();
    expect(api.adminSetStatuses).toHaveBeenCalledWith([1, 2], "done");
    const after = root.querySelector(
      "[data-testid=group-table] [data-testid=status-select]",
    ) as HTMLSelectElement;
    expect(after.value).toBe("done");
    expect(root.querySelector("[data-testid=group-table] tbody tr")?.className).toBe("is-closed");
    // the digest action: refused by the server, so shown as it was
    await page.changeActionStatus(0, "doing");
    expect(api.adminSetActionStatus).toHaveBeenCalledWith(0, "doing");
    const action = root.querySelector(
      "[data-testid=action-table] [data-testid=status-select]",
    ) as HTMLSelectElement;
    expect(action.value).toBe("new");
    // the notes tab shows a chip per status, with counts
    (root.querySelector("[data-tab=notes]") as HTMLButtonElement).click();
    const chips = [...root.querySelectorAll("[data-testid=admin-items] .chip")].map(
      (c) => c.textContent,
    );
    expect(chips).toEqual([
      "Chưa xử lý (1)",
      "Mới (0)",
      "Đang xử lý (1)",
      "Xong (2)",
      "Bỏ qua (1)",
      "Tất cả (4)",
    ]);
  });
});

describe("what the code says about a note", () => {
  const note = (patch: Partial<FeedbackItem>): FeedbackItem => ({
    id: 7,
    lessonId: "l7",
    profileName: "Trung",
    kind: "problem",
    area: "asr",
    textVi: "Nghe nhầm",
    quote: "",
    source: "grader",
    status: "new",
    at: "2026-12-02T10:00:00Z",
    resolvedAt: null,
    resolvedBy: "",
    resolvedNote: "",
    suggestedBy: "",
    suggestedWhy: "",
    recurred: false,
    ...patch,
  });
  const base = "https://github.com/owner/repo";
  const sha = "0123456789abcdef0123456789abcdef01234567";

  it("a solved note shows the commit that solved it, linked to GitHub", () => {
    expect(commitLink(sha, base)).toEqual({ short: "0123456", url: `${base}/commit/${sha}` });
    expect(commitLink(sha, null)).toEqual({ short: "0123456", url: null });
    expect(commitLink("", base)).toBeNull();
    const data = overview({
      items: [
        note({
          status: "done",
          resolvedAt: "2026-12-03T04:00:00Z",
          resolvedBy: sha,
          resolvedNote: "fix: Emma stops",
          recurred: true,
        }),
      ],
      commitBase: base,
    });
    const root = el("div");
    renderAdmin(
      root,
      adminView(data, { ...DEFAULT_FILTERS, tab: "notes", status: "all" }, NOW, null),
      { busy: false, message: null },
      handlers(),
      NOW,
    );
    const cell = root.querySelector("[data-testid=admin-item] .status-cell") as HTMLElement;
    expect(cell.textContent).toContain("Tái diễn");
    expect(cell.textContent).toContain("Đã sửa");
    expect(cell.textContent).toContain("fix: Emma stops");
    const link = cell.querySelector("a.commit") as HTMLAnchorElement;
    expect([link.textContent, link.href, link.rel]).toEqual([
      "0123456",
      `${base}/commit/${sha}`,
      "noopener noreferrer",
    ]);
    // marked by hand: said so, no commit
    const byHand = adminView(
      overview({ items: [note({ status: "done", resolvedAt: "2026-12-03T04:00:00Z" })] }),
      { ...DEFAULT_FILTERS, status: "all" },
      NOW,
      null,
    ).items[0];
    expect([byHand?.solvedText.endsWith("đánh dấu tay"), byHand?.solvedBy]).toEqual([true, null]);
  });

  it("a suggestion is confirmed or dismissed from its row, and the page asks again", async () => {
    let suggested = true;
    const api = {
      adminOverview: vi.fn(async () =>
        overview({
          items: [note(suggested ? { suggestedBy: sha, suggestedWhy: "Sửa đúng chỗ." } : {})],
        }),
      ),
      adminSetStatus: vi.fn(async () => undefined),
      adminDigest: vi.fn(
        async (): Promise<Digest> => ({ createdAt: "", summary_vi: "", actions: [] }),
      ),
      adminAnswerSuggestion: vi.fn(async () => {
        suggested = false;
      }),
    };
    const root = el("div");
    const page = new AdminPage({ root, api, now: () => NOW, current: () => true });
    await page.load();
    (root.querySelector("[data-tab=notes]") as HTMLButtonElement).click();
    const box = root.querySelector("[data-testid=suggestion]") as HTMLElement;
    expect(box.textContent).toContain("Có thể đã xong · 0123456");
    expect(box.textContent).toContain("Sửa đúng chỗ.");
    [...box.querySelectorAll("button")].find((b) => b.textContent === "Đúng, xong rồi")?.click();
    await vi.waitFor(() => expect(api.adminAnswerSuggestion).toHaveBeenCalledWith(7, true));
    await vi.waitFor(() => expect(root.querySelector("[data-testid=suggestion]")).toBeNull());
    expect(api.adminOverview).toHaveBeenCalledTimes(2);
  });
});

describe("every admin table shows at most 20 rows a page", () => {
  it("cuts rows into pages and keeps a page past the end on the last one", () => {
    const rows = Array.from({ length: 45 }, (_, i) => i + 1);
    expect(pageOf(rows)).toMatchObject({ page: 1, pages: 3, total: 45, from: 1, to: 20 });
    expect(pageOf(rows, 3).rows).toEqual([41, 42, 43, 44, 45]);
    expect(pageOf(rows, 9)).toMatchObject({ page: 3, from: 41, to: 45 }); // rows were removed
    expect(pageOf(rows, 0).page).toBe(1);
    expect(pageOf([], 2)).toMatchObject({ page: 1, pages: 1, from: 0, to: 0, rows: [] });
    expect(pageOf(rows.slice(0, 20)).pages).toBe(1); // exactly one page: no pager
  });
});

describe("paging the notes on the admin page", () => {
  it("goes to the next page, stays there after a status change, and starts over on a new filter", async () => {
    const data = overviewSchema.parse({
      ...overview(),
      items: Array.from({ length: 25 }, (_, i) => ({
        id: i + 1,
        kind: "issue",
        textVi: `n${i + 1}`,
      })),
    });
    const api = {
      adminOverview: vi.fn(async () => data),
      adminSetStatus: vi.fn(async () => undefined),
      adminDigest: vi.fn(
        async (): Promise<Digest> => ({ createdAt: "", summary_vi: "", actions: [] }),
      ),
    };
    const root = el("div");
    const page = new AdminPage({ root, api, now: () => NOW, current: () => true });
    await page.load();
    (root.querySelector("[data-tab=notes]") as HTMLButtonElement).click();
    const rows = () => root.querySelectorAll("[data-testid=item-table] tbody tr").length;
    const pagerText = () => root.querySelector("[data-testid=item-table-pager]")?.textContent ?? "";
    const next = () =>
      root.querySelector("[data-testid=item-table-pager] [rel=next]") as HTMLButtonElement;
    expect([rows(), pagerText()]).toEqual([20, expect.stringContaining("Trang 1/2")]);
    expect(
      (root.querySelector("[data-testid=item-table-pager] [rel=prev]") as HTMLButtonElement)
        .disabled,
    ).toBe(true);
    next().click();
    expect([rows(), pagerText()]).toEqual([5, expect.stringContaining("21–25 / 25")]);
    expect(next().disabled).toBe(true);
    await page.changeStatus(3, "doing"); // a note on another page changed: this page stays
    expect(pagerText()).toContain("Trang 2/2");
    (
      [...root.querySelectorAll("[data-testid=admin-items] .chip")].find((b) =>
        b.textContent?.startsWith("Tất cả"),
      ) as HTMLButtonElement
    ).click();
    expect(pagerText()).toContain("Trang 1/2"); // another filter: from the first page
  });
});

describe("weekly digest summary", () => {
  it("shows one point per line, also for an old summary written as one paragraph", async () => {
    const { digestPoints } = await import("../../src/pages/admin-view");
    expect(digestPoints("- Điểm thấp.\n- ASR nghe sai.\n\n- Ưu tiên kỹ thuật.")).toEqual([
      "Điểm thấp.",
      "ASR nghe sai.",
      "Ưu tiên kỹ thuật.",
    ]);
    expect(
      digestPoints(
        "Điểm trung bình (1★:1, 2★:2). Nhận diện sai, v.v. nhiều. Cần ưu tiên kỹ thuật.",
      ),
    ).toEqual([
      "Điểm trung bình (1★:1, 2★:2).",
      "Nhận diện sai, v.v. nhiều.",
      "Cần ưu tiên kỹ thuật.",
    ]);
    expect(digestPoints("")).toEqual([]);
  });
});
