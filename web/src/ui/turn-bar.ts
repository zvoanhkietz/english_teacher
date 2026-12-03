/**
 * Whose turn is it? A bar under the conversation (and the colour of the call controls) tells the
 * learner when to speak, when Emma is thinking or talking, and offers a hint on their turn.
 */
import type { UiState } from "../state/store";

export type Turn = "none" | "you" | "you-speaking" | "emma-thinking" | "emma-speaking";

export interface TurnInfo {
  readonly turn: Turn;
  readonly text: string;
  /** The hint button helps only when the learner is expected to speak. */
  readonly canHint: boolean;
}

export function turnInfo(state: UiState): TurnInfo {
  if (!state.lessonActive || state.connection !== "connected") {
    return { turn: "none", text: "Bấm “Bắt đầu học” để gọi Emma", canHint: false };
  }
  if (state.learnerSpeaking) {
    return { turn: "you-speaking", text: "Emma đang nghe bạn…", canHint: false };
  }
  if (state.holding) {
    return {
      turn: "you",
      text: "Emma đang chờ — cứ suy nghĩ, nói tiếp khi sẵn sàng",
      canHint: false,
    };
  }
  if (state.pending) {
    return {
      turn: "you",
      text: "Emma đang chờ bạn nói tiếp… (nhấn phím cách khi xong)",
      canHint: false,
    };
  }
  if (state.waitingFor === "bye") {
    return {
      turn: "emma-speaking",
      text: "Emma chào tạm biệt — buổi học sẽ tự đóng",
      canHint: false,
    };
  }
  switch (state.phase) {
    case "thinking":
      return { turn: "emma-thinking", text: "Emma đang suy nghĩ…", canHint: false };
    case "speaking":
      return {
        turn: "emma-speaking",
        text: "Emma đang nói — nói chen để ngắt lời",
        canHint: false,
      };
    default:
      if (state.waitingFor === "ready") {
        return {
          turn: "you",
          text: "Emma hỏi bạn sẵn sàng chưa — nói “Yes” để bắt đầu",
          canHint: false,
        };
      }
      if (state.waitingFor === "answer") {
        return {
          turn: "you",
          text: "Emma hỏi bạn còn đó không — nói gì đó để học tiếp",
          canHint: true,
        };
      }
      return { turn: "you", text: "Đến lượt bạn — hãy nói", canHint: true };
  }
}

export interface TurnBarElements {
  readonly root: HTMLElement;
  readonly turnBar: HTMLElement;
  readonly turnText: HTMLElement;
  readonly hintButton: HTMLButtonElement;
}

export function renderTurn(ui: TurnBarElements, state: UiState): void {
  const info = turnInfo(state);
  ui.root.dataset.turn = info.turn;
  ui.turnBar.dataset.turn = info.turn;
  if (ui.turnText.textContent !== info.text) ui.turnText.textContent = info.text;
  ui.hintButton.hidden = !info.canHint;
  ui.hintButton.disabled = !info.canHint;
}
