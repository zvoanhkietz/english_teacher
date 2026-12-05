import { describe, expect, it } from "vitest";
import { MAX_HOLD_S, PREBUFFER_S, Playout, START_AHEAD_S } from "../../src/audio/playout";

describe("Playout: a small buffer before a streamed voice, fades instead of clicks", () => {
  it("plays a whole sentence in one piece at once", () => {
    const p = new Playout<string>();
    const plan = p.offer("en", 5.4, true, 10);
    expect(plan.play.map((x) => [x.item, x.startAt])).toEqual([["en", 10 + START_AHEAD_S]]);
    expect(plan.holdFor).toBeNull();
  });

  it("holds the first small pieces until it has enough, then plays them back to back", () => {
    const p = new Playout<string>();
    const first = p.offer("a", 0.12, false, 10);
    expect(first.play).toEqual([]);
    expect(first.holdFor).toBeCloseTo(MAX_HOLD_S);
    const second = p.offer("b", 0.15, false, 10.06);
    expect(second.play).toEqual([]);
    const third = p.offer("c", 0.3, false, 10.18); // 0.57 s held >= PREBUFFER_S
    expect(third.play.map((x) => x.item)).toEqual(["a", "b", "c"]);
    const starts = third.play.map((x) => x.startAt);
    expect(starts[0]).toBeCloseTo(10.18 + START_AHEAD_S);
    expect(starts[1]).toBeCloseTo((starts[0] ?? 0) + 0.12);
    expect(third.play.slice(1).every((x) => x.joinsPrevious)).toBe(true);
    expect(third.play.some((x) => x.fadeIn)).toBe(false); // a start, not a restart
    // the next piece comes while it plays: straight after, joined
    const next = p.offer("d", 0.3, false, 10.4);
    expect(next.play[0]?.startAt).toBeCloseTo(10.2 + 0.57);
    expect(next.play[0]?.joinsPrevious).toBe(true);
  });

  it("plays what it holds when the hold time is over, or when the segment ends", () => {
    const p = new Playout<string>();
    p.offer("a", 0.1, false, 0);
    expect(p.flush(MAX_HOLD_S).play.map((x) => x.item)).toEqual(["a"]);
    const q = new Playout<string>();
    q.offer("a", 0.1, false, 0);
    expect(q.offer("end", 0.05, true, 0.05).play.map((x) => x.item)).toEqual(["a", "end"]);
  });

  it("counts a piece that came after the voice ran dry, and fades it in", () => {
    const p = new Playout<string>();
    p.offer("a", 0.6, false, 0); // plays 0.02 .. 0.62
    const late = p.offer("b", 0.6, false, 1.0); // nothing left to play since 0.62
    expect(late.play.map((x) => x.item)).toEqual(["b"]);
    expect(late.play[0]?.fadeIn).toBe(true);
    expect(late.play[0]?.joinsPrevious).toBe(false);
    const dry = p.takeDry();
    expect(dry.count).toBe(1);
    expect(dry.ms).toBeGreaterThan(390);
    expect(p.takeDry()).toEqual({ count: 0, ms: 0 });
  });

  it("does not count the pause between two sentences as running dry", () => {
    const p = new Playout<string>();
    p.offer("one", 0.6, true, 0);
    p.offer("closing empty", 0, true, 0.1);
    const next = p.offer("two", 0.6, true, 2.0);
    expect(next.play[0]?.fadeIn).toBe(false);
    expect(p.takeDry().count).toBe(0);
  });

  it("an empty last piece after the audio ends is not a dry spell", () => {
    const p = new Playout<string>();
    p.offer("a", 0.6, false, 0);
    p.offer("", 0, true, 2.0);
    expect(p.takeDry().count).toBe(0);
  });

  it("forgets everything held on reset (barge-in)", () => {
    const p = new Playout<string>();
    p.offer("a", 0.1, false, 0);
    p.reset();
    expect(p.flush(1).play).toEqual([]);
    expect(PREBUFFER_S).toBeGreaterThan(0.12);
  });
});
