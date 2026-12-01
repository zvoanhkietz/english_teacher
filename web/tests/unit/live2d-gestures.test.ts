import { describe, expect, it } from "vitest";
import {
  ARM_COOLDOWN_S,
  armDrawings,
  FALL_S,
  GESTURES,
  gestureAllowed,
  gestureFrame,
  gestureLength,
  gestureMotionIndex,
  gestureWeight,
  HEAD_COOLDOWN_S,
  holdFor,
  RISE_S,
  raisedShare,
  varyGesture,
} from "../../src/avatar/live2d-gestures";

const spec = (name: string) => {
  const found = GESTURES[name];
  if (!found) throw new Error(`no gesture ${name}`);
  return found;
};
const at = (name: string, elapsed: number, hold?: number) =>
  gestureFrame(spec(name), elapsed, hold);
/** Sample a parameter over the whole gesture (60 fps). */
const trace = (name: string, param: string, hold?: number): number[] => {
  const length = gestureLength(spec(name), hold ?? spec(name).hold);
  return Array.from(
    { length: Math.ceil(length * 60) + 2 },
    (_, i) => at(name, i / 60, hold)[param] ?? 0,
  );
};

describe("a gesture in time", () => {
  it("rises, holds, then relaxes", () => {
    expect(gestureWeight(-0.1)).toBe(0);
    expect(gestureWeight(0.15)).toBeGreaterThan(0);
    expect(gestureWeight(0.8)).toBe(1);
    expect(gestureWeight(5)).toBe(0);
  });

  it("is nothing before it starts and after it ends", () => {
    expect(at("index", -0.1)).toEqual({});
    expect(at("index", 10)).toEqual({});
  });

  it("is held as long as the words it goes with", () => {
    const short = gestureLength(spec("shrug"), 0.7);
    const long = gestureLength(spec("shrug"), 2);
    expect(long - short).toBeCloseTo(1.3);
    const full = spec("shrug").pose.ParamAngleZ ?? 0;
    expect(at("shrug", RISE_S + 1.8, 2).ParamAngleZ).toBeCloseTo(full);
    expect(at("shrug", RISE_S + 1.8, 0.7)).toEqual({});
  });

  it("never ends before the movement inside it is over", () => {
    const nod = spec("nod");
    expect(holdFor(nod, 0.1)).toBeGreaterThanOrEqual(2 / 1.9);
    expect(holdFor(spec("shrug"), 0.5)).toBe(0.5);
  });

  it("starts and ends smoothly: no parameter jumps between frames", () => {
    for (const name of Object.keys(GESTURES)) {
      for (const param of Object.keys(at(name, RISE_S + 0.05))) {
        const values = trace(name, param);
        const peak = Math.max(...values.map(Math.abs));
        const steps = values.slice(1).map((v, i) => Math.abs(v - (values[i] ?? 0)));
        expect(Math.max(...steps), `${name} ${param}`).toBeLessThan(Math.max(0.02, peak * 0.25));
        expect(values[0]).toBe(0);
        expect(values.at(-1)).toBe(0);
      }
    }
  });
});

describe("gestures use the whole upper body", () => {
  it("a raised finger lifts the hand to her shoulder, leans in and raises the brows", () => {
    const pose = at("index", RISE_S + 0.9, 1.5);
    expect(pose.ParamArmLB01).toBeGreaterThan(8);
    expect(pose.ParamHandLB).toBe(10); // an open hand
    expect(pose.ParamBodyAngleY).toBeGreaterThan(0);
    expect(pose.ParamBrowLY).toBeGreaterThan(0);
    expect(pose.ParamArmLA01).toBeUndefined(); // the hanging arm is not shown meanwhile
  });

  it("a wave, a cheer and a raised finger use the bent arm; the others keep the arms down", () => {
    for (const name of ["wave", "handup", "thumbup", "index"])
      expect(spec(name).raisedArm).toBe(true);
    for (const name of ["open", "ok", "shrug", "nod", "think"])
      expect(spec(name).raisedArm).toBeFalsy();
    expect(at("thumbup", RISE_S + 0.5).ParamHandLB).toBe(-10); // a fist
  });

  it("never moves the hand that holds the wand", () => {
    for (const [name, g] of Object.entries(GESTURES)) {
      const touched = [...Object.keys(g.pose), ...g.swings.map((w) => w.param)];
      expect(
        touched.filter((id) => id.startsWith("ParamArmR")),
        name,
      ).toEqual([]);
    }
  });

  it("switches the two drawings of the arm over quickly, early in the rise", () => {
    expect([raisedShare(0), raisedShare(0.3), raisedShare(0.5), raisedShare(1)]).toEqual([
      0, 0, 1, 1,
    ]);
    expect(raisedShare(0.4)).toBeGreaterThan(0.2);
    expect(raisedShare(0.4)).toBeLessThan(0.8);
    expect(armDrawings(0.25)).toEqual({ PartArmLA: 0.75, PartArmLB: 0.25 });
  });

  it("a wave turns the wrist back and forth with a tilted head", () => {
    const forearm = trace("wave", "ParamArmLB03");
    const turns = forearm.slice(2).filter((v, i) => {
      const a = forearm[i] ?? 0;
      const b = forearm[i + 1] ?? 0;
      return (b - a) * (v - b) < 0;
    }).length;
    expect(turns).toBeGreaterThanOrEqual(5); // three waves = at least five changes of direction
    expect(at("wave", RISE_S + 0.2).ParamAngleZ).toBeGreaterThan(3);
    expect(GESTURES.handup).toBe(GESTURES.wave);
  });

  it("a nod dips the head twice and comes back up", () => {
    const head = trace("nod", "ParamAngleY");
    expect(Math.min(...head)).toBeLessThan(-6);
    expect(Math.max(...head)).toBeLessThanOrEqual(0.001);
    const dips = head.slice(2).filter((v, i) => {
      const a = head[i] ?? 0;
      const b = head[i + 1] ?? 0;
      return b < a && v > b && b < -5;
    }).length;
    expect(dips).toBe(2);
  });

  it("a head shake goes to both sides", () => {
    const head = trace("shake", "ParamAngleX");
    expect(Math.max(...head)).toBeGreaterThan(6);
    expect(Math.min(...head)).toBeLessThan(-6);
  });

  it("a shrug lifts both shoulders and tilts the head; thinking looks away", () => {
    const shrug = at("shrug", RISE_S + 0.3);
    expect(shrug.ParamLeftShoulderUp).toBeGreaterThan(5);
    expect(shrug.ParamRightShoulderUp).toBeGreaterThan(5);
    expect(Math.abs(shrug.ParamAngleZ ?? 0)).toBeGreaterThan(5);
    const think = at("think", RISE_S + 0.3);
    expect(Math.abs(think.ParamEyeBallX ?? 0)).toBeGreaterThan(0.3);
    expect(think.ParamEyeBallY).toBeGreaterThan(0.3);
  });

  it("stays inside what the model can do", () => {
    const limits: Record<string, [number, number]> = {
      ParamArmLA01: [-10, 30],
      ParamArmRA01: [-10, 30],
      ParamArmLA02: [-20, 10],
      ParamArmRA02: [-20, 10],
      ParamArmLA03: [-30, 30],
      ParamArmLB01: [-30, 30],
      ParamArmLB02: [-30, 30],
      ParamArmLB03: [-30, 10],
      ParamHandLB: [-10, 10],
      ParamAngleX: [-15, 15],
      ParamAngleY: [-15, 15],
      ParamAngleZ: [-15, 15],
      ParamBodyAngleY: [-6, 6],
      ParamEyeBallX: [-0.7, 0.7],
    };
    for (const name of Object.keys(GESTURES)) {
      for (const [param, [low, high]] of Object.entries(limits)) {
        const values = trace(name, param);
        expect(Math.min(...values), `${name} ${param}`).toBeGreaterThanOrEqual(low);
        expect(Math.max(...values), `${name} ${param}`).toBeLessThanOrEqual(high);
      }
    }
  });

  it("knows the names the teacher may write", () => {
    for (const name of [
      ...["wave", "nod", "shake", "think", "lean", "index", "open", "thumbup", "ok", "shrug"],
      ...["handup", "thumbdown", "side"],
    ]) {
      expect(GESTURES[name], name).toBeDefined();
    }
    for (const name of ["nod", "shake", "think", "lean"]) expect(spec(name).arms).toBe(false);
    for (const name of ["wave", "index", "open", "thumbup"]) expect(spec(name).arms).toBe(true);
  });
});

describe("how often she gestures", () => {
  it("swaps a gesture repeated soon for a related one", () => {
    expect(varyGesture("thumbup", null, 100)).toBe("thumbup");
    expect(varyGesture("thumbup", "thumbup", 10)).toBe("ok");
    expect(varyGesture("thumbup", "thumbup", 60)).toBe("thumbup");
    expect(varyGesture("shrug", "shrug", 5)).toBe("shrug");
    expect(varyGesture("index", "index", 5)).toBe("open");
  });

  it("arm gestures are rarer than small head ones", () => {
    expect(gestureAllowed(spec("index"), ARM_COOLDOWN_S - 0.1, 2)).toBe(false);
    expect(gestureAllowed(spec("index"), ARM_COOLDOWN_S, 2)).toBe(true);
    expect(gestureAllowed(spec("nod"), HEAD_COOLDOWN_S - 0.1, 1)).toBe(false);
    expect(gestureAllowed(spec("nod"), 2, 2.2)).toBe(true);
  });

  it("never cuts a gesture that is still held", () => {
    const length = gestureLength(spec("index"), 2.2); // 3.1 s
    expect(gestureAllowed(spec("nod"), 2, length)).toBe(false); // still held
    expect(gestureAllowed(spec("nod"), length - FALL_S + 0.01, length)).toBe(true); // relaxing
  });

  it("maps gestures to the model's own motions (models without arm parameters)", () => {
    const map = { thumbup: 0, shrug: 5 };
    expect(gestureMotionIndex("thumbup", map, 6)).toBe(0);
    expect(gestureMotionIndex("shrug", map, 3)).toBe(2);
    expect(gestureMotionIndex("wave", map, 6)).toBeNull();
    expect(gestureMotionIndex("thumbup", map, 0)).toBeNull();
  });
});
