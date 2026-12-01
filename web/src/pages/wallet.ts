/**
 * The wallet: the balance, every credit in and out ("Xem thêm" for older lines), and the courses
 * that ended, each with its settlement statement.
 */
import type { Course, Courses, Wallet } from "../api/course-schemas";
import { amountEl } from "../ui/amounts";
import { el, replaceChildren } from "../ui/dom";
import { lineIcon } from "../ui/icons";
import { loadMoreButton } from "../ui/load-more";
import { credit, type StatementView, statementCard, statementView, vnd } from "../ui/statement";
import { type WalletLine, walletLine } from "../ui/wallet";
import { errorBox } from "./profiles";

export interface PastCourse {
  readonly id: string;
  readonly title: string;
  readonly outcome: string;
  readonly refundText: string;
}

export interface WalletViewModel {
  readonly state: "loading" | "error" | "ready";
  readonly error: string | null;
  readonly balanceText: string;
  readonly vndText: string;
  readonly lines: readonly WalletLine[];
  readonly more: boolean;
  readonly past: readonly PastCourse[];
  /** The statement opened from the list of past courses. */
  readonly open: StatementView | null;
}

function past(c: Course): PastCourse | null {
  const vm = statementView(c);
  return vm
    ? { id: c.id, title: vm.title, outcome: vm.outcome, refundText: `Hoàn ${vm.refundText}` }
    : null;
}

export function walletView(
  wallet: Wallet | null,
  courses: Courses | null,
  error: string | null,
  openId: string | null = null,
): WalletViewModel {
  const settled = courses?.history ?? [];
  const opened = settled.find((c) => c.id === openId);
  return {
    state: wallet ? "ready" : error ? "error" : "loading",
    error,
    balanceText: wallet ? `${credit(wallet.balance)} credit` : "",
    vndText: wallet ? `≈ ${vnd(wallet.balance, wallet.creditVnd)}` : "",
    lines: (wallet?.events ?? []).map(walletLine),
    more: wallet?.more ?? false,
    past: settled.map(past).filter((p): p is PastCourse => p !== null),
    open: opened ? statementView(opened) : null,
  };
}

export interface WalletHandlers {
  readonly onMore: () => void;
  readonly onOpenCourse: (id: string | null) => void;
  readonly onRetry: () => void;
}

function ledger(lines: readonly WalletLine[]): HTMLElement {
  const items = lines.map((line) =>
    el("li", { class: `ledger-line ${line.kind}`, "data-event": String(line.id) }, [
      el("span", { class: "ledger-delta", text: line.amountText }),
      el("span", {
        class: "ledger-text",
        text: line.detail ? `${line.label} · ${line.detail}` : line.label,
      }),
      el("span", { class: "ledger-note muted", text: line.when }),
    ]),
  );
  return el("ul", { class: "ledger", "data-testid": "wallet-ledger" }, items);
}

function pastList(vm: WalletViewModel, on: WalletHandlers): HTMLElement {
  if (vm.past.length === 0)
    return el("p", { class: "muted", text: "Chưa có khoá học nào kết thúc." });
  const rows = vm.past.map((p) => {
    const row = el("button", { class: "lesson-row", type: "button", "data-course": p.id }, [
      el("span", { class: "lesson-icon" }, [lineIcon("course", 18)]),
      el("span", { class: "lesson-main" }, [
        el("span", { class: "lesson-when", text: p.title }),
        el("span", { class: "lesson-meta muted", text: p.outcome }),
      ]),
      amountEl("span", { class: "lesson-score" }, p.refundText),
    ]);
    row.addEventListener("click", () => on.onOpenCourse(p.id));
    return row;
  });
  return el("div", { class: "lesson-list", "data-testid": "past-courses" }, rows);
}

export function renderWallet(root: HTMLElement, vm: WalletViewModel, on: WalletHandlers): void {
  if (vm.state !== "ready") {
    const body = vm.error
      ? errorBox(vm.error, on.onRetry)
      : el("p", { class: "muted", text: "Đang tải…" });
    replaceChildren(root, [el("div", { class: "wallet-page", "data-testid": "wallet" }, [body])]);
    return;
  }
  const blocks: Node[] = [
    el("section", { class: "sheet wallet-balance" }, [
      el("span", { class: "topic-icon sun" }, [lineIcon("wallet", 28)]),
      el("div", {}, [
        amountEl("h1", { class: "page-title", "data-testid": "wallet-balance" }, vm.balanceText),
        amountEl("span", { class: "muted" }, `${vm.vndText} · 1 credit = 1 000 đ`),
      ]),
    ]),
  ];
  if (vm.open) blocks.push(statementCard(vm.open, () => on.onOpenCourse(null)));
  const history: Node[] = [
    el("h2", { class: "section-title", text: "Khoá học đã kết thúc" }),
    pastList(vm, on),
  ];
  blocks.push(el("section", { class: "sheet" }, history));
  const lines: Node[] = [
    el("h2", { class: "section-title", text: "Lịch sử ví" }),
    ledger(vm.lines),
  ];
  if (vm.more) lines.push(loadMoreButton(on.onMore));
  blocks.push(el("section", { class: "sheet" }, lines));
  replaceChildren(root, [el("div", { class: "wallet-page", "data-testid": "wallet" }, blocks)]);
}
