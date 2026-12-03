import { describe, expect, it } from "vitest";
import {
  FrameMeter,
  FrameRate,
  IDLE_FPS,
  SPEAKING_FPS,
  SPEAKING_TAIL_S,
} from "../../src/avatar/frame-rate";

describe("FrameRate", () => {
  it("draws her calmly while she says nothing", () => {
    const rate = new FrameRate();
    expect(rate.step(0, 0.033)).toBe(IDLE_FPS);
    expect(rate.step(0.002, 0.033)).toBe(IDLE_FPS); // a breath is not speech
  });

  it("draws a little faster as soon as she speaks, never at the screen's full rate", () => {
    const rate = new FrameRate();
    expect(rate.step(0.2, 0.033)).toBe(SPEAKING_FPS);
    expect(SPEAKING_FPS).toBeGreaterThan(0); // 0 would mean "as fast as the screen": 120 on a Mac
    expect(SPEAKING_FPS).toBeLessThanOrEqual(30);
    expect(IDLE_FPS).toBeLessThan(SPEAKING_FPS);
  });

  it("stays faster through the pauses between her words, then calms down", () => {
    const rate = new FrameRate();
    rate.step(0.2, 0.033);
    expect(rate.step(0, SPEAKING_TAIL_S / 2)).toBe(SPEAKING_FPS);
    expect(rate.step(0, SPEAKING_TAIL_S)).toBe(IDLE_FPS);
    expect(rate.step(0.2, 0.033)).toBe(SPEAKING_FPS); // and back at her next word
  });
});

describe("FrameMeter", () => {
  it("counts the frames really drawn since the last look", () => {
    const meter = new FrameMeter();
    expect(meter.take()).toBe(0);
    for (let i = 0; i < 40; i += 1) meter.frame(50); // 40 frames in 2 s
    expect(meter.take()).toBe(20);
    expect(meter.take()).toBe(0); // starts over
  });
});
