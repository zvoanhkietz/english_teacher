import { describe, expect, it } from "vitest";
import {
  BEAT_START,
  beatParams,
  beatStep,
  fitModel,
  holdBlend,
  LISTEN_FREE_PARAMS,
  mouthEnvelope,
  talking,
  talkSway,
} from "../../src/avatar/live2d-motion";

const run = (rmsSeq: number[], dt = 1 / 60) => {
  let open = 0;
  return rmsSeq.map((rms) => {
    open = mouthEnvelope(open, rms, dt);
    return open;
  });
};

describe("loudness lip-sync", () => {
  it("stays closed for silence and room noise", () => {
    expect(Math.max(...run(Array(60).fill(0.005)))).toBeLessThan(0.01);
  });

  it("opens within a syllable and follows loudness", () => {
    const loud = run(Array(6).fill(0.12)); // 100 ms of normal speech
    expect(loud.at(-1)).toBeGreaterThan(0.6);
    const soft = run(Array(30).fill(0.03));
    expect(soft.at(-1)).toBeLessThan(loud.at(-1) ?? 1);
  });

  it("closes slower than it opens (natural release)", () => {
    const up = run([...Array(30).fill(0.15)]);
    let open = up.at(-1) ?? 0;
    const afterOpen5 = run(Array(5).fill(0.15)).at(-1) ?? 0;
    for (let i = 0; i < 5; i++) open = mouthEnvelope(open, 0, 1 / 60);
    expect(open).toBeGreaterThan(0.3); // still partly open after 80 ms of silence
    expect(afterOpen5).toBeGreaterThan(0.5); // but it opened fast
  });

  it("never exceeds the Cubism range", () => {
    expect(Math.max(...run(Array(60).fill(1)))).toBeLessThanOrEqual(1);
  });
});

describe("listening and motion", () => {
  it("only blinking and breathing stay free while listening", () => {
    expect([...LISTEN_FREE_PARAMS].sort()).toEqual([
      "ParamBreath",
      "ParamEyeLOpen",
      "ParamEyeROpen",
    ]);
  });

  it("settles into the held pose quickly and releases gently", () => {
    let h = 0;
    for (let i = 0; i < 30; i++) h = holdBlend(h, true, 1 / 60); // 0.5 s
    expect(h).toBeGreaterThan(0.9);
    let r = 1;
    for (let i = 0; i < 12; i++) r = holdBlend(r, false, 1 / 60); // 0.2 s
    expect(r).toBeGreaterThan(0.4);
  });

  it("sways only a little, only while talking", () => {
    const still = talkSway(1.3, 0);
    expect(Math.abs(still.x) + Math.abs(still.y)).toBe(0);
    const s = talkSway(0.9, 0.3);
    expect(Math.abs(s.x)).toBeLessThanOrEqual(2);
  });

  it("fits the model to the view height", () => {
    const fit = fitModel({ width: 800, height: 600 }, 3000, { fill: 1.9, top: 0.03 });
    expect(fit.scale).toBeCloseTo((600 * 1.9) / 3000);
    expect(fit.x).toBe(400);
    expect(fitModel({ width: 800, height: 600 }, 3000, { fill: 1, top: 0, x: 0.1 }).x).toBe(480);
    // a phone held upright: framed smaller, so both her hands show above the call's buttons
    const framing = { fill: 3.6, top: -0.05, portrait: { fill: 2.7, top: 0.03 } };
    const phone = fitModel({ width: 390, height: 700 }, 3000, framing);
    expect(phone.scale).toBeCloseTo((700 * 2.7) / 3000);
    expect(phone.y).toBeCloseTo(700 * 0.03);
    const desk = fitModel({ width: 800, height: 600 }, 3000, framing);
    expect(desk.scale).toBeCloseTo((600 * 3.6) / 3000); // landscape: as before
    expect(fitModel({ width: 500, height: 560 }, 3000, framing).scale).toBeCloseTo(
      (560 * 3.6) / 3000,
    );
  });
});

describe("hands", () => {
  it("lifts her free hand on stressed words, drops it in pauses, turns per phrase", () => {
    let s = BEAT_START;
    for (let i = 0; i < 30; i++) s = beatStep(s, 0.12, 1 / 60); // half a second of speech
    expect(s.lift).toBeGreaterThan(0.3);
    expect(beatParams(s).ParamArmLA02).toBeGreaterThan(2.5); // the forearm leads the beat
    expect(beatParams(s).ParamArmLA02).toBeGreaterThan(beatParams(s).ParamArmLA01 ?? 0);
    expect(s.since).toBeCloseTo(0.5, 1);
    for (let i = 0; i < 60; i++) s = beatStep(s, 0, 1 / 60); // a pause
    expect(s.lift).toBeLessThan(0.15);
    s = beatStep(s, 0.12, 1 / 60); // next phrase: the other hand
    expect(s.side).toBe(1);
    expect(s.since).toBe(0);
    // the wand hand never beats: bending that elbow swings the wand out sideways
    expect(beatParams(s).ParamArmRA01).toBeUndefined();
    expect(beatParams(s).ParamArmRA02).toBeUndefined();
  });

  it("she is still talking through a short pause, not through a long one", () => {
    expect(talking(BEAT_START, 0)).toBe(false);
    let s = BEAT_START;
    for (let i = 0; i < 30; i++) s = beatStep(s, 0.12, 1 / 60);
    expect(talking(s, 0.12)).toBe(true);
    for (let i = 0; i < 24; i++) s = beatStep(s, 0, 1 / 60); // 0.4 s: between two phrases
    expect(talking(s, 0)).toBe(true);
    for (let i = 0; i < 90; i++) s = beatStep(s, 0, 1 / 60); // she has stopped
    expect(talking(s, 0)).toBe(false);
  });
});
