/**
 * The admin page's "Chi phí AI": what Claude cost for each learner (tokens, USD at API prices,
 * credit) next to the AI fee they paid. Pure view + a small renderer (server: api/admin_costs.py).
 */
import type { AiUsage, LearnerCost, UsageOut } from "../api/admin-schemas";
import { amountEl } from "../ui/amounts";
import { el } from "../ui/dom";
import { shortDate } from "../ui/exams";
import { lineIcon } from "../ui/icons";
import { pager } from "../ui/pager";
import { pageOf } from "./admin-view";

/** 950 -> "950", 86 400 -> "86k", 1 250 000 -> "1,3M". */
export function tokens(n: number): string {
  if (n < 1000) return String(n);
  if (n < 1_000_000) return `${Math.round(n / 1000)}k`;
  return `${(n / 1_000_000).toFixed(1).replace(".", ",")}M`;
}

/** Credit with one decimal at most, Vietnamese style: 1.6 -> "1,6", -3 -> "−3". */
export function creditDecimal(n: number): string {
  const sign = n < 0 ? "−" : "";
  const abs = Math.abs(Math.round(n * 10) / 10);
  return sign + (Number.isInteger(abs) ? String(abs) : abs.toFixed(1).replace(".", ","));
}

export function usd(n: number): string {
  return `$${n.toFixed(n >= 1 ? 2 : 3)}`;
}

export interface CostRow {
  readonly key: string;
  readonly name: string;
  readonly account: string;
  readonly lessons: string;
  readonly inOut: string;
  readonly cache: string;
  readonly cost: string;
  readonly fee: string;
  readonly margin: string;
  readonly loss: boolean;
}

export interface CostView {
  readonly title: string;
  readonly note: string;
  readonly rows: readonly CostRow[];
  readonly system: CostRow | null;
  readonly total: CostRow;
  readonly losing: number;
}

function usageCells(u: UsageOut): Pick<CostRow, "inOut" | "cache" | "cost"> {
  return {
    inOut: `${tokens(u.inputTokens)} / ${tokens(u.outputTokens)}`,
    cache: `${tokens(u.cacheReadTokens)} / ${tokens(u.cacheWriteTokens)}`,
    cost: `${usd(u.costUsd)} ≈ ${creditDecimal(u.costCredit)} credit`,
  };
}

function learnerRow(l: LearnerCost): CostRow {
  return {
    key: l.profileId ?? l.name,
    name: l.name || "(không tên)",
    account: l.account ?? "Máy Mac (không đăng nhập)",
    lessons: String(l.lessons),
    ...usageCells(l),
    fee: `${creditDecimal(l.feeCredit)} credit`,
    margin: `${l.marginCredit > 0 ? "+" : ""}${creditDecimal(l.marginCredit)} credit`,
    loss: l.marginCredit < 0,
  };
}

/** Learners who used Claude (or paid) first; the others are left out of the table. */
export function costView(data: AiUsage | null): CostView | null {
  if (!data) return null;
  const used = data.learners.filter((l) => l.costUsd > 0 || l.lessons > 0 || l.feeCredit > 0);
  const t = data.total;
  const counted = data.countedSince
    ? `Token được đếm từ ${shortDate(data.countedSince)}; buổi cũ hơn chỉ có chi phí.`
    : "Chưa có lượt gọi Claude nào được đếm token.";
  const s = data.system;
  return {
    title: `Chi phí AI · ${data.days} ngày`,
    note:
      `Chi phí theo giá API của Claude (1 USD ≈ ${data.usdToCredit} credit). App đang chạy bằng ` +
      `gói thuê bao Claude nên đây là giá trị ước tính, không phải tiền bị trừ. ${counted}`,
    rows: used.map(learnerRow),
    system:
      s.costUsd > 0
        ? {
            key: "system",
            name: "Tóm tắt cho admin",
            account: "không thuộc học viên nào",
            lessons: "—",
            ...usageCells(s),
            fee: "—",
            margin: "—",
            loss: false,
          }
        : null,
    total: {
      key: "total",
      name: "Tổng",
      account: "",
      lessons: String(t.lessons),
      ...usageCells(t),
      fee: `${creditDecimal(t.feeCredit)} credit`,
      margin: `${t.marginCredit > 0 ? "+" : ""}${creditDecimal(t.marginCredit)} credit`,
      loss: t.marginCredit < 0,
    },
    losing: used.filter((l) => l.marginCredit < 0).length,
  };
}

const HEADS = [
  "Học viên",
  "Buổi",
  "Token vào / ra",
  "Cache đọc / ghi",
  "Chi phí",
  "Phí AI đã thu",
  "Chênh lệch",
];

function row(r: CostRow, cls = ""): HTMLElement {
  return el("tr", { class: cls, "data-cost": r.key }, [
    el("th", { scope: "row" }, [
      el("strong", { text: r.name }),
      ...(r.account ? [el("span", { class: "muted cost-account", text: r.account })] : []),
    ]),
    el("td", { text: r.lessons }),
    el("td", { text: r.inOut }),
    el("td", { text: r.cache }),
    amountEl("td", {}, r.cost),
    amountEl("td", {}, r.fee),
    amountEl("td", { class: r.loss ? "cost-loss" : "cost-gain" }, r.margin),
  ]);
}

/** Which page of the learners' rows is shown, and how to show another. */
export interface CostPaging {
  readonly page: number | undefined;
  readonly onPage: (page: number) => void;
}

export function costSection(vm: CostView, paged?: CostPaging): HTMLElement {
  // the learners are paged; the system's own line and the total stay under every page
  const at = pageOf(vm.rows, paged?.page);
  const nav = paged ? pager(at, paged.onPage, "cost-table-pager") : null;
  const body = [
    ...at.rows.map((r) => row(r)),
    ...(vm.system ? [row(vm.system, "cost-system")] : []),
  ];
  const table = el("table", { class: "cost-table" }, [
    el("thead", {}, [
      el(
        "tr",
        {},
        HEADS.map((h) => el("th", { scope: "col", text: h })),
      ),
    ]),
    el(
      "tbody",
      {},
      body.length
        ? body
        : [
            el("tr", {}, [
              el("td", {
                colspan: "7",
                text: "Chưa có học viên nào dùng Claude trong khoảng này.",
              }),
            ]),
          ],
    ),
    el("tfoot", {}, [row(vm.total, "cost-total")]),
  ]);
  const alert = vm.losing
    ? [
        el("p", { class: "cost-alert", role: "status" }, [
          lineIcon("info", 16),
          el("span", { text: `${vm.losing} học viên tốn chi phí AI nhiều hơn phí đã thu.` }),
        ]),
      ]
    : [];
  return el("section", { class: "sheet admin-card admin-wide", "data-testid": "admin-costs" }, [
    el("h2", { class: "card-title" }, [lineIcon("chart", 18), el("span", { text: vm.title })]),
    el("p", { class: "muted", text: vm.note }),
    ...alert,
    el("div", { class: "table-scroll h-scroll" }, [table]),
    ...(nav ? [nav] : []),
  ]);
}
