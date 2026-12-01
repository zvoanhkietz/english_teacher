/**
 * The strip at the top about the connection to Emma, and what to say when a lesson cannot start.
 *
 * A dropped connection usually comes back within a second (the phone switched network, the Mac
 * woke up), so "Mất kết nối" only shows after a few seconds of trying; when it comes back, a
 * short "Đã kết nối lại" replaces it.
 */
import { el } from "./dom";
import { lineIcon } from "./icons";

export const OFFLINE_TEXT = "Mất kết nối với Emma. Đang thử lại…";
export const BACK_TEXT = "Đã kết nối lại";
export const OFFLINE_AFTER_MS = 3000;
export const BACK_FOR_MS = 2000;

export type BannerState = "hidden" | "offline" | "back";

export interface Timers {
  readonly set: (run: () => void, ms: number) => number;
  readonly clear: (id: number) => void;
}

const browserTimers: Timers = {
  set: (run, ms) => window.setTimeout(run, ms),
  clear: (id) => window.clearTimeout(id),
};

/** Follows the connection and decides what the strip shows, waiting before it alarms. */
export class ConnectionBanner {
  private state: BannerState = "hidden";
  private everConnected = false;
  private timer: number | null = null;

  constructor(
    private readonly show: (state: BannerState) => void,
    private readonly timers: Timers = browserTimers,
  ) {}

  update(connected: boolean): void {
    if (connected) {
      this.everConnected = true;
      if (this.state === "back") return; // "Đã kết nối lại" fades on its own
      this.cancel(); // a short drop: never shown
      if (this.state === "offline") this.go("back", BACK_FOR_MS, "hidden");
      return;
    }
    if (this.state === "back") {
      this.cancel();
      this.go("hidden");
    }
    if (!this.everConnected || this.state === "offline" || this.timer !== null) return;
    this.timer = this.timers.set(() => {
      this.timer = null;
      this.go("offline");
    }, OFFLINE_AFTER_MS);
  }

  private go(state: BannerState, ms?: number, then?: BannerState): void {
    this.state = state;
    this.show(state);
    if (ms === undefined || then === undefined) return;
    this.timer = this.timers.set(() => {
      this.timer = null;
      this.go(then);
    }, ms);
  }

  private cancel(): void {
    if (this.timer !== null) this.timers.clear(this.timer);
    this.timer = null;
  }
}

export function paintBanner(banner: HTMLElement, state: BannerState): void {
  banner.hidden = state === "hidden";
  banner.dataset.state = state;
  banner.replaceChildren(
    ...(state === "offline" ? [lineIcon("offline", 18), el("span", { text: OFFLINE_TEXT })] : []),
    ...(state === "back" ? [lineIcon("online", 18), el("span", { text: BACK_TEXT })] : []),
  );
}

/** Error codes for a lesson that could not start because Emma is busy. */
export type BusyCode = "lesson_busy" | "server_busy";

const BUSY_FALLBACK: Record<BusyCode, string> = {
  lesson_busy:
    "Tài khoản này đang học với Emma ở một thiết bị khác. Kết thúc buổi học ở đó rồi thử lại. " +
    "Các trang khác vẫn dùng bình thường.",
  server_busy: "Emma đang bận dạy học viên khác. Thử lại sau ít phút.",
};

export function isBusy(code: string): code is BusyCode {
  return code === "lesson_busy" || code === "server_busy";
}

/** What to tell the learner: the server's words, or ours when it sent none. */
export function busyText(code: BusyCode, messageVi: string | null | undefined): string {
  const given = messageVi?.trim();
  return given ? given : BUSY_FALLBACK[code];
}

export function busyTitle(code: BusyCode): string {
  return code === "lesson_busy" ? "Đang học ở thiết bị khác" : "Emma đang bận";
}

export interface NoticeAction {
  readonly label: string;
  readonly run: () => void;
}

/** A small dialog over the page; "Đã hiểu" closes it, `action` adds a main button. */
export function showNotice(
  root: HTMLElement,
  title: string,
  text: string,
  action?: NoticeAction,
): HTMLElement {
  root.querySelector(".notice-overlay")?.remove();
  const ok = el("button", { class: action ? "ghost" : "primary", type: "button", text: "Đã hiểu" });
  const main = action
    ? el("button", { class: "primary", type: "button", text: action.label })
    : null;
  main?.addEventListener("click", () => action?.run());
  const box = el(
    "div",
    {
      class: "sheet notice",
      role: "alertdialog",
      "aria-modal": "true",
      "aria-labelledby": "notice-title",
    },
    [
      el("h2", { id: "notice-title", class: "notice-title", text: title }),
      el("p", { class: "notice-text", text }),
      el("div", { class: "notice-actions" }, main ? [main, ok] : [ok]),
    ],
  );
  const overlay = el("div", { class: "sheet-overlay notice-overlay", "data-testid": "notice" }, [
    box,
  ]);
  const close = () => overlay.remove();
  ok.addEventListener("click", close);
  overlay.addEventListener("keydown", (event) => {
    if (event.key === "Escape") close();
  });
  root.append(overlay);
  (main ?? ok).focus();
  return overlay;
}
