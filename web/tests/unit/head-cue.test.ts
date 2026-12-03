import { describe, expect, it } from "vitest";
import { initialState, reduce, type UiState } from "../../src/state/store";
import { cueView, renderHeadCue } from "../../src/ui/head-cue";
import { buildLayout } from "../../src/ui/layout";

const live = (patch: Partial<UiState>): UiState => ({
  ...initialState,
  connection: "connected",
  lessonActive: true,
  phase: "listening",
  ...patch,
});

describe("the cloud beside Emma's head", () => {
  it("names what she is doing and what the learner can do", () => {
    expect(cueView(initialState)).toBeNull(); // no lesson: no cloud
    expect(cueView(live({ connection: "connecting" }))).toBeNull();
    expect(cueView(live({}))).toMatchObject({ kind: "you", label: "Đến lượt bạn" });
    expect(cueView(live({ learnerSpeaking: true }))?.kind).toBe("listening");
    expect(cueView(live({ pending: true }))?.kind).toBe("go-on");
    expect(cueView(live({ holding: true }))?.kind).toBe("holding");
    expect(cueView(live({ phase: "thinking" }))).toMatchObject({ kind: "thinking", hint: "" });
    expect(cueView(live({ phase: "speaking" }))?.kind).toBe("speaking");
  });

  it("says what Emma is waiting for", () => {
    const ready = cueView(live({ waitingFor: "ready" }));
    expect(ready).toMatchObject({ kind: "ready", label: "Sẵn sàng chưa?" });
    expect(ready?.hint).toContain("Yes");
    expect(cueView(live({ waitingFor: "answer" }))?.kind).toBe("still-there");
    // while she is still asking, the cloud shows her speaking; the question comes after
    expect(cueView(live({ waitingFor: "ready", phase: "speaking" }))?.kind).toBe("speaking");
    // their voice is the answer: the cloud shows she hears it
    expect(cueView(live({ waitingFor: "ready", learnerSpeaking: true }))?.kind).toBe("listening");
    // her goodbye is shown from its first word to the end of the lesson
    expect(cueView(live({ waitingFor: "bye", phase: "speaking" }))?.kind).toBe("bye");
    expect(cueView(live({ waitingFor: "bye", phase: "thinking" }))?.kind).toBe("bye");
  });

  it("is drawn with a picture, a label and a hint, with the chat open or closed", () => {
    const layout = buildLayout();
    renderHeadCue(layout, initialState);
    expect(layout.headCue.hidden).toBe(true);

    renderHeadCue(layout, live({ phase: "thinking" }));
    expect(layout.headCue.hidden).toBe(false);
    expect(layout.headCue.dataset.cue).toBe("thinking");
    expect(layout.cueText.textContent).toBe("Đang nghĩ…");
    expect(layout.cueIcon.querySelectorAll("i")).toHaveLength(3); // the three moving dots
    expect(layout.cueHint.hidden).toBe(true);

    renderHeadCue(layout, live({ waitingFor: "ready" }));
    expect(layout.headCue.dataset.cue).toBe("ready");
    expect(layout.cueIcon.querySelector("svg")).not.toBeNull();
    expect(layout.cueIcon.querySelectorAll("i")).toHaveLength(0);
    expect([layout.cueHint.hidden, layout.cueHint.textContent]).toEqual([
      false,
      "Nói “Yes” để bắt đầu",
    ]);

    const drawn = layout.cueIcon.firstChild;
    renderHeadCue(layout, live({ waitingFor: "ready" })); // nothing changed: nothing redrawn
    expect(layout.cueIcon.firstChild).toBe(drawn);
  });

  it("follows the server's word on what she waits for, and forgets it when the lesson ends", () => {
    const wait = (what: string | null) =>
      ({ type: "server", msg: { type: "lesson.wait", what } }) as const;
    let state = reduce(live({}), wait("ready") as never);
    expect(state.waitingFor).toBe("ready");
    state = reduce(state, wait(null) as never);
    expect(state.waitingFor).toBeNull();
    state = reduce(reduce(state, wait("bye") as never), { type: "lesson", active: false });
    expect(state.waitingFor).toBeNull();
  });
});
