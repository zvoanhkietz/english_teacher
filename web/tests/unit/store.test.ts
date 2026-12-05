import { describe, expect, it, vi } from "vitest";
import { MAX_CAPTIONS, MAX_CORRECTIONS } from "../../src/config";
import type { ServerJson } from "../../src/protocol";
import { initialState, median, reduce, Store, type UiState } from "../../src/state/store";

const server = (state: UiState, msg: ServerJson) => reduce(state, { type: "server", msg });

describe("store reducer", () => {
  it("merges teacher segments of one turn and language into one caption", () => {
    let s = initialState;
    s = server(s, { type: "speech.segment", turnId: 1, segmentId: 0, lang: "en", text: "Hi." });
    s = server(s, { type: "speech.segment", turnId: 1, segmentId: 1, lang: "en", text: "Ok?" });
    s = server(s, { type: "speech.segment", turnId: 1, segmentId: 2, lang: "vi", text: "Chào." });
    expect(s.captions.map((c) => c.text)).toEqual(["Hi. Ok?", "Chào."]);
    expect(initialState.captions).toEqual([]); // not mutated
  });

  it("keeps one English and one Vietnamese bubble per teacher turn, in that order", () => {
    let s = initialState;
    const seg = (segmentId: number, lang: "en" | "vi", text: string) =>
      ({ type: "speech.segment", turnId: 2, segmentId, lang, text }) as const;
    s = server(s, seg(0, "en", "Say it like this."));
    s = server(s, seg(1, "vi", "Câu này dùng thì hoàn thành."));
    s = server(s, seg(2, "en", "Great."));
    s = server(s, seg(3, "vi", "Bạn đọc lại vài lần nhé."));
    expect(s.captions.map((c) => [c.lang, c.text])).toEqual([
      ["en", "Say it like this. Great."],
      ["vi", "Câu này dùng thì hoàn thành. Bạn đọc lại vài lần nhé."],
    ]);
    s = server(s, { type: "speech.segment", turnId: 3, segmentId: 0, lang: "en", text: "Next?" });
    expect(s.captions).toHaveLength(3);
  });

  it("shows help in Vietnamese first when she says it first, then the English line", () => {
    // a learner who asked for Vietnamese gets it before any English (server: llm/prompts.py)
    let s = initialState;
    const seg = (segmentId: number, lang: "en" | "vi", text: string, ask = false) =>
      ({ type: "speech.segment", turnId: 5, segmentId, lang, text, ask }) as const;
    s = server(s, seg(0, "vi", '"Cổ" tiếng Anh là "neck".'));
    s = server(s, seg(1, "vi", "Bạn nói theo mình nhé."));
    s = server(s, seg(2, "en", "Say: It has a long neck.", true));
    expect(s.captions.map((c) => [c.lang, c.text, c.ask])).toEqual([
      ["vi", '"Cổ" tiếng Anh là "neck". Bạn nói theo mình nhé.', undefined],
      ["en", "Say: It has a long neck.", "Say: It has a long neck."],
    ]);
  });

  it("remembers the turn's main request so the bubble can highlight it", () => {
    let s = initialState;
    s = server(s, { type: "speech.segment", turnId: 4, segmentId: 0, lang: "en", text: "Oh no." });
    expect(s.captions[0]?.ask).toBeUndefined();
    s = server(s, {
      type: "speech.segment",
      turnId: 4,
      segmentId: 1,
      lang: "en",
      text: "Where did he go?",
      ask: true,
    });
    expect(s.captions[0]).toMatchObject({
      text: "Oh no. Where did he go?",
      ask: "Where did he go?",
    });
  });

  it("adds learner captions and clears pending", () => {
    let s = server(initialState, { type: "turn.pending" });
    expect(s.pending).toBe(true);
    s = server(s, {
      type: "stt.result",
      utteranceId: "a",
      text: "hello",
      language: "en",
      words: [],
    });
    expect(s.pending).toBe(false);
    expect(s.captions[0]).toMatchObject({ who: "learner", text: "hello" });
  });

  it("keeps captions and corrections bounded, newest correction first", () => {
    let s = initialState;
    for (let i = 0; i < MAX_CAPTIONS + 5; i++) {
      s = server(s, {
        type: "stt.result",
        utteranceId: `${i}`,
        text: `${i}`,
        language: "en",
        words: [],
      });
    }
    expect(s.captions).toHaveLength(MAX_CAPTIONS);
    for (let i = 0; i < MAX_CORRECTIONS + 3; i++) {
      s = server(s, { type: "correction", kind: "grammar", said: `${i}`, better: "b", whyVi: "" });
    }
    expect(s.corrections).toHaveLength(MAX_CORRECTIONS);
    expect(s.corrections[0]?.said).toBe(`${MAX_CORRECTIONS + 2}`);
  });

  it("tracks level, metrics, errors and phase", () => {
    let s = server(initialState, { type: "level", cefr: "B1", confidence: 0.7 });
    s = server(s, { type: "metrics", turnId: 1, e2eMs: 1200 });
    s = server(s, { type: "metrics", turnId: 2, e2eMs: null });
    s = server(s, { type: "error", code: "llm_auth", messageVi: "hết hạn", recoverable: false });
    s = server(s, { type: "state", state: "thinking" });
    expect(s.level).toEqual({ cefr: "B1", confidence: 0.7 });
    expect(s.e2eHistory).toEqual([1200]);
    expect(s.error?.code).toBe("llm_auth");
    expect(s.phase).toBe("thinking");
    expect(
      server(s, { type: "ready", models: {}, lessonGoal: null, opus: false, early: false }),
    ).toBe(s);
  });

  it("a dropped lesson is picked up again, or ends, as the server says", () => {
    let s = reduce(initialState, { type: "connection", value: "connected" });
    s = reduce(s, { type: "lesson", active: true });
    s = reduce(s, { type: "connection", value: "connecting" });
    expect(s.lessonInterrupted).toBe(true);
    s = reduce(s, { type: "connection", value: "connected" });
    expect(s.lessonInterrupted).toBe(true); // connected again, but not yet back in the lesson
    s = server(s, { type: "lesson.resumed", ok: true, awayS: 12 });
    expect(s).toMatchObject({ lessonActive: true, lessonInterrupted: false });
    const idle = reduce(initialState, { type: "connection", value: "disconnected" });
    expect(idle.lessonInterrupted).toBe(false); // nothing to come back to
  });

  it("handles local actions", () => {
    let s = reduce(initialState, { type: "connection", value: "connected" });
    s = reduce(s, { type: "lesson", active: true });
    expect(s.lessonActive).toBe(true);
    s = reduce(s, { type: "connection", value: "disconnected" });
    // a drop does not end the lesson: it waits on the server for this device to come back
    expect(s).toMatchObject({ lessonActive: true, lessonInterrupted: true });
    s = reduce(s, { type: "lesson", active: false });
    expect(s).toMatchObject({ lessonActive: false, lessonInterrupted: false });
    s = reduce(s, { type: "headphones", value: true });
    s = reduce(s, { type: "toggleMetrics" });
    s = reduce(s, { type: "localError", code: "x", message: "m" });
    expect(s).toMatchObject({ headphones: true, showMetrics: true, error: { code: "x" } });
    expect(reduce(s, { type: "clearError" }).error).toBeNull();
    expect(reduce(s, { type: "lesson", active: false }).lessonActive).toBe(false);
  });

  it("computes median", () => {
    expect(median([])).toBeNull();
    expect(median([3, 1, 2])).toBe(2);
    expect(median([4, 1, 2, 3])).toBe(2.5);
  });
});

describe("Store", () => {
  it("notifies only on change and can unsubscribe", () => {
    const store = new Store();
    const fn = vi.fn();
    const off = store.subscribe(fn);
    store.dispatch({ type: "clearError" }); // no change
    store.dispatch({ type: "headphones", value: true });
    off();
    store.dispatch({ type: "headphones", value: false });
    expect(fn).toHaveBeenCalledTimes(1);
    expect(store.current.headphones).toBe(false);
  });
});
