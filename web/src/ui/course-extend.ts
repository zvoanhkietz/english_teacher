/**
 * Giving a course more time: as many days as the learner wants, or a new last day, from one
 * day to one month past the course's end. Once, for 10% of the tuition however long.
 */
import type { Course } from "../api/course-schemas";
import { amountEl, amountText } from "./amounts";
import { el } from "./dom";
import { credit } from "./statement";

const DAY_MS = 86_400_000;

/** "2027-02-05" + 3 days -> "2027-02-08" (calendar days, no time zone surprises). */
export function addDays(iso: string, days: number): string {
  const [y, m, d] = iso.split("-").map(Number);
  const at = new Date(Date.UTC(y ?? 1970, (m ?? 1) - 1, (d ?? 1) + days));
  return at.toISOString().slice(0, 10);
}

export function daysBetween(fromIso: string, toIso: string): number {
  return Math.round(
    (Date.parse(`${toIso}T00:00:00Z`) - Date.parse(`${fromIso}T00:00:00Z`)) / DAY_MS,
  );
}

export function longDate(iso: string): string {
  const [y, m, d] = iso.split("-");
  return `${d}/${m}/${y}`;
}

export interface ExtendChoice {
  readonly days: number;
  readonly until: string;
}

export interface ExtendView {
  readonly endsOn: string;
  readonly latest: string;
  readonly maxDays: number;
  readonly fee: number;
  readonly quick: readonly { label: string; days: number }[];
}

export function extendView(c: Course): ExtendView {
  const latest = c.extendUntilMax ?? addDays(c.endsOn, 30);
  const maxDays = Math.max(1, daysBetween(c.endsOn, latest));
  const quick = [
    { label: "+7 ngày", days: 7 },
    { label: "+14 ngày", days: 14 },
    { label: "+1 tháng", days: maxDays },
  ].filter((q) => q.days <= maxDays);
  return { endsOn: c.endsOn, latest, maxDays, fee: c.extendFee, quick };
}

/** A choice kept within one day .. one month; the days and the date always agree. */
export function clampChoice(view: ExtendView, days: number): ExtendChoice {
  const kept = Math.min(view.maxDays, Math.max(1, Math.round(Number.isFinite(days) ? days : 1)));
  return { days: kept, until: addDays(view.endsOn, kept) };
}

function summary(view: ExtendView, choice: ExtendChoice): string {
  return `Kết thúc mới: ${longDate(choice.until)} (thêm ${choice.days} ngày) · trừ ${credit(view.fee)} credit`;
}

/** The sheet: quick choices, a number of days, or a date; then confirm. */
export function extendSheet(
  host: HTMLElement,
  course: Course,
  onConfirm: (choice: ExtendChoice) => void,
): HTMLElement {
  const view = extendView(course);
  let choice = clampChoice(view, Math.min(7, view.maxDays));
  const days = el("input", {
    type: "number",
    min: "1",
    max: String(view.maxDays),
    inputmode: "numeric",
    "data-testid": "extend-days",
    "aria-label": "Số ngày gia hạn",
  }) as HTMLInputElement;
  const date = el("input", {
    type: "date",
    min: addDays(view.endsOn, 1),
    max: view.latest,
    "data-testid": "extend-until",
    "aria-label": "Ngày kết thúc mới",
  }) as HTMLInputElement;
  const line = el("p", { class: "extend-summary", "aria-live": "polite" });
  const show = (next: ExtendChoice) => {
    choice = next;
    days.value = String(next.days);
    date.value = next.until;
    line.replaceChildren(...amountText(summary(view, next)));
  };
  days.addEventListener("input", () => {
    if (days.value) show(clampChoice(view, Number(days.value)));
  });
  date.addEventListener("change", () => {
    if (date.value) show(clampChoice(view, daysBetween(view.endsOn, date.value)));
  });
  const close = () => overlay.remove();
  const chips = view.quick.map((q) => {
    const b = el("button", { type: "button", class: "chip", text: q.label });
    b.addEventListener("click", () => show(clampChoice(view, q.days)));
    return b;
  });
  const yes = amountEl(
    "button",
    { type: "button", class: "primary", "data-testid": "confirm-yes" },
    `Gia hạn, trừ ${credit(view.fee)} credit`,
  );
  yes.addEventListener("click", () => {
    close();
    onConfirm(choice);
  });
  const no = el("button", { type: "button", class: "ghost", text: "Thôi" });
  no.addEventListener("click", close);
  const sheet = el(
    "section",
    {
      class: "challenge-sheet confirm-sheet extend-sheet",
      role: "dialog",
      "aria-modal": "true",
      "aria-label": "Gia hạn khoá học",
    },
    [
      el("h2", { class: "sheet-title", text: "Gia hạn khoá học" }),
      el("p", {
        text:
          `Khoá học kết thúc ngày ${longDate(view.endsOn)}. Bạn được gia hạn một lần, ` +
          `muộn nhất tới ${longDate(view.latest)} (một tháng).`,
      }),
      amountEl(
        "p",
        { class: "muted" },
        `Phí: ${credit(view.fee)} credit (10% học phí), dù gia hạn bao nhiêu ngày.`,
      ),
      el("div", { class: "chip-row", role: "group", "aria-label": "Chọn nhanh" }, chips),
      el("div", { class: "extend-fields" }, [
        el("label", { class: "field" }, [el("span", { text: "Số ngày" }), days]),
        el("label", { class: "field" }, [
          el("span", { text: "Hoặc chọn ngày kết thúc mới" }),
          date,
        ]),
      ]),
      line,
      el("div", { class: "form-actions sheet-actions" }, [yes, no]),
    ],
  );
  const overlay = el("div", { class: "sheet-overlay", "data-testid": "extend" }, [sheet]);
  overlay.addEventListener("keydown", (event) => {
    if (event.key === "Escape") close();
  });
  show(choice);
  host.append(overlay);
  days.focus();
  return overlay;
}
