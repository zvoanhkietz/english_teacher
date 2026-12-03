import { describe, expect, it, vi } from "vitest";
import {
  BLOCKED_AFTER_MS,
  keepAlsoAwake,
  keepAwake,
  madeSpeechContext,
  renewSpeechContext,
  speechContext,
  speechQueued,
  type WakeableAudio,
  wake,
  whenSpeechBlocked,
} from "../../src/audio/unlock";

function fakeAudio(state: string) {
  const ctx = { state, resume: vi.fn(async () => {}) };
  return ctx as WakeableAudio & { resume: ReturnType<typeof vi.fn> };
}

describe("keeping the teacher's audio running", () => {
  it("also wakes the microphone's noise filter, until it is closed", () => {
    const voice = fakeAudio("running");
    const filter = fakeAudio("suspended");
    const stop = keepAwake(document, () => voice);
    const forget = keepAlsoAwake(filter);
    expect(filter.resume).toHaveBeenCalledOnce(); // at once, then with every tap
    document.dispatchEvent(new Event("pointerdown"));
    expect(filter.resume).toHaveBeenCalledTimes(2);
    forget();
    document.dispatchEvent(new Event("pointerdown"));
    expect(filter.resume).toHaveBeenCalledTimes(2);
    stop();
  });

  it("resumes a suspended context, leaves a running or closed one alone", () => {
    const suspended = fakeAudio("suspended");
    wake(suspended);
    expect(suspended.resume).toHaveBeenCalledOnce();
    for (const state of ["running", "closed"]) {
      const ctx = fakeAudio(state);
      wake(ctx);
      expect(ctx.resume).not.toHaveBeenCalled();
    }
    expect(() => wake(null)).not.toThrow();
  });

  it("a refused resume (outside a tap) is not an error: the next tap tries again", async () => {
    const ctx = { state: "suspended", resume: vi.fn(async () => Promise.reject(new Error("no"))) };
    expect(() => wake(ctx)).not.toThrow();
    await Promise.resolve();
  });

  it("every tap or key press wakes it, and so does coming back to the page", () => {
    const ctx = fakeAudio("suspended");
    const stop = keepAwake(document, () => ctx);
    document.dispatchEvent(new Event("pointerdown"));
    document.dispatchEvent(new Event("touchend"));
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "a" }));
    expect(ctx.resume).toHaveBeenCalledTimes(3);
    document.dispatchEvent(new Event("visibilitychange"));
    expect(ctx.resume).toHaveBeenCalledTimes(4);
    stop();
    document.dispatchEvent(new Event("pointerdown"));
    expect(ctx.resume).toHaveBeenCalledTimes(4); // listeners removed
  });

  it("does not resume while the page is hidden", () => {
    const ctx = fakeAudio("suspended");
    const stop = keepAwake(document, () => ctx);
    const hidden = vi.spyOn(document, "hidden", "get").mockReturnValue(true);
    document.dispatchEvent(new Event("visibilitychange"));
    expect(ctx.resume).not.toHaveBeenCalled();
    hidden.mockRestore();
    stop();
  });

  it("tells the learner once when her speech is queued but the audio stays stopped", () => {
    vi.useFakeTimers();
    const told = vi.fn();
    whenSpeechBlocked(told);
    const ctx = { state: "suspended", resume: vi.fn(async () => {}) };
    speechQueued(ctx);
    speechQueued(ctx);
    vi.advanceTimersByTime(BLOCKED_AFTER_MS + 10);
    expect(told).toHaveBeenCalledOnce(); // not once per chunk of speech
    // it runs again (the learner tapped): a later stop is told again
    ctx.state = "running";
    speechQueued(ctx);
    ctx.state = "suspended";
    speechQueued(ctx);
    vi.advanceTimersByTime(BLOCKED_AFTER_MS + 10);
    expect(told).toHaveBeenCalledTimes(2);
    whenSpeechBlocked(null);
    vi.useRealTimers();
  });

  it("says nothing when the audio was only resuming and is running a moment later", () => {
    vi.useFakeTimers();
    const told = vi.fn();
    whenSpeechBlocked(told);
    const ctx = { state: "suspended", resume: vi.fn(async () => {}) };
    speechQueued(ctx);
    ctx.state = "running";
    vi.advanceTimersByTime(BLOCKED_AFTER_MS + 10);
    expect(told).not.toHaveBeenCalled();
    whenSpeechBlocked(null);
    vi.useRealTimers();
  });
});

describe("the teacher's audio context", () => {
  it("is made once, and anew after renewSpeechContext (a new lesson's call mode)", () => {
    const made: { close: ReturnType<typeof vi.fn> }[] = [];
    vi.stubGlobal(
      "AudioContext",
      class {
        close = vi.fn(async () => undefined);
        constructor() {
          made.push(this);
        }
      },
    );
    const first = speechContext();
    expect(speechContext()).toBe(first);
    renewSpeechContext();
    expect(made[0]?.close).toHaveBeenCalledOnce();
    expect(madeSpeechContext()).toBeNull();
    const second = speechContext();
    expect(second).not.toBe(first);
    renewSpeechContext(); // leave none behind for other tests
    vi.unstubAllGlobals();
  });
});
