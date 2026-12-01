/**
 * Pull to refresh for phones. The app scrolls inside its own page box and runs as an installed
 * app, so the browser's own pull-to-refresh never fires: pulling down from the top of a page
 * shows a small arrow and, when let go far enough, reloads the page.
 */
import { el } from "./dom";
import { lineIcon } from "./icons";

export const PULL_THRESHOLD = 70; // px of finger travel that reloads
const PULL_MAX = 110; // the arrow stops following the finger here
const RESISTANCE = 0.5; // the arrow moves half as far as the finger

export type PullState = "idle" | "pulling" | "ready";

/** What a pull of `distance` px (finger travel, from where it started) means. */
export function pullState(distance: number, threshold = PULL_THRESHOLD): PullState {
  if (distance <= 0) return "idle";
  return distance >= threshold ? "ready" : "pulling";
}

/** How far the arrow is drawn down for a finger travel of `distance` px. */
export function pullOffset(distance: number): number {
  return Math.round(Math.min(PULL_MAX, Math.max(0, distance)) * RESISTANCE);
}

export function pullLabel(state: PullState): string {
  return state === "ready" ? "Thả để tải lại" : "Kéo xuống để tải lại";
}

export interface PullOptions {
  /** Pull to refresh applies now (not on the call screen, not during a lesson). */
  readonly enabled: () => boolean;
  readonly onRefresh: () => void;
}

function paint(box: HTMLElement, distance: number, still: boolean): void {
  const state = pullState(distance);
  box.hidden = state === "idle";
  box.dataset.state = state;
  box.style.transform = still ? "" : `translateY(${pullOffset(distance)}px)`;
  const label = box.querySelector(".pull-label");
  if (label) label.textContent = pullLabel(state);
}

/** Watch `scroller` for a pull from its top; the indicator is put before it. */
export function attachPullToRefresh(scroller: HTMLElement, options: PullOptions): HTMLElement {
  const box = el("div", { class: "pull-refresh", role: "status", "aria-live": "polite" }, [
    lineIcon("refresh", 18),
    el("span", { class: "pull-label" }),
  ]);
  box.hidden = true;
  scroller.before(box);
  const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
  let startY: number | null = null;
  let distance = 0;
  scroller.addEventListener(
    "touchstart",
    (event) => {
      const touch = event.touches[0];
      startY = options.enabled() && scroller.scrollTop <= 0 && touch ? touch.clientY : null;
      distance = 0;
    },
    { passive: true },
  );
  scroller.addEventListener(
    "touchmove",
    (event) => {
      const touch = event.touches[0];
      if (startY === null || !touch) return;
      if (scroller.scrollTop > 0) startY = null; // scrolled instead of pulled
      distance = startY === null ? 0 : touch.clientY - startY;
      paint(box, distance, still);
    },
    { passive: true },
  );
  const end = () => {
    const ready = startY !== null && pullState(distance) === "ready";
    startY = null;
    distance = 0;
    paint(box, 0, still);
    if (ready && options.enabled()) options.onRefresh();
  };
  scroller.addEventListener("touchend", end);
  scroller.addEventListener("touchcancel", end);
  return box;
}
