/**
 * "Đợi đã": the learner asks Emma to wait while they think. She sends no reply and no nudge
 * until they speak again, press it again, or say they are done. It lets go on its own after a
 * while, so a forgotten press never freezes the lesson.
 */
import type { UiState } from "../state/store";

export const HOLD_MAX_MS = 30_000;

export interface HoldView {
  readonly shown: boolean;
  readonly pressed: boolean;
  readonly label: string;
}

/** Offered on the learner's turn only, and never in an exam (fluency is measured there). */
export function holdView(state: UiState, exam: boolean): HoldView {
  const shown =
    state.lessonActive && state.connection === "connected" && !exam && state.phase === "listening";
  return {
    shown,
    pressed: shown && state.holding,
    label: state.holding ? "Emma đang chờ · Tiếp tục" : "Đợi đã",
  };
}

export function renderHold(button: HTMLButtonElement, view: HoldView): void {
  button.hidden = !view.shown;
  button.disabled = !view.shown;
  button.setAttribute("aria-pressed", String(view.pressed));
  const label = button.querySelector("span");
  if (label && label.textContent !== view.label) label.textContent = view.label;
}

export interface HoldDeps {
  readonly state: () => UiState;
  readonly setHolding: (on: boolean) => void;
  readonly send: (on: boolean) => void;
  readonly setTimer: (fn: () => void, ms: number) => unknown;
  readonly clearTimer: (handle: unknown) => void;
}

/** Presses and the automatic release. */
export class HoldControl {
  private timer: unknown = null;

  constructor(private readonly deps: HoldDeps) {}

  toggle(): void {
    this.set(!this.deps.state().holding);
  }

  set(on: boolean): void {
    this.cancelTimer();
    this.deps.setHolding(on);
    this.deps.send(on);
    if (on) {
      this.timer = this.deps.setTimer(() => {
        this.timer = null;
        if (this.deps.state().holding) this.set(false);
      }, HOLD_MAX_MS);
    }
  }

  private cancelTimer(): void {
    if (this.timer !== null) this.deps.clearTimer(this.timer);
    this.timer = null;
  }
}
