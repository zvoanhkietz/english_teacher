import { describe, expect, it } from "vitest";
import {
  ACTING_START,
  type ActingInput,
  type ActingState,
  actingFrame,
  actingStep,
  raisedArm,
  withGesture,
  withMood,
} from "../../src/avatar/live2d-acting";

const DT = 1 / 60;
const QUIET: ActingInput = { rms: 0, listening: false, thinking: false };
const TALK: ActingInput = { rms: 0.12, listening: false, thinking: false };

function run(state: ActingState, input: ActingInput, seconds: number): ActingState {
  let s = state;
  for (let i = 0; i < Math.round(seconds * 60); i++) s = actingStep(s, input, DT);
  return s;
}

/** The value of one parameter in every frame while `input` lasts. */
function watch(state: ActingState, input: ActingInput, seconds: number, param: string): number[] {
  let s = state;
  return Array.from({ length: Math.round(seconds * 60) }, () => {
    s = actingStep(s, input, DT);
    return actingFrame(s)[param] ?? 0;
  });
}

const start = (state: ActingState, name: string, hold?: number): ActingState => {
  const { state: next, started } = withGesture(state, name, hold);
  if (started === null) throw new Error(`${name} was refused`);
  return next;
};

describe("doing nothing", () => {
  it("adds nothing to the model's own idle motion", () => {
    const idle = run(ACTING_START, QUIET, 2);
    for (const value of Object.values(actingFrame(idle)))
      expect(Math.abs(value)).toBeLessThan(1e-3);
    expect(idle.speaking).toBe(false);
  });
});

describe("talking", () => {
  it("turns her body and head, and lifts a hand", () => {
    const s = run(ACTING_START, TALK, 1.5);
    const frame = actingFrame(s);
    expect(s.speaking).toBe(true);
    expect(Math.abs(frame.ParamBodyAngleX ?? 0)).toBeGreaterThan(1);
    expect(Math.abs(frame.ParamAngleX ?? 0)).toBeGreaterThan(Math.abs(frame.ParamBodyAngleX ?? 0));
    // the beat bends the forearm more than it swings the arm out from the shoulder
    const elbow = (frame.ParamArmLA02 ?? 0) + (frame.ParamArmRA02 ?? 0);
    const shoulder = (frame.ParamArmLA01 ?? 0) + (frame.ParamArmRA01 ?? 0);
    expect(elbow).toBeGreaterThan(2.5);
    expect(elbow).toBeGreaterThan(shoulder);
  });

  it("eases into each stance: no jumps between frames", () => {
    const phrases: ActingInput[] = [TALK, QUIET, TALK, QUIET, TALK];
    let s = ACTING_START;
    let previous = 0;
    let biggest = 0;
    for (const input of phrases) {
      for (let i = 0; i < 45; i++) {
        s = actingStep(s, input, DT);
        const now = actingFrame(s).ParamBodyAngleX ?? 0;
        biggest = Math.max(biggest, Math.abs(now - previous));
        previous = now;
      }
    }
    expect(biggest).toBeLessThan(0.6); // degrees per frame
  });

  it("comes back to face the learner after she stops", () => {
    const after = run(run(ACTING_START, TALK, 2), QUIET, 3);
    const frame = actingFrame(after);
    expect(Math.abs(frame.ParamBodyAngleX ?? 0)).toBeLessThan(0.3);
    expect(Math.abs(frame.ParamAngleX ?? 0)).toBeLessThan(0.3);
    expect(frame.ParamArmLA01 ?? 0).toBeLessThan(0.5);
  });
});

describe("feelings", () => {
  it("arrive smoothly instead of snapping", () => {
    const smile = watch(withMood(ACTING_START, "happy"), QUIET, 1, "ParamEyeLSmile");
    expect(smile[0]).toBeLessThan(0.08);
    expect(smile[59]).toBeGreaterThan(0.25);
  });

  it("stay while she keeps talking, then fade", () => {
    const talked = run(withMood(ACTING_START, "happy"), TALK, 8);
    expect(actingFrame(talked).ParamEyeLSmile).toBeGreaterThan(0.25); // long past the hold time
    const later = run(talked, QUIET, 8);
    expect(Math.abs(actingFrame(later).ParamEyeLSmile ?? 0)).toBeLessThan(0.02);
  });

  it("cross-fade from one to the next", () => {
    const happy = run(withMood(ACTING_START, "happy"), QUIET, 1);
    const cheek = watch(withMood(happy, "sad"), QUIET, 1, "ParamCheek");
    expect(cheek[0]).toBeGreaterThan(0.25); // still there in the first frame
    expect(cheek[59]).toBeLessThan(0.02);
    const sad = run(withMood(happy, "sad"), QUIET, 1);
    expect(actingFrame(sad).ParamMouthForm).toBeLessThan(-0.3);
  });

  it("tilt her head too", () => {
    const happy = run(withMood(ACTING_START, "love"), QUIET, 2);
    expect(actingFrame(happy).ParamAngleZ).toBeGreaterThan(3);
  });
});

describe("gestures", () => {
  it("play once and end", () => {
    const s = start(run(ACTING_START, QUIET, 1), "shrug", 1);
    const mid = run(s, QUIET, 0.8);
    expect(actingFrame(mid).ParamLeftShoulderUp).toBeGreaterThan(6);
    const done = run(s, QUIET, 3);
    expect(done.gestures).toHaveLength(0);
    expect(actingFrame(done).ParamLeftShoulderUp ?? 0).toBeCloseTo(0);
  });

  it("are refused while the last one is still held, or too soon after it", () => {
    const s = start(run(ACTING_START, QUIET, 1), "index", 2);
    expect(withGesture(run(s, QUIET, 1), "nod").started).toBeNull(); // still pointing
    expect(withGesture(run(s, QUIET, 2.6), "open").started).toBeNull(); // arms: wait 3 s
    expect(withGesture(run(s, QUIET, 2.6), "nod").started).toBe("nod"); // a nod may follow
    expect(withGesture(run(s, QUIET, 3.2), "open").started).toBe("open");
  });

  it("a new one starts while the old one is still relaxing, without a jump", () => {
    const pointing = run(start(run(ACTING_START, QUIET, 1), "open", 2), QUIET, 2.6);
    const before = actingFrame(pointing).ParamArmLA02 ?? 0;
    expect(before).toBeGreaterThan(0.5); // the arm is on its way down
    const both = actingStep(start(pointing, "nod"), QUIET, DT);
    expect(both.gestures.map((g) => g.name)).toEqual(["open", "nod"]);
    expect(Math.abs((actingFrame(both).ParamArmLA02 ?? 0) - before)).toBeLessThan(1);
  });

  it("arm gestures keep their distance even when the first was short", () => {
    const first = start(run(ACTING_START, QUIET, 1), "shrug", 0.7); // over after 1.6 s
    expect(run(first, QUIET, 2.5).gestures).toHaveLength(0);
    expect(withGesture(run(first, QUIET, 2.5), "index").started).toBeNull();
    expect(withGesture(run(first, QUIET, 3.1), "index").started).toBe("index");
  });

  it("are not repeated back to back: a related one is shown instead", () => {
    const first = start(run(ACTING_START, QUIET, 1), "thumbup", 1);
    const again = withGesture(run(first, QUIET, 4), "thumbup", 1);
    expect(again.started).toBe("ok");
  });

  it("are not made while she listens, and unknown names are ignored", () => {
    const listening = run(ACTING_START, { ...QUIET, listening: true }, 1);
    expect(withGesture(listening, "nod").started).toBeNull();
    const ignored = withGesture(ACTING_START, "moonwalk");
    expect(ignored.started).toBeNull();
    expect(ignored.state).toBe(ACTING_START);
  });

  it("her beating hand yields to an arm gesture", () => {
    const talkingFree = run(ACTING_START, TALK, 1);
    const free = actingFrame(talkingFree).ParamArmLA01 ?? 0;
    const pointing = run(start(talkingFree, "index", 2), TALK, 0.8);
    // same phrase, same hand: the beat is smaller under the gesture, and the raised arm is up
    expect(actingFrame(pointing).ParamArmLA01 ?? 0).toBeLessThan(free);
    expect(actingFrame(pointing).ParamArmLB01).toBeGreaterThan(8);
    expect(raisedArm(pointing)).toBeGreaterThan(0.99);
  });

  it("shows the raised arm only while a wave, a cheer or a raised finger lasts", () => {
    const idle = run(ACTING_START, QUIET, 1);
    expect(raisedArm(idle)).toBe(0);
    const waving = start(idle, "wave");
    const shares = Array.from({ length: 200 }, (_, i) => raisedArm(run(waving, QUIET, i / 60)));
    expect(Math.max(...shares)).toBe(1);
    expect(shares.at(-1)).toBe(0); // over: the hanging arm is back
    // the two drawings cross over within a few frames (a slow cross-fade shows a ghost arm),
    // but never in a single one
    const crossing = shares.filter((v) => v > 0.02 && v < 0.98).length;
    expect(crossing).toBeGreaterThanOrEqual(2);
    expect(crossing).toBeLessThanOrEqual(12); // rise and fall together
    expect(raisedArm(run(start(idle, "nod"), QUIET, 0.5))).toBe(0); // a nod keeps the arms down
  });
});

describe("listening and thinking", () => {
  it("listening: still hands, tilted head, leaning in, a nod now and then", () => {
    const talked = run(ACTING_START, TALK, 1.5);
    const listen: ActingInput = { rms: 0, listening: true, thinking: false };
    const s = run(talked, listen, 1.2);
    const frame = actingFrame(s);
    expect(s.still).toBeGreaterThan(0.95);
    expect(frame.ParamArmLA01 ?? 0).toBeLessThan(0.5);
    expect(Math.abs(frame.ParamAngleZ ?? 0)).toBeGreaterThan(2);
    expect(frame.ParamBodyAngleY).toBeGreaterThan(1);
    const head = watch(talked, listen, 12, "ParamAngleY");
    expect(Math.min(...head)).toBeLessThan(-4); // a full nod, not a smoothed-away one
    const nodding = head.filter((v) => v < -1).length / head.length;
    expect(nodding).toBeLessThan(0.4);
  });

  it("a nod cut short by the end of listening eases out instead of snapping", () => {
    const listen: ActingInput = { rms: 0, listening: true, thinking: false };
    let s = ACTING_START;
    // listen until she is in the middle of a nod
    for (let i = 0; i < 20 * 60 && (actingFrame(s).ParamAngleY ?? 0) > -3; i++) {
      s = actingStep(s, listen, DT);
    }
    const before = actingFrame(s).ParamAngleY ?? 0;
    expect(before).toBeLessThanOrEqual(-3);
    const after = actingFrame(actingStep(s, QUIET, DT)).ParamAngleY ?? 0;
    expect(Math.abs(after - before)).toBeLessThan(0.6);
    expect(Math.abs(actingFrame(run(s, QUIET, 2)).ParamAngleY ?? 0)).toBeLessThan(0.1);
  });

  it("a curious question flows into listening: the head stays tilted the same way", () => {
    const asked = run(withMood(ACTING_START, "curious"), TALK, 1.5);
    const listening = run(asked, { rms: 0, listening: true, thinking: false }, 1);
    const tilt = actingFrame(listening).ParamAngleZ ?? 0;
    expect(tilt).toBeLessThan(-4); // not cancelled out to a straight head
  });

  it("thinking: her eyes go up and away, and come back when she speaks", () => {
    const thinking = run(ACTING_START, { rms: 0, listening: false, thinking: true }, 0.8);
    expect(Math.abs(actingFrame(thinking).ParamEyeBallX ?? 0)).toBeGreaterThan(0.3);
    expect(thinking.still).toBeGreaterThan(0.9);
    const speaking = run(thinking, TALK, 0.5);
    // phrase 0 has no glance: her eyes are back on the learner
    expect(Math.abs(actingFrame(speaking).ParamEyeBallX ?? 0)).toBeLessThan(0.05);
    expect(speaking.still).toBeLessThan(0.3);
  });

  it("listening wins over thinking, and the listening clock restarts each time", () => {
    const both = run(ACTING_START, { rms: 0, listening: true, thinking: true }, 1);
    expect(Math.abs(actingFrame(both).ParamEyeBallX ?? 0)).toBeLessThan(0.05);
    expect(both.listenFor).toBeCloseTo(1, 1);
    const again = run(run(both, QUIET, 3), { rms: 0, listening: true, thinking: false }, 0.5);
    expect(again.listenFor).toBeCloseTo(0.5, 1);
  });
});

describe("the whole performance stays inside the model's range", () => {
  it("even with a mood, a gesture, stress and a turn of the body at once", () => {
    let s = withMood(ACTING_START, "love");
    const limits: Record<string, number> = {
      ParamAngleX: 30,
      ParamAngleY: 30,
      ParamAngleZ: 30,
      ParamBodyAngleX: 10,
      ParamBodyAngleY: 10,
      ParamBodyAngleZ: 10,
      ParamArmLA01: 39, // arms: -10..30, and the idle motion barely moves them
      ParamArmRA01: 39,
    };
    for (let i = 0; i < 20 * 60; i++) {
      const rms = i % 90 < 60 ? 0.05 + 0.2 * Math.abs(Math.sin(i / 7)) : 0;
      s = actingStep(s, { rms, listening: false, thinking: false }, DT);
      if (i % 200 === 100)
        s = withGesture(s, ["thumbup", "shake", "wave", "shrug"][i % 4] ?? "nod").state;
      const frame = actingFrame(s);
      for (const [id, limit] of Object.entries(limits)) {
        // our layer alone uses well under half of the head's and two thirds of the body's range:
        // the idle motion and her eye contact need the rest
        expect(Math.abs(frame[id] ?? 0), id).toBeLessThanOrEqual(limit * 0.67);
        if (id.startsWith("ParamAngle")) expect(Math.abs(frame[id] ?? 0), id).toBeLessThan(12);
      }
    }
  });
});
