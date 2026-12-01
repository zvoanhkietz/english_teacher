/**
 * "Đăng ký khoá học": choose the band to reach, the months and the days a week, see the price
 * (asked from the server each time a choice changes), then pay it from the wallet.
 */

import {
  COURSE_MONTHS,
  type CourseChoice,
  GOALS,
  type Goal,
  type Quote,
} from "../api/course-schemas";
import { amountEl } from "./amounts";
import { el } from "./dom";
import { stageName } from "./dragon";
import { shortDate } from "./exams";
import { credit, vnd } from "./statement";

export interface QuoteView {
  readonly tuitionText: string;
  readonly monthlyText: string;
  readonly endText: string;
  readonly afterText: string;
  readonly enough: boolean;
  readonly warning: string;
}

export function quoteView(q: Quote): QuoteView {
  const after = q.balance - q.tuition;
  return {
    tuitionText: `Học phí: ${credit(q.tuition)} credit (≈ ${vnd(q.tuition)})`,
    monthlyText: `${credit(q.monthly)} credit mỗi tháng × ${q.months} tháng`,
    endText: `Kết thúc ngày ${shortDate(q.endsOn)}`,
    afterText: `Ví sau khi nạp: ${credit(Math.max(0, after))} credit`,
    enough: q.enough,
    warning: q.enough
      ? ""
      : `Không đủ credit: ví có ${credit(q.balance)}, cần ${credit(q.tuition)}.`,
  };
}

export const DEFAULT_CHOICE: CourseChoice = { goalCefr: "B1", months: 4, daysPerWeek: 5 };

function select(name: string, label: string, options: readonly [string, string][], value: string) {
  const s = el(
    "select",
    { name, "aria-label": label, "data-testid": `course-${name}` },
    options.map(([v, text]) => el("option", { value: v, text })),
  );
  s.value = value;
  return s;
}

function labelled(text: string, control: HTMLElement): HTMLElement {
  return el("label", { class: "field" }, [el("span", { class: "field-label", text }), control]);
}

export interface RegisterDeps {
  readonly quote: (choice: CourseChoice) => Promise<Quote>;
  readonly onConfirm: (choice: CourseChoice) => void;
}

function readChoice(goal: HTMLSelectElement, months: HTMLSelectElement, days: HTMLSelectElement) {
  return {
    goalCefr: (GOALS as readonly string[]).includes(goal.value) ? (goal.value as Goal) : "B1",
    months: Number(months.value),
    daysPerWeek: Number(days.value),
  } satisfies CourseChoice;
}

function quoteBox(vm: QuoteView | null, failed: boolean): Node[] {
  if (failed)
    return [el("p", { class: "form-error", text: "Không tính được học phí. Thử lại nhé." })];
  if (vm === null) return [el("p", { class: "muted", text: "Đang tính học phí…" })];
  const out: Node[] = [
    amountEl("p", { class: "quote-tuition", "data-testid": "quote-tuition" }, vm.tuitionText),
    amountEl("p", { class: "muted" }, vm.monthlyText),
    el("p", { class: "muted", text: vm.endText }),
    amountEl("p", {}, vm.afterText),
  ];
  if (!vm.enough)
    out.push(amountEl("p", { class: "form-error", "data-testid": "quote-short" }, vm.warning));
  return out;
}

export function openRegisterSheet(host: HTMLElement, deps: RegisterDeps): HTMLElement {
  const goal = select(
    "goal",
    "Mục tiêu",
    GOALS.map((g) => [g, `${stageName(g)} (${g})`]),
    DEFAULT_CHOICE.goalCefr,
  );
  const months = select(
    "months",
    "Số tháng",
    COURSE_MONTHS.map((m) => [String(m), `${m} tháng`]),
    String(DEFAULT_CHOICE.months),
  );
  const days = select(
    "days",
    "Số ngày học mỗi tuần",
    [3, 4, 5, 6, 7].map((d) => [String(d), `${d} ngày mỗi tuần`]),
    String(DEFAULT_CHOICE.daysPerWeek),
  );
  const box = el("div", { class: "quote", "data-testid": "quote", "aria-live": "polite" });
  const pay = el("button", {
    class: "primary",
    type: "button",
    "data-testid": "course-pay",
    text: "Nạp học phí và bắt đầu",
  });
  const later = el("button", { class: "ghost", type: "button", text: "Để sau" });
  const close = () => overlay.remove();
  let asked = 0;
  const refresh = async () => {
    asked += 1;
    const mine = asked; // only the newest answer is shown
    pay.disabled = true;
    box.replaceChildren(...quoteBox(null, false));
    try {
      const vm = quoteView(await deps.quote(readChoice(goal, months, days)));
      if (mine !== asked) return;
      box.replaceChildren(...quoteBox(vm, false));
      pay.disabled = !vm.enough;
    } catch {
      if (mine === asked) box.replaceChildren(...quoteBox(null, true));
    }
  };
  for (const s of [goal, months, days]) s.addEventListener("change", () => void refresh());
  pay.addEventListener("click", () => {
    close();
    deps.onConfirm(readChoice(goal, months, days));
  });
  later.addEventListener("click", close);
  const sheet = el(
    "section",
    {
      class: "challenge-sheet register-sheet",
      role: "dialog",
      "aria-modal": "true",
      "aria-label": "Đăng ký khoá học",
      "data-testid": "register-sheet",
    },
    [
      el("h2", { class: "sheet-title", text: "Đăng ký khoá học" }),
      labelled("Mục tiêu", goal),
      labelled("Trong bao lâu", months),
      labelled("Số ngày học mỗi tuần", days),
      box,
      el("p", {
        class: "muted",
        text: "Học phí chuyển từ ví vào quỹ khoá học. Thi đạt cuối khoá thì được hoàn lại.",
      }),
      el("div", { class: "form-actions sheet-actions" }, [pay, later]),
    ],
  );
  const overlay = el("div", { class: "sheet-overlay" }, [sheet]);
  host.append(overlay);
  void refresh();
  return overlay;
}
