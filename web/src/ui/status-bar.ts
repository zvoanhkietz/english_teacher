import type { UiState } from "../state/store";
import { el, replaceChildren } from "./dom";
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
  if (state.holding) return "Emma đang chờ bạn suy nghĩ";
  if (state.pending) return "Emma đang chờ bạn nói tiếp…";
  if (!state.lessonActive) return "Chưa bắt đầu";
  // said here, in a few words: as a message box it covered the lesson (2026-12-02)
  if (state.slowLink && state.phase !== "speaking") return "Đường truyền chậm…";
  return PHASE_LABEL[state.phase];
}

export interface StatusElements {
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
  ui.startButton.disabled = state.connection !== "connected";
  ui.doneButton.hidden = !(state.lessonActive && state.pending);
  ui.doneButton.disabled = ui.doneButton.hidden;
  ui.headphones.checked = state.headphones;
  ui.error.hidden = state.error == null;
  ui.error.textContent = state.error?.message ?? "";
}
