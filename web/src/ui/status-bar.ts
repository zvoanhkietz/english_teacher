import type { UiState } from "../state/store";
import { el, replaceChildren } from "./dom";
import { cueView } from "./head-cue";
import { icon } from "./layout";

const PHASE_LABEL: Readonly<Record<UiState["phase"], string>> = {
  idle: "Sẵn sàng",
  listening: "Đang nghe bạn",
  thinking: "Đang nghĩ…",
  speaking: "Đang nói",
};

export function statusText(state: UiState): string {
  if (state.connection === "connecting" || state.connection === "idle") return "Đang kết nối…";
  if (state.connection === "disconnected") return "Mất kết nối với server";
  // said here, in a few words: as a message box it covered the lesson (2026-12-02). First: in a
  // lesson the pill shows only for this, and it once showed "đang chờ bạn nói tiếp" beside the
  // cloud that said the same (2026-12-03)
  if (state.lessonActive && state.slowLink && state.phase !== "speaking") {
    return "Đường truyền chậm…";
  }
  if (state.holding) return "Emma đang chờ bạn suy nghĩ";
  if (state.pending) return "Emma đang chờ bạn nói tiếp…";
  if (!state.lessonActive) return "Chưa bắt đầu";
  return PHASE_LABEL[state.phase];
}

/**
 * The pill is for what the cloud beside her head does not say: that no lesson runs yet, that
 * the connection is gone, that the line is slow. In a lesson the cloud tells what she is doing,
 * and the same words a second time only covered her hat.
 */
export function statusShown(state: UiState): boolean {
  if (cueView(state) === null) return true;
  return state.slowLink && state.phase !== "speaking";
}

export interface StatusElements {
  /** The whole pill ("Emma · … · level"). */
  readonly statusPill: HTMLElement;
  readonly status: HTMLElement;
  readonly orb: HTMLElement;
  readonly startButton: HTMLButtonElement;
  readonly doneButton: HTMLButtonElement;
  readonly headphones: HTMLInputElement;
  readonly error: HTMLElement;
}

export function renderStatus(ui: StatusElements, state: UiState): void {
  const phase = state.lessonActive ? state.phase : "idle";
  ui.status.textContent = statusText(state);
  ui.statusPill.hidden = !statusShown(state);
  ui.status.dataset.phase = phase;
  ui.orb.dataset.phase = phase;
  ui.startButton.dataset.phase = phase;
  ui.startButton.dataset.active = String(state.lessonActive);
  const label = state.lessonActive ? "Kết thúc buổi học" : "Bắt đầu buổi học";
  ui.startButton.setAttribute("aria-label", label);
  ui.startButton.title = label;
  replaceChildren(ui.startButton, [
    el("span", { class: "ring", "aria-hidden": "true" }),
    icon(state.lessonActive ? "stop" : "mic"),
    el("span", { class: "label", text: state.lessonActive ? "Kết thúc" : "Bắt đầu học" }),
  ]);
  // a lesson cut by a drop can still be ended here ("Kết thúc"); a new one needs the connection
  ui.startButton.disabled = state.connection !== "connected" && !state.lessonInterrupted;
  ui.doneButton.hidden = !(state.lessonActive && state.pending);
  ui.doneButton.disabled = ui.doneButton.hidden;
  ui.headphones.checked = state.headphones;
  ui.error.hidden = state.error == null;
  ui.error.textContent = state.error?.message ?? "";
}
