import { describe, expect, it, vi } from "vitest";
import { overviewSchema } from "../../src/api/admin-schemas";
import { costSection, costView, creditDecimal, tokens, usd } from "../../src/pages/admin-costs";

const usage = (cost: number, extra = {}) => ({
  inputTokens: 180,
  outputTokens: 1400,
  cacheReadTokens: 130_000,
  cacheWriteTokens: 2000,
  costUsd: cost,
  costCredit: cost * 26,
  ...extra,
});
const raw = {
  days: 30,
  usdToCredit: 26,
  countedSince: "2026-12-01T03:00:00+00:00",
  learners: [
    {
      profileId: "p1",
      name: "Lan",
      account: "lan@example.com",
      lessons: 1,
      ...usage(0.6),
      feeCredit: 10,
      marginCredit: -5.6,
    },
    {
      profileId: "p2",
      name: "Kiệt",
      account: null,
      lessons: 3,
      ...usage(0.1),
      feeCredit: 30,
      marginCredit: 27.4,
    },
    {
      profileId: "p3",
      name: "Minh",
      account: "minh@example.com",
      lessons: 0,
      ...usage(0),
      feeCredit: 0,
      marginCredit: 0,
    },
  ],
  system: usage(0.01),
  total: { lessons: 4, ...usage(0.71), feeCredit: 40, marginCredit: 21.5 },
};

describe("what Claude costs per learner", () => {
  it("formats tokens, USD and credit the Vietnamese way", () => {
    expect([tokens(950), tokens(86_400), tokens(1_250_000)]).toEqual(["950", "86k", "1,3M"]);
    expect([creditDecimal(1.56), creditDecimal(-3), creditDecimal(10)]).toEqual([
      "1,6",
      "−3",
      "10",
    ]);
    expect([usd(0.0123), usd(2.5)]).toEqual(["$0.012", "$2.50"]);
  });

  it("lists the learners who used Claude, flags the ones who cost more than they pay", () => {
    const data = overviewSchema.parse({ ratings: {}, aiUsage: raw }).aiUsage;
    const vm = costView(data);
    expect(vm?.rows.map((r) => r.name)).toEqual(["Lan", "Kiệt"]); // Minh used nothing
    expect(vm?.rows[0]).toMatchObject({
      account: "lan@example.com",
      inOut: "180 / 1k",
      cache: "130k / 2k",
      cost: "$0.600 ≈ 15,6 credit",
      fee: "10 credit",
      margin: "−5,6 credit",
      loss: true,
    });
    expect(vm?.rows[1]?.account).toBe("Máy Mac (không đăng nhập)");
    expect(vm?.losing).toBe(1);
    expect(vm?.note).toContain("Token được đếm từ 01/12");
    const section = costSection(vm as NonNullable<typeof vm>);
    expect(section.querySelectorAll("tbody tr")).toHaveLength(3); // two learners + the digests
    expect(section.querySelector("[data-cost=p1] .cost-loss")?.textContent).toBe("−5,6 credit");
    expect(section.querySelectorAll("[data-cost=p1] .coin")).toHaveLength(3);
    expect(section.querySelector(".cost-alert")?.textContent).toContain("1 học viên");
    expect(section.querySelector(".cost-total")?.textContent).toContain("+21,5");
  });

  it("pages the learners 20 at a time; the digests' line and the total stay on every page", () => {
    const vm = costView(overviewSchema.parse({ ratings: {}, aiUsage: raw }).aiUsage);
    const many = { ...(vm as NonNullable<typeof vm>) };
    const rows = Array.from({ length: 23 }, (_, i) => ({ ...many.rows[0], profileId: `p${i}` }));
    const onPage = vi.fn();
    const second = costSection({ ...many, rows } as never, { page: 2, onPage });
    expect(second.querySelectorAll("tbody tr")).toHaveLength(4); // 3 learners + the digests
    expect(second.querySelector(".cost-total")).not.toBeNull();
    expect(second.querySelector("[data-testid=cost-table-pager]")?.textContent).toContain(
      "Trang 2/2",
    );
    (second.querySelector("[rel=prev]") as HTMLButtonElement).click();
    expect(onPage).toHaveBeenCalledWith(1);
    expect(costSection(many).querySelector("[data-testid=cost-table-pager]")).toBeNull();
  });

  it("says so when nothing was counted, and an old server sends nothing", () => {
    expect(costView(null)).toBeNull();
    expect(overviewSchema.parse({ ratings: {} }).aiUsage).toBeNull();
    const none = costView({ ...raw, learners: [], countedSince: null, system: usage(0) } as never);
    expect(none?.system).toBeNull();
    expect(none?.note).toContain("Chưa có lượt gọi Claude nào");
    const empty = costSection(none as NonNullable<typeof none>);
    expect(empty.querySelector("tbody")?.textContent).toContain("Chưa có học viên nào");
    expect(empty.querySelector(".cost-alert")).toBeNull();
  });
});
