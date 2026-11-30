import { describe, expect, it } from "vitest";
import {
  chase,
  chaseAll,
  chaseRate,
  EMPHASIS_START,
  type EmphasisState,
  emphasisParams,
  emphasisStep,
  glance,
  LISTEN_POSE,
  listenNod,
  listenNodPose,
  mixLayers,
  softLimit,
  THINK_POSE,
  talkPosture,
  varied,
} from "../../src/avatar/live2d-posture";

const DT = 1 / 60;

describe("easing", () => {
  it("moves toward the target without overshooting", () => {
    let v = 0;
    const seen: number[] = [];
    for (let i = 0; i < 120; i++) {
      v = chase(v, 10, 3.5, DT);
      seen.push(v);
    }
    expect(seen[0]).toBeLessThan(1); // no snap
    expect(seen[29]).toBeGreaterThan(7); // most of the way in half a second
    expect(Math.max(...seen)).toBeLessThanOrEqual(10);
  });

  it("the eyes dart, the face is quick, the head and body are heavy", () => {
    expect(chaseRate("ParamEyeBallX")).toBeGreaterThan(chaseRate("ParamBrowLY"));
    expect(chaseRate("ParamBrowLY")).toBeGreaterThan(chaseRate("ParamAngleZ"));
    expect(chaseRate("ParamBodyAngleX")).toBe(chaseRate("ParamAngleX"));
  });

  it("eases every parameter, and lets go of one that is no longer wanted", () => {
    let layer = chaseAll({}, { ParamAngleZ: 6, ParamBrowLY: 0.4 }, DT);
    expect(layer.ParamAngleZ).toBeGreaterThan(0);
    expect(layer.ParamAngleZ).toBeLessThan(1);
    for (let i = 0; i < 180; i++) layer = chaseAll(layer, { ParamAngleZ: 6 }, DT);
    expect(layer.ParamAngleZ).toBeCloseTo(6, 1);
    expect(layer.ParamBrowLY).toBeUndefined(); // faded out and dropped
  });

  it("adds weighted layers", () => {
    expect(
      mixLayers([
        [{ ParamAngleX: 2, ParamAngleY: 1 }, 1],
        [{ ParamAngleX: 4 }, 0.5],
        [{ ParamAngleZ: 9 }, 0],
      ]),
    ).toEqual({ ParamAngleX: 4, ParamAngleY: 1 });
  });

  it("layers that pile up on the head are bent toward a limit, small ones pass", () => {
    const small = softLimit({ ParamAngleZ: 3, ParamBodyAngleX: 1, ParamBrowLY: 0.9 });
    expect(small.ParamAngleZ).toBeCloseTo(3, 0);
    expect(small.ParamBodyAngleX).toBeCloseTo(1, 1);
    expect(small.ParamBrowLY).toBe(0.9); // only angles are limited
    const piled = softLimit({ ParamAngleZ: -25, ParamBodyAngleY: 14, ParamArmLA01: 26 });
    expect(piled.ParamAngleZ).toBeGreaterThan(-12);
    expect(piled.ParamAngleZ).toBeLessThan(-10);
    expect(piled.ParamBodyAngleY).toBeLessThan(6);
    expect(piled.ParamArmLA01).toBe(26);
    // more always shows as more: the order of two poses is kept
    expect(softLimit({ ParamAngleZ: 9 }).ParamAngleZ ?? 0).toBeGreaterThan(
      softLimit({ ParamAngleZ: 6 }).ParamAngleZ ?? 0,
    );
  });

  it("variety is repeatable and spread out", () => {
    expect(varied(3, 1)).toBe(varied(3, 1));
    const values = Array.from({ length: 50 }, (_, n) => varied(n, 1));
    expect(Math.min(...values)).toBeGreaterThanOrEqual(0);
    expect(Math.max(...values)).toBeLessThan(1);
    expect(Math.max(...values) - Math.min(...values)).toBeGreaterThan(0.7);
  });
});

describe("posture while she talks", () => {
  it("turns toward the hand that is moving, the head leading the body", () => {
    const right = talkPosture(4, 0, 1);
    const left = talkPosture(4, 1, 1);
    expect(right.ParamBodyAngleX).toBeGreaterThan(0);
    expect(left.ParamBodyAngleX).toBeLessThan(0);
    expect(Math.abs(right.ParamAngleX ?? 0)).toBeGreaterThan(Math.abs(right.ParamBodyAngleX ?? 0));
  });

  it("changes with every phrase and stays calm", () => {
    const stances = Array.from({ length: 30 }, (_, n) => talkPosture(n, 0, 1));
    const turns = new Set(stances.map((s) => (s.ParamBodyAngleX ?? 0).toFixed(2)));
    expect(turns.size).toBeGreaterThan(20);
    for (const s of stances) {
      expect(Math.abs(s.ParamBodyAngleX ?? 0)).toBeLessThanOrEqual(5.5);
      expect(Math.abs(s.ParamAngleX ?? 0)).toBeLessThanOrEqual(9);
      expect(Math.abs(s.ParamAngleZ ?? 0)).toBeLessThanOrEqual(3);
    }
  });

  it("returns to the centre when she is not talking", () => {
    expect(talkPosture(4, 0, 0)).toEqual({});
    const half = talkPosture(4, 0, 0.5);
    expect(half.ParamBodyAngleX).toBeCloseTo((talkPosture(4, 0, 1).ParamBodyAngleX ?? 0) / 2);
  });

  it("her eyes leave the learner for a moment as some phrases begin", () => {
    expect(glance(2, 0.1).ParamEyeBallX).toBeDefined();
    expect(glance(2, 0.6)).toEqual({}); // back to the learner
    expect(glance(0, 0.1)).toEqual({});
    expect(glance(1, 0.1)).toEqual({});
    expect(Math.abs(glance(5, 0.1).ParamEyeBallX ?? 0)).toBeLessThanOrEqual(0.3);
  });
});

describe("stress in her voice", () => {
  const speak = (rmsSeq: readonly number[]): EmphasisState[] => {
    let s = EMPHASIS_START;
    return rmsSeq.map((rms) => {
      s = emphasisStep(s, rms, DT);
      return s;
    });
  };
  const repeat = (rms: number, frames: number): number[] =>
    Array.from({ length: frames }, () => rms);

  it("a stressed word gets a small nod and a flash of the brows", () => {
    const states = speak([...repeat(0.05, 60), ...repeat(0.16, 12), ...repeat(0.05, 60)]);
    const peak = Math.max(...states.map((s) => s.level));
    expect(peak).toBeGreaterThan(0.6);
    const top = states.find((s) => s.level === peak) ?? EMPHASIS_START;
    expect(emphasisParams(top).ParamAngleY).toBeLessThan(-2);
    expect(emphasisParams(top).ParamBrowLY).toBeGreaterThan(0.1);
    expect(states.at(-1)?.level).toBeLessThan(0.05); // and back up
  });

  it("steady speech and silence do not nod", () => {
    const steady = speak(repeat(0.1, 240)).slice(90); // after the first word
    expect(Math.max(...steady.map((s) => s.level))).toBeLessThan(0.05);
    expect(Math.max(...speak(repeat(0, 120)).map((s) => s.level))).toBe(0);
    expect(Math.max(...speak(repeat(0.04, 120)).map((s) => s.level))).toBe(0); // too soft
  });

  it("does not nod on every syllable", () => {
    const syllables = Array.from({ length: 300 }, (_, i) => (i % 12 < 6 ? 0.18 : 0.02));
    const states = speak(syllables);
    const starts = states.filter((s, i) => s.pulse > (states[i - 1]?.pulse ?? 0)).length;
    expect(starts).toBeGreaterThanOrEqual(2);
    expect(starts).toBeLessThanOrEqual(5); // 5 s of speech
  });
});

describe("listening and thinking", () => {
  it("listens with a tilted head, leaning in", () => {
    expect(Math.abs(LISTEN_POSE.ParamAngleZ ?? 0)).toBeGreaterThan(2);
    expect(LISTEN_POSE.ParamBodyAngleY).toBeGreaterThan(0);
    expect(LISTEN_POSE.ParamAngleY).toBeUndefined(); // the nod is its own, quicker layer
    expect(listenNodPose(0.5).ParamAngleY).toBeCloseTo(0); // no nod yet
    const deepest = Math.min(
      ...Array.from({ length: 600 }, (_, i) => listenNodPose(i / 60).ParamAngleY ?? 0),
    );
    expect(deepest).toBeLessThan(-4);
  });

  it("nods now and then, not all the time", () => {
    const samples = Array.from({ length: 20 * 60 }, (_, i) => listenNod(i / 60));
    const nodding = samples.filter((v) => v > 0.05).length / samples.length;
    expect(nodding).toBeGreaterThan(0.05);
    expect(nodding).toBeLessThan(0.35);
    expect(Math.max(...samples)).toBeGreaterThan(0.9);
    expect(Math.min(...samples)).toBeGreaterThanOrEqual(0);
    const starts = samples.filter((v, i) => v > 0.05 && (samples[i - 1] ?? 0) <= 0.05).length;
    expect(starts).toBeGreaterThanOrEqual(4); // in 20 s
    expect(starts).toBeLessThanOrEqual(12);
    expect(listenNod(0.3)).toBe(0); // not the instant the learner starts
  });

  it("a nod is smooth", () => {
    const samples = Array.from({ length: 20 * 60 }, (_, i) => listenNod(i / 60));
    const steps = samples.slice(1).map((v, i) => Math.abs(v - (samples[i] ?? 0)));
    expect(Math.max(...steps)).toBeLessThan(0.25);
  });

  it("thinks with her eyes up and away", () => {
    expect(Math.abs(THINK_POSE.ParamEyeBallX ?? 0)).toBeGreaterThan(0.3);
    expect(THINK_POSE.ParamEyeBallY).toBeGreaterThan(0.3);
    expect(Math.abs(THINK_POSE.ParamAngleZ ?? 0)).toBeGreaterThan(3);
  });
});
