import { describe, expect, it } from "vitest";
import { initialState, type UiState } from "../../src/state/store";
import { renderTurn, turnInfo } from "../../src/ui/turn-bar";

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
    // what Emma waits for is said in words too
    expect(turnInfo(live({ waitingFor: "ready" }))).toMatchObject({ turn: "you", canHint: false });
    expect(turnInfo(live({ waitingFor: "ready" })).text).toContain("sẵn sàng chưa");
    expect(turnInfo(live({ waitingFor: "answer" })).text).toContain("còn đó không");
    expect(turnInfo(live({ waitingFor: "bye", phase: "speaking" })).text).toContain("tạm biệt");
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
