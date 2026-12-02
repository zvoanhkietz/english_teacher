import { describe, expect, it } from "vitest";
import { FrameRate, FULL_RATE, IDLE_FPS, SPEAKING_TAIL_S } from "../../src/avatar/frame-rate";

describe("FrameRate", () => {
  it("draws her calmly while she says nothing", () => {
    const rate = new FrameRate();
    expect(rate.step(0, 0.033)).toBe(IDLE_FPS);
    expect(rate.step(0.002, 0.033)).toBe(IDLE_FPS); // a breath is not speech
  });

  it("draws at the screen's full rate as soon as she speaks", () => {
    const rate = new FrameRate();
    expect(rate.step(0.2, 0.033)).toBe(FULL_RATE);
  });

  it("stays at full rate through the pauses between her words, then calms down", () => {
    const rate = new FrameRate();
    rate.step(0.2, 0.033);
    expect(rate.step(0, SPEAKING_TAIL_S / 2)).toBe(FULL_RATE);
    expect(rate.step(0, SPEAKING_TAIL_S)).toBe(IDLE_FPS);
    expect(rate.step(0.2, 0.033)).toBe(FULL_RATE); // and back at her next word
  });
});
