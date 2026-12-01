import { describe, expect, it, vi } from "vitest";
import { type Digest, type Overview, overviewSchema } from "../../src/api/admin-schemas";
import { ApiClient, ApiError } from "../../src/api/client";
import { AdminPage, renderAdmin } from "../../src/pages/admin";
import {
  adminView,
  DEFAULT_FILTERS,
  filterItems,
  ITEMS_PAGE,
  NO_ACCESS,
  NOTHING_TO_DIGEST,
  starBars,
  withStatus,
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

  it("filters by kind and keeps only open notes by default", () => {
    const data = overview();
    const vm = adminView(data, DEFAULT_FILTERS, NOW, null);
    expect(vm.state).toBe("ready");
    expect(vm.items.map((i) => i.id)).toEqual([1]);
    expect(vm.items[0]?.kindLabel).toBe("Lỗi hệ thống");
    expect(vm.items[0]?.sourceLabel).toBe("từ đánh giá thấp");
    expect(vm.low[0]?.reason).toBe("Đang phân tích…");
    expect(vm.learners[0]?.weakest).toBe("Yếu nhất: Nghe (A2)");
    expect(vm.average).toBe("3.3");
    const all = { ...DEFAULT_FILTERS, openOnly: false };
    expect(filterItems(data.items, all)).toHaveLength(2);
    const enhance = adminView(data, { ...all, kind: "enhance" }, NOW, null);
    expect(enhance.groups.map((g) => g.area)).toEqual(["topics"]);
    expect(enhance.items.map((i) => i.id)).toEqual([2]);
    const many = overviewSchema.parse({
      ...data,
      items: Array.from({ length: 25 }, (_, i) => ({ id: i + 1, kind: "issue", textVi: "x" })),
    });
    const first = adminView(many, DEFAULT_FILTERS, NOW, null);
    expect(first.items).toHaveLength(ITEMS_PAGE);
    expect(first.moreItems).toBe(true);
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
          { kind: "improve", priority: "high", title_vi: "Nói chậm", why_vi: "Hai người." },
        ],
      },
    });
    renderAdmin(
      root,
      adminView(digest, DEFAULT_FILTERS, NOW, null),
      { busy: true, message: null },
      on,
      NOW,
    );
    for (const id of [
      "admin-ratings",
      "admin-groups",
      "admin-items",
      "admin-learners",
      "admin-digest",
    ]) {
      expect(root.querySelector(`[data-testid=${id}]`)).not.toBeNull();
    }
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
    expect(root.querySelectorAll("[data-testid=admin-item]")).toHaveLength(1);
    await page.changeStatus(1, "done");
    expect(api.adminSetStatus).toHaveBeenCalledWith(1, "done");
    expect(root.querySelectorAll("[data-testid=admin-item]")).toHaveLength(1); // put back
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
    onOpenOnly: vi.fn(),
    onMore: vi.fn(),
    onStatus: vi.fn(),
    onDigest: vi.fn(),
    onRetry: vi.fn(),
  };
}
