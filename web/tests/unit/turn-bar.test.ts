import { describe, expect, it } from "vitest";
import { initialState, type UiState } from "../../src/state/store";
import { renderHeadCue, renderTurn, turnInfo } from "../../src/ui/turn-bar";

const live = (patch: Partial<UiState>): UiState => ({
  ...initialState,
  connection: "connected",
  lessonActive: true,
  phase: "listening",
  ...patch,
});

describe("turn bar", () => {
  it("tells the learner whose turn it is", () => {
    expect(turnInfo(initialState).turn).toBe("none");
    expect(turnInfo(live({}))).toMatchObject({ turn: "you", canHint: true });
    expect(turnInfo(live({ learnerSpeaking: true })).turn).toBe("you-speaking");
    expect(turnInfo(live({ pending: true }))).toMatchObject({ turn: "you", canHint: false });
    expect(turnInfo(live({ phase: "thinking" })).turn).toBe("emma-thinking");
    expect(turnInfo(live({ phase: "speaking" })).turn).toBe("emma-speaking");
  });

  it("renders the turn on the app root and shows the hint only on the learner's turn", () => {
    const ui = {
      root: document.createElement("main"),
      turnBar: document.createElement("div"),
      turnText: document.createElement("span"),
      hintButton: document.createElement("button"),
    };
    renderTurn(ui, live({}));
    expect(ui.root.dataset.turn).toBe("you");
    expect(ui.turnText.textContent).toContain("Đến lượt bạn");
    expect(ui.hintButton.hidden).toBe(false);
    renderTurn(ui, live({ phase: "speaking" }));
    expect(ui.turnBar.dataset.turn).toBe("emma-speaking");
    expect(ui.hintButton.hidden).toBe(true);
  });
});

describe("head cue", () => {
  it("shows over her head only with the chat open", () => {
    const ui = { headCue: document.createElement("div"), cueText: document.createElement("span") };
    renderHeadCue(ui, live({ phase: "thinking" }), true);
    expect(ui.headCue.hidden).toBe(false);
    expect(ui.headCue.dataset.turn).toBe("emma-thinking");
    expect(ui.cueText.textContent).toBe("Đang nghĩ");
    renderHeadCue(ui, live({ phase: "thinking" }), false); // chat closed: no text on screen
    expect(ui.headCue.hidden).toBe(true);
    renderHeadCue(ui, initialState, true); // no lesson: nothing to show
    expect(ui.headCue.hidden).toBe(true);
  });
});
