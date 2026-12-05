import { describe, expect, it, vi } from "vitest";
import {
  FIRST_MIC_CHECK_S,
  healthText,
  MIC_CHECK_S,
  MicMeter,
  type MicReport,
  MicWatch,
} from "../../src/audio/mic-health";

describe("MicMeter", () => {
  it("counts frames and keeps the loudest and the most speech-like one", () => {
    const meter = new MicMeter();
    meter.frame(0.1, 0.002);
    meter.frame(0.9, 0.05);
    meter.frame(0.3, 0.01);
    expect(meter.take()).toEqual({ frames: 3, peak: 0.05, speech: 0.9 });
  });

  it("starts again after each look", () => {
    const meter = new MicMeter();
    meter.frame(0.9, 0.05);
    meter.take();
    expect(meter.take()).toEqual({ frames: 0, peak: 0, speech: 0 });
  });

  it("writes the health as one short line for the journal", () => {
    expect(healthText({ frames: 312, peak: 0.01234, speech: 0.957, audio: "running" })).toBe(
      "frames=312 peak=0.0123 speech=0.96 audio=running",
    );
  });
});

const HEARD: MicReport = { frames: 312, peak: 0.02, speech: 0.9, audio: "running" };
const NOTHING: MicReport = { frames: 0, peak: 0, speech: 0, audio: "suspended" };

function watch(health: MicReport | null, expected = true) {
  const state = { health, expected };
  const report = vi.fn();
  const revive = vi.fn();
  const recovered = vi.fn();
  const missing = vi.fn();
  const w = new MicWatch({
    health: () => state.health,
    expected: () => state.expected,
    report,
    revive,
    recovered,
    missing,
  });
  const seconds = (n: number) => {
    for (let i = 0; i < n; i += 1) w.tick();
  };
  return { w, state, report, revive, recovered, missing, seconds };
}

describe("healthText with the microphone's parts", () => {
  it("adds the noise filter and the microphone itself when they are known", () => {
    expect(
      healthText({
        frames: 312,
        peak: 0,
        speech: 0,
        audio: "running",
        filter: "suspended",
        track: "live",
      }),
    ).toBe("frames=312 peak=0.0000 speech=0.00 audio=running filter=suspended track=live");
  });
});

describe("MicWatch", () => {
  it("reports a lesson with no microphone at all, and asks for one, look after look", () => {
    // 2026-12-05: a microphone stopped mid-lesson; the page then sent nothing for 4 minutes
    const { state, report, missing, seconds } = watch(null);
    seconds(FIRST_MIC_CHECK_S);
    expect(report).toHaveBeenCalledWith("mic.none", "looks=1");
    expect(missing).toHaveBeenLastCalledWith(1);
    seconds(MIC_CHECK_S);
    expect(missing).toHaveBeenLastCalledWith(2);
    state.health = HEARD;
    seconds(MIC_CHECK_S);
    state.health = null;
    seconds(MIC_CHECK_S);
    expect(missing).toHaveBeenLastCalledWith(1); // counting started again
  });

  it("looks soon after the lesson starts, then every few seconds", () => {
    const { report, revive, seconds } = watch(HEARD);
    seconds(FIRST_MIC_CHECK_S - 1);
    expect(report).not.toHaveBeenCalled();
    seconds(1);
    expect(report).toHaveBeenCalledWith("mic", "frames=312 peak=0.0200 speech=0.90 audio=running");
    expect(revive).not.toHaveBeenCalled();
    seconds(MIC_CHECK_S - 1);
    expect(report).toHaveBeenCalledTimes(1);
    seconds(1);
    expect(report).toHaveBeenCalledTimes(2);
  });

  it("gets a microphone that delivers nothing going again", () => {
    const { report, revive, seconds } = watch(NOTHING);
    seconds(FIRST_MIC_CHECK_S);
    expect(report).toHaveBeenCalledWith("mic.dead", "audio=suspended");
    expect(revive).toHaveBeenCalledWith(NOTHING, 1);
  });

  it("counts dead looks in a row, so the learner is told only when it lasts", () => {
    const { state, revive, seconds } = watch(NOTHING);
    seconds(FIRST_MIC_CHECK_S);
    seconds(MIC_CHECK_S);
    expect(revive).toHaveBeenLastCalledWith(NOTHING, 2);
    state.health = HEARD;
    seconds(MIC_CHECK_S);
    state.health = NOTHING;
    seconds(MIC_CHECK_S);
    expect(revive).toHaveBeenLastCalledWith(NOTHING, 1); // counting started again
  });

  it("says when it delivers again", () => {
    const { state, recovered, seconds } = watch(NOTHING);
    seconds(FIRST_MIC_CHECK_S);
    expect(recovered).not.toHaveBeenCalled();
    state.health = HEARD;
    seconds(MIC_CHECK_S);
    expect(recovered).toHaveBeenCalledOnce();
    seconds(MIC_CHECK_S);
    expect(recovered).toHaveBeenCalledOnce(); // said once
  });

  it("a silent room is written down but the microphone is left alone", () => {
    const { report, revive, seconds } = watch({ ...HEARD, peak: 0, speech: 0 });
    seconds(FIRST_MIC_CHECK_S);
    expect(report).toHaveBeenCalledTimes(1);
    expect(revive).not.toHaveBeenCalled();
  });

  it("does not judge a microphone that is paused on purpose (page hidden, disconnected)", () => {
    const { state, report, revive, seconds } = watch(NOTHING, false);
    seconds(MIC_CHECK_S * 2);
    expect(report).not.toHaveBeenCalled();
    expect(revive).not.toHaveBeenCalled();
    state.expected = true; // back: it gets its time before the first look
    seconds(FIRST_MIC_CHECK_S - 1);
    expect(revive).not.toHaveBeenCalled();
  });

  it("tells when a running microphone delivers pure silence, look after look", () => {
    const state = { health: { ...HEARD, peak: 0, speech: 0 } as MicReport | null };
    const silent = vi.fn();
    const w = new MicWatch({
      health: () => state.health,
      expected: () => true,
      report: vi.fn(),
      revive: vi.fn(),
      recovered: vi.fn(),
      silent,
    });
    const seconds = (n: number) => {
      for (let i = 0; i < n; i += 1) w.tick();
    };
    seconds(FIRST_MIC_CHECK_S);
    seconds(MIC_CHECK_S);
    seconds(MIC_CHECK_S);
    expect(silent.mock.calls.map((c) => c[1])).toEqual([1, 2, 3]);
    state.health = { ...HEARD, peak: 0.0004 }; // the faintest sound: it is alive
    seconds(MIC_CHECK_S);
    state.health = { ...HEARD, peak: 0, speech: 0 };
    seconds(MIC_CHECK_S);
    expect(silent.mock.calls.map((c) => c[1])).toEqual([1, 2, 3, 1]); // counted from one again
  });

  it("a microphone that delivers nothing at all is not called silent (it is dead)", () => {
    const silent = vi.fn();
    const w = new MicWatch({
      health: () => NOTHING,
      expected: () => true,
      report: vi.fn(),
      revive: vi.fn(),
      recovered: vi.fn(),
      silent,
    });
    for (let i = 0; i < FIRST_MIC_CHECK_S; i += 1) w.tick();
    expect(silent).not.toHaveBeenCalled();
  });
});
