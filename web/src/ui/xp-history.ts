/**
 * The XP book on the home page: every plus and every minus, newest first, with the day and the
 * reason. The newest five lines are shown; "Xem thêm" brings older ones.
 */
import type { LedgerEntry } from "../api/schemas";
import { amountEl } from "./amounts";
import { el } from "./dom";
import { loadMoreButton } from "./load-more";
import { ledgerLine } from "./xp";

export interface XpHistoryRow {
  readonly when: string;
  readonly text: string;
  readonly note: string;
  readonly deltaText: string;
  readonly kind: "gain" | "loss" | "none";
}

export interface XpHistoryView {
  readonly rows: readonly XpHistoryRow[];
  readonly more: boolean;
  /** "+175 XP, −84 XP trong 7 dòng": what the shown lines add up to. */
  readonly totalText: string;
}

const pad = (n: number): string => String(n).padStart(2, "0");

/** "Hôm nay 20:30", "Hôm qua 09:05" or "30/11 20:30", on the viewer's own clock. */
export function whenText(iso: string, now: Date): string {
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return "";
  const time = `${pad(at.getHours())}:${pad(at.getMinutes())}`;
  const dayOf = (d: Date): number => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const days = Math.round((dayOf(now) - dayOf(at)) / 86_400_000);
  if (days === 0) return `Hôm nay ${time}`;
  if (days === 1) return `Hôm qua ${time}`;
  return `${pad(at.getDate())}/${pad(at.getMonth() + 1)} ${time}`;
}

export function xpHistoryView(
  entries: readonly LedgerEntry[],
  more: boolean,
  now: Date,
): XpHistoryView {
  const gained = entries.reduce((sum, e) => sum + Math.max(0, e.applied), 0);
  const lost = entries.reduce((sum, e) => sum + Math.max(0, -e.applied), 0);
  return {
    rows: entries.map((e) => {
      const line = ledgerLine(e);
      return {
        when: whenText(e.at, now),
        text: line.text,
        note: line.note,
        deltaText: line.deltaText,
        kind: line.kind,
      };
    }),
    more,
    totalText: `+${gained} XP, −${lost} XP trong ${entries.length} dòng gần nhất`,
  };
}

/** The table of the home page's "Lịch sử XP" card (its body). */
export function xpHistoryBody(vm: XpHistoryView, onMore?: () => void): Node[] {
  if (vm.rows.length === 0) {
    return [
      el("p", {
        class: "muted card-text",
        text: "Chưa có dòng nào. XP được cộng khi bạn đạt nhiệm vụ và trừ khi trượt hoặc bỏ dở.",
      }),
    ];
  }
  const rows = vm.rows.map((r) =>
    el("tr", { class: `xp-row ${r.kind}` }, [
      el("td", { class: "xp-when muted", text: r.when }),
      el("td", { class: "xp-what" }, [
        el("span", { text: r.text }),
        ...(r.note ? [el("span", { class: "xp-note muted", text: r.note })] : []),
      ]),
      amountEl("td", { class: "xp-delta" }, r.deltaText),
    ]),
  );
  const table = el("table", { class: "xp-history", "data-testid": "xp-history" }, [
    el("thead", {}, [
      el("tr", {}, [
        el("th", { scope: "col", text: "Lúc" }),
        el("th", { scope: "col", text: "Việc" }),
        el("th", { scope: "col", class: "xp-delta", text: "XP" }),
      ]),
    ]),
    el("tbody", {}, rows),
  ]);
  const body: Node[] = [amountEl("p", { class: "muted card-text" }, vm.totalText), table];
  if (vm.more && onMore) body.push(loadMoreButton(onMore));
  return body;
}
