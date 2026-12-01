/**
 * "Buổi học hôm nay thế nào?": after a lesson in which the learner spoke, five stars (each with
 * its name, so it is easy to pick), an optional comment, "Gửi" / "Để sau". Asked once per lesson
 * (remembered in this browser); it never blocks the report, and the report keeps a button to
 * rate later.
 */
import type { RatingScale } from "../api/admin-schemas";
import { el } from "./dom";
import { lineIcon } from "./icons";

export const STAR_LABELS: readonly string[] = [
  "Rất không hài lòng",
  "Không hài lòng",
  "Bình thường",
  "Hài lòng",
  "Rất hài lòng",
];
export const LOW_STARS = 2;
export const LOW_THANKS = "Cảm ơn bạn, Emma sẽ xem lại buổi này để cải thiện.";
export const RATE_TITLE = "Buổi học hôm nay thế nào?";
export const RATE_LATER = "Đánh giá buổi này";
const ASKED_KEY = "emma.rated";
const MAX_REMEMBERED = 200;

/** The names of the five stars, from the server when it has them. */
export function starLabels(scale: RatingScale | null): readonly string[] {
  if (scale?.length !== 5) return STAR_LABELS;
  return [...scale].sort((a, b) => a.stars - b.stars).map((s) => s.label);
}

export function starText(stars: number, labels: readonly string[] = STAR_LABELS): string {
  return `${stars} sao · ${labels[stars - 1] ?? ""}`;
}

// ---------- which lessons were already asked (this browser) ----------
function readAsked(store: Storage | null): Record<string, number> {
  try {
    const raw = store?.getItem(ASKED_KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === "object" ? (parsed as Record<string, number>) : {};
  } catch {
    return {};
  }
}

/** 0: asked and put off ("Để sau"); 1..5: rated with that many stars; undefined: never asked. */
export function askedFor(store: Storage | null, lessonId: string): number | undefined {
  const value = readAsked(store)[lessonId];
  return typeof value === "number" ? value : undefined;
}

export function markAsked(store: Storage | null, lessonId: string, stars: number): void {
  const entries = Object.entries({ ...readAsked(store), [lessonId]: stars }).slice(-MAX_REMEMBERED);
  try {
    store?.setItem(ASKED_KEY, JSON.stringify(Object.fromEntries(entries)));
  } catch {
    // private mode: the learner may be asked again, nothing worse
  }
}

/** Ask after this lesson? Only if the learner spoke and was never asked about it. */
export function shouldAsk(store: Storage | null, lessonId: string, learnerTurns: number): boolean {
  return learnerTurns > 0 && askedFor(store, lessonId) === undefined;
}

// ---------- the sheet ----------
export interface RatingSheetDeps {
  readonly labels: readonly string[];
  readonly send: (stars: number, comment: string) => Promise<void>;
  readonly onLater: () => void;
  readonly onSent: (stars: number) => void;
}

function starButton(n: number, label: string): HTMLButtonElement {
  return el(
    "button",
    {
      class: "star",
      type: "button",
      role: "radio",
      "aria-checked": "false",
      "aria-label": `${n} sao: ${label}`,
      tabindex: n === 1 ? "0" : "-1",
      "data-stars": String(n),
    },
    [lineIcon("star", 30), el("span", { class: "star-label", text: label })],
  );
}

function paintStars(row: HTMLElement, picked: number): void {
  for (const b of row.querySelectorAll<HTMLButtonElement>(".star")) {
    const n = Number(b.dataset.stars);
    b.classList.toggle("on", n <= picked);
    b.setAttribute("aria-checked", String(n === picked));
    b.tabIndex = n === (picked || 1) ? 0 : -1;
  }
}

/** Arrow keys move the choice, as in any radio group. */
function bindKeys(row: HTMLElement, pick: (n: number) => void, current: () => number): void {
  row.addEventListener("keydown", (event) => {
    const step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const next = Math.min(5, Math.max(1, (current() || 1) + step));
    pick(next);
    row.querySelector<HTMLButtonElement>(`[data-stars="${next}"]`)?.focus();
  });
}

function starRow(labels: readonly string[], onPick: (n: number) => void): HTMLElement {
  const row = el("div", {
    class: "star-row",
    role: "radiogroup",
    "aria-label": "Số sao",
    "data-testid": "rating-stars",
  });
  let picked = 0;
  const pick = (n: number) => {
    picked = n;
    paintStars(row, n);
    onPick(n);
  };
  for (let n = 1; n <= 5; n += 1) {
    const button = starButton(n, labels[n - 1] ?? "");
    button.addEventListener("click", () => pick(n));
    row.append(button);
  }
  bindKeys(row, pick, () => picked);
  return row;
}

export function openRatingSheet(host: HTMLElement, deps: RatingSheetDeps): HTMLElement {
  let stars = 0;
  const chosen = el("p", { class: "star-chosen", "aria-live": "polite", text: "Chọn số sao" });
  const thanks = el("p", { class: "muted low-thanks", text: LOW_THANKS });
  thanks.hidden = true;
  const comment = el("textarea", {
    class: "rating-comment",
    rows: "3",
    maxlength: "1000",
    placeholder: "Điều bạn thích, hoặc điều Emma nên làm khác…",
    "aria-label": "Góp ý thêm (không bắt buộc)",
  });
  const send = el("button", { class: "primary", type: "button", text: "Gửi" });
  send.disabled = true;
  const later = el("button", { class: "ghost", type: "button", text: "Để sau" });
  const error = el("p", { class: "form-error", role: "alert" });
  error.hidden = true;
  const row = starRow(deps.labels, (n) => {
    stars = n;
    chosen.textContent = starText(n, deps.labels);
    thanks.hidden = n > LOW_STARS;
    send.disabled = false;
  });
  const overlay = sheetOverlay([
    el("h2", { class: "sheet-title", text: RATE_TITLE }),
    row,
    chosen,
    thanks,
    el("label", { class: "field" }, [el("span", { text: "Góp ý thêm (không bắt buộc)" }), comment]),
    error,
    el("div", { class: "form-actions sheet-actions" }, [send, later]),
  ]);
  const close = () => overlay.remove();
  later.addEventListener("click", () => {
    close();
    deps.onLater();
  });
  send.addEventListener("click", () => {
    send.disabled = true;
    deps
      .send(stars, comment.value.trim())
      .then(() => {
        close();
        deps.onSent(stars);
      })
      .catch(() => {
        error.textContent = "Chưa gửi được. Bạn thử lại nhé.";
        error.hidden = false;
        send.disabled = false;
      });
  });
  host.append(overlay);
  row.querySelector<HTMLButtonElement>(".star")?.focus();
  return overlay;
}

function sheetOverlay(children: readonly Node[]): HTMLElement {
  const sheet = el(
    "section",
    {
      class: "challenge-sheet rating-sheet",
      role: "dialog",
      "aria-modal": "true",
      "aria-label": RATE_TITLE,
      "data-testid": "rating-sheet",
    },
    children,
  );
  return el("div", { class: "sheet-overlay" }, [sheet]);
}

// ---------- the flow ----------
export interface RatingPromptDeps {
  readonly host: HTMLElement;
  readonly store: Storage | null;
  readonly scale: () => Promise<RatingScale>;
  readonly learnerTurns: (lessonId: string) => Promise<number>;
  readonly rate: (lessonId: string, stars: number, comment: string) => Promise<unknown>;
  readonly toast?: (text: string) => void;
  /** Rated or put off: the report may redraw its button. */
  readonly onChange?: (lessonId: string) => void;
}

/** Asks after a lesson, and again when the learner presses "Đánh giá buổi này". */
export class RatingPrompt {
  private labels: readonly string[] = STAR_LABELS;
  private loaded = false;

  constructor(private readonly deps: RatingPromptDeps) {}

  /** A lesson was saved: ask about it, unless the learner did not speak or was asked. */
  async afterLesson(lessonId: string): Promise<void> {
    if (askedFor(this.deps.store, lessonId) !== undefined) return;
    const turns = await this.deps.learnerTurns(lessonId).catch(() => 0);
    if (shouldAsk(this.deps.store, lessonId, turns)) await this.open(lessonId);
  }

  async open(lessonId: string): Promise<void> {
    if (this.deps.host.querySelector("[data-testid=rating-sheet]")) return;
    await this.loadLabels();
    openRatingSheet(this.deps.host, {
      labels: this.labels,
      send: async (stars, comment) => {
        await this.deps.rate(lessonId, stars, comment);
      },
      onLater: () => {
        if (askedFor(this.deps.store, lessonId) === undefined)
          markAsked(this.deps.store, lessonId, 0);
        this.deps.onChange?.(lessonId);
      },
      onSent: (stars) => {
        markAsked(this.deps.store, lessonId, stars);
        this.deps.onChange?.(lessonId);
        this.deps.toast?.(stars <= LOW_STARS ? LOW_THANKS : "Cảm ơn bạn đã đánh giá!");
      },
    });
  }

  private async loadLabels(): Promise<void> {
    if (this.loaded) return;
    this.loaded = true;
    this.labels = starLabels(await this.deps.scale().catch(() => null));
  }
}

/** The small button on the report: rate later, or change the rating. */
export function rateLaterButton(stars: number | undefined, onRate: () => void): HTMLElement {
  const label = stars ? `Đã đánh giá ${starText(stars)} · Đổi` : RATE_LATER;
  const button = el(
    "button",
    { class: "ghost rate-later", type: "button", "data-testid": "rate-later" },
    [lineIcon("star", 16), el("span", { text: label })],
  );
  button.addEventListener("click", onRate);
  return button;
}
