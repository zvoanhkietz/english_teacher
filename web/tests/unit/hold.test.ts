import { describe, expect, it } from "vitest";
import { encodeBinary, parseSpeechAudio } from "../../src/protocol";
import { initialState, reduce, type UiState } from "../../src/state/store";
import { HOLD_MAX_MS, HoldControl, holdView, renderHold } from "../../src/ui/hold";
import { turnInfo } from "../../src/ui/turn-bar";

const onTurn: UiState = {
  ...initialState,
  connection: "connected",
  lessonActive: true,
  phase: "listening",
};

describe("asking Emma to wait", () => {
  it("is offered on the learner's turn only, never in an exam", () => {
    expect(holdView(onTurn, false)).toEqual({ shown: true, pressed: false, label: "Đợi đã" });
    expect(holdView({ ...onTurn, phase: "speaking" }, false).shown).toBe(false);
    expect(holdView({ ...onTurn, lessonActive: false }, false).shown).toBe(false);
    expect(holdView(onTurn, true).shown).toBe(false);
    const held = holdView({ ...onTurn, holding: true }, false);
    expect(held).toMatchObject({ pressed: true, label: "Emma đang chờ · Tiếp tục" });
  });

  it("renders as a toggle button", () => {
    const button = document.createElement("button");
    button.append(document.createElement("span"));
    renderHold(button, holdView({ ...onTurn, holding: true }, false));
    expect([button.hidden, button.getAttribute("aria-pressed")]).toEqual([false, "true"]);
    expect(button.textContent).toBe("Emma đang chờ · Tiếp tục");
    renderHold(button, holdView(onTurn, true));
    expect(button.hidden && button.disabled).toBe(true);
  });

  it("ends when the learner speaks again or Emma takes her turn", () => {
    const held = reduce(onTurn, { type: "hold", on: true });
    expect(held.holding).toBe(true);
    expect(turnInfo(held).text).toContain("Emma đang chờ");
    expect(reduce(held, { type: "learnerSpeaking", value: true }).holding).toBe(false);
    const thinking = reduce(held, {
      type: "server",
      msg: { type: "state", state: "thinking" },
    });
    expect(thinking.holding).toBe(false);
    expect(reduce(held, { type: "lesson", active: false }).holding).toBe(false);
  });

  it("tells the server, and lets go by itself after a while", () => {
    let state: UiState = onTurn;
    const sent: boolean[] = [];
    let fire: (() => void) | null = null;
    let waited = 0;
    const control = new HoldControl({
      state: () => state,
      setHolding: (on) => {
        state = reduce(state, { type: "hold", on });
      },
      send: (on) => sent.push(on),
      setTimer: (fn, ms) => {
        fire = fn;
        waited = ms;
        return 1;
      },
      clearTimer: () => {
        fire = null;
      },
    });
    control.toggle();
    expect([state.holding, sent, waited]).toEqual([true, [true], HOLD_MAX_MS]);
    (fire as unknown as () => void)();
    expect([state.holding, sent]).toEqual([false, [true, false]]);
    control.toggle();
    control.toggle(); // pressed again: released, and the automatic release is cancelled
    expect([state.holding, sent, fire]).toEqual([false, [true, false, true, false], null]);
  });
});

describe("a listening cue", () => {
  it("is marked apart from her turns", () => {
    const frame = encodeBinary(
      {
        type: "speech.audio",
        turnId: 3,
        segmentId: 9999,
        seq: 0,
        sampleRate: 24000,
        last: true,
        cue: true,
      },
      new ArrayBuffer(4),
    );
    const audio = parseSpeechAudio(frame);
    expect(audio?.header.cue).toBe(true);
  });
});
