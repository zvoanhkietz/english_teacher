/** The wallet's ledger lines in Vietnamese (pure). Server: learner/sqlite_wallet.py. */
import type { WalletEvent } from "../api/course-schemas";
import { signedCredit } from "./statement";

const KINDS: Readonly<Record<string, string>> = {
  grant: "Credit tặng",
  course_deposit: "Nạp vào khoá học",
  refund: "Hoàn về ví",
  ai_fee: "Phí dùng AI",
};

/** "05/12" on this device's calendar for a stored time. */
export function dayMonth(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")}`;
}

export interface WalletLine {
  readonly id: number;
  readonly label: string;
  readonly detail: string;
  readonly amountText: string;
  readonly kind: "gain" | "loss";
  readonly when: string;
  readonly courseId: string | null;
}

export function walletLine(e: WalletEvent): WalletLine {
  const kind = KINDS[e.kind] ?? "Thay đổi credit khác";
  // "Credit tặng" + "Credit tặng khi dùng thử": say it once, the longer way
  const longer = e.detail.startsWith(kind) ? e.detail : null;
  return {
    id: e.id,
    label: longer ?? kind,
    detail: longer || e.detail === kind ? "" : e.detail,
    amountText: signedCredit(e.amount),
    kind: e.amount >= 0 ? "gain" : "loss",
    when: dayMonth(e.at),
    courseId: e.courseId,
  };
}
