/**
 * The settlement statement of a course: what was paid in, every fee and deduction, and what
 * went back to the wallet (server: learner/tuition.py settle). Pure view + a small renderer.
 */
import type { Course } from "../api/course-schemas";
import { amountEl } from "./amounts";
import { el } from "./dom";
import { shortDate } from "./exams";
import { lineIcon } from "./icons";

/** Thousands with a narrow no-break space: 18 800. */
export function credit(n: number): string {
  const sign = n < 0 ? "−" : "";
  return sign + String(Math.abs(Math.round(n))).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
}

/** "+3 000", "−300", "0". */
export function signedCredit(n: number): string {
  return n > 0 ? `+${credit(n)}` : credit(n);
}

/** What the credit is worth in đồng (1 credit = 1 000 đ). */
export function vnd(n: number, perCredit = 1000): string {
  return `${credit(n * perCredit)} đ`;
}

const OUTCOMES: Readonly<Record<string, { label: string; tone: "teal" | "coral" | "sun" }>> = {
  passed: { label: "Hoàn thành khoá học", tone: "teal" },
  failed: { label: "Khoá học không đạt", tone: "coral" },
  abandoned: { label: "Đã bỏ khoá học", tone: "coral" },
};

export interface StatementLine {
  readonly label: string;
  readonly amountText: string;
  readonly kind: "in" | "out";
}

export interface StatementView {
  readonly courseId: string;
  readonly title: string;
  readonly period: string;
  readonly outcome: string;
  readonly tone: "teal" | "coral" | "sun";
  readonly lines: readonly StatementLine[];
  readonly refundText: string;
  readonly refundVnd: string;
  readonly reason: string;
  /** Nothing comes back: the reason is shown first, in bold. */
  readonly nothing: boolean;
}

export function courseTitle(c: Pick<Course, "goalCefr" | "months">): string {
  return `Khoá ${c.goalCefr} · ${c.months} tháng`;
}

/** null for a course that is not settled yet (it has no statement). */
export function statementView(c: Course): StatementView | null {
  const s = c.statement;
  if (s === null) return null;
  const look = OUTCOMES[s.outcome] ?? { label: "Đã tất toán", tone: "sun" as const };
  return {
    courseId: c.id,
    title: courseTitle(c),
    period: `${shortDate(c.startedOn)} → ${shortDate(c.endsOn)}`,
    outcome: look.label,
    tone: look.tone,
    lines: s.lines.map((line) => ({
      label: line.labelVi,
      amountText: signedCredit(line.amount),
      kind: line.amount >= 0 ? "in" : "out",
    })),
    refundText: `${credit(s.refund)} credit`,
    refundVnd: `≈ ${vnd(s.refund)}`,
    reason: s.reasonVi,
    nothing: s.refund <= 0,
  };
}

function table(vm: StatementView): HTMLElement {
  const rows = vm.lines.map((line) =>
    el("tr", { class: `statement-line ${line.kind}` }, [
      el("th", { scope: "row", text: line.label }),
      el("td", { text: line.amountText }),
    ]),
  );
  const total = el("tr", { class: "statement-total" }, [
    el("th", { scope: "row", text: "Hoàn về ví" }),
    amountEl("td", { "data-testid": "statement-refund" }, vm.refundText),
  ]);
  return el("table", { class: "statement-table" }, [
    el("tbody", {}, rows),
    el("tfoot", {}, [total]),
  ]);
}

/** The statement card; `onDone` adds an "Đã xem" button (home shows it once). */
export function statementCard(vm: StatementView, onDone?: () => void): HTMLElement {
  const reason = el("p", {
    class: vm.nothing ? "statement-reason strong" : "statement-reason",
    "data-testid": "statement-reason",
    text: vm.reason,
  });
  const children: Node[] = [
    el("header", { class: "statement-head" }, [
      el("span", { class: `topic-icon ${vm.tone}` }, [lineIcon("flag", 22)]),
      el("div", {}, [
        el("h3", { class: "statement-title", text: `${vm.outcome}: ${vm.title}` }),
        el("span", { class: "muted", text: vm.period }),
      ]),
    ]),
  ];
  if (vm.nothing) children.push(reason);
  children.push(table(vm));
  children.push(el("p", { class: "muted statement-vnd", text: vm.refundVnd }));
  if (!vm.nothing) children.push(reason);
  if (onDone) {
    const done = el("button", { class: "ghost small", type: "button", text: "Đã xem" });
    done.addEventListener("click", onDone);
    children.push(done);
  }
  return el(
    "section",
    { class: `sheet statement ${vm.tone}`, "data-testid": "statement", "data-course": vm.courseId },
    children,
  );
}
