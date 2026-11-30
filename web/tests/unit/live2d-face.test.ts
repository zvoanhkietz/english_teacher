import { describe, expect, it } from "vitest";
import { adaptToModel, MOODS, moodParams, moodWeight } from "../../src/avatar/live2d-face";

describe("feelings", () => {
  it("are gentle and keep the eyes open", () => {
    const happy = moodParams("happy");
    expect(happy.ParamEyeLSmile).toBeLessThanOrEqual(0.3);
    expect(happy.ParamMouthForm).toBeGreaterThan(0);
    expect(moodParams("sad").ParamMouthForm).toBeLessThan(0);
    expect(moodParams("sad").ParamEyeLOpen ?? 0).toBeGreaterThan(-0.3);
    expect(moodParams("neutral")).toEqual({});
    expect(moodParams("unknown")).toEqual({});
  });

  it("show in the head and body too, not only the mouth", () => {
    expect(moodParams("happy").ParamAngleZ).toBeGreaterThan(0);
    expect(moodParams("sad").ParamAngleY).toBeLessThan(0); // looks down
    expect(moodParams("surprised").ParamBrowLY).toBeGreaterThan(0.3);
    expect(moodParams("surprised").ParamEyeLOpen).toBeGreaterThan(0);
    const curious = moodParams("curious");
    expect(curious.ParamBrowLY).not.toBe(curious.ParamBrowRY); // one brow higher
    expect(Math.abs(curious.ParamAngleZ ?? 0)).toBeGreaterThan(3);
    expect(Math.abs(moodParams("thinking").ParamEyeBallX ?? 0)).toBeGreaterThan(0.3);
  });

  it("covers every mood the teacher may write", () => {
    for (const name of [
      "happy",
      "love",
      "surprised",
      "curious",
      "thinking",
      "sad",
      "angry",
      "fear",
    ]) {
      expect(Object.keys(MOODS[name] ?? {}).length, name).toBeGreaterThan(0);
    }
  });

  it("stay small: nothing over a third of the head's range", () => {
    for (const [name, deltas] of Object.entries(MOODS)) {
      for (const [id, value] of Object.entries(deltas)) {
        const limit = id.includes("Angle") && !id.includes("Brow") ? 10 : 1;
        expect(Math.abs(value), `${name} ${id}`).toBeLessThanOrEqual(limit);
      }
    }
  });

  it("a mood holds, then fades back to the base face", () => {
    expect(moodWeight(-1)).toBe(0);
    expect(moodWeight(1)).toBe(1);
    expect(moodWeight(4)).toBeCloseTo(0.5);
    expect(moodWeight(10)).toBe(0);
  });
});

describe("models with a different mouth", () => {
  const mao = (id: string) => id !== "ParamMouthForm";
  const haru = (id: string) => id !== "ParamMouthUp" && id !== "ParamMouthDown";

  it("leaves models with ParamMouthForm alone", () => {
    const sad = moodParams("sad");
    expect(adaptToModel(sad, haru)).toBe(sad);
  });

  it("turns an unhappy mouth into Mao's corners-down", () => {
    const sad = adaptToModel(moodParams("sad"), mao);
    expect(sad.ParamMouthForm).toBeUndefined();
    expect(sad.ParamMouthUp).toBeLessThan(0);
    expect(sad.ParamMouthDown).toBeGreaterThan(0);
    expect(sad.ParamAngleY).toBe(moodParams("sad").ParamAngleY); // the rest is kept
  });

  it("drops a smile Mao already has", () => {
    const happy = adaptToModel(moodParams("happy"), mao);
    expect(happy.ParamMouthForm).toBeUndefined();
    expect(happy.ParamMouthUp).toBeUndefined();
    expect(happy.ParamEyeLSmile).toBe(moodParams("happy").ParamEyeLSmile);
  });

  it("does nothing when there is no mouth form to translate", () => {
    const pose = { ParamAngleX: 2 };
    expect(adaptToModel(pose, mao)).toBe(pose);
    expect(adaptToModel({ ParamMouthForm: -0.4 }, () => false)).toEqual({ ParamMouthForm: -0.4 });
  });
});
