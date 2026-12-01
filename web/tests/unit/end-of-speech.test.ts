import { describe, expect, it } from "vitest";
import {
  EndOfSpeech,
  FRAME_MS,
  NOISE_AFTER_MS,
  rms,
  VOICE_OVER_FLOOR,
} from "../../src/audio/end-of-speech";
import { VAD_LISTENING, VAD_TEACHER_SPEAKING_SPEAKERS, type VadThresholds } from "../../src/config";

const FAN = 0.01; // a fan's loudness (RMS)
const VOICE = FAN * VOICE_OVER_FLOOR * 2;

function setup() {
  const applied: VadThresholds[] = [];
  const ending = new EndOfSpeech(VAD_LISTENING, (t) => applied.push(t));
  const frames = (p: number, level: number, ms: number) => {
    for (let t = 0; t < ms; t += FRAME_MS) ending.frame(p, level);
  };
  return { ending, applied, frames };
}

describe("finding the end of speech next to a fan", () => {
  it("measures loudness", () => {
    expect(rms(new Float32Array([0.5, -0.5]))).toBeCloseTo(0.5);
    expect(rms(new Float32Array())).toBe(0);
  });

  it("ends a recording the fan keeps 'speaking': quiet frames count as silence", () => {
    const { applied, frames, ending } = setup();
    frames(0.2, FAN, 2000); // the room before speaking
    expect(ending.floor()).toBeCloseTo(FAN);
    frames(0.9, VOICE, 1500); // talking
    expect(applied.at(-1)).toEqual(VAD_LISTENING);
    const before = applied.length;
    frames(0.9, FAN, NOISE_AFTER_MS - FRAME_MS); // the fan scored as speech, but no louder
    expect(applied).toHaveLength(before);
    frames(0.9, FAN, 2 * FRAME_MS);
    expect(applied.at(-1)).toEqual({ ...VAD_LISTENING, negativeSpeechThreshold: 1.01 });
    frames(0.9, FAN, 1000);
    expect(applied).toHaveLength(before + 1); // raised once
  });

  it("goes back to normal at the first loud voice frame (a pause mid-sentence)", () => {
    const { applied, frames } = setup();
    frames(0.2, FAN, 2000);
    frames(0.42, FAN, NOISE_AFTER_MS + 100);
    frames(0.8, VOICE, FRAME_MS);
    expect(applied.at(-1)).toEqual(VAD_LISTENING);
  });

  it("trusts the detector alone until it knows the room", () => {
    const { applied, frames } = setup();
    frames(0.9, FAN, 500); // no floor yet: this counts as voice
    expect(applied).toEqual([]);
  });

  it("follows the thresholds set while Emma talks", () => {
    const { ending, applied, frames } = setup();
    ending.setBase(VAD_TEACHER_SPEAKING_SPEAKERS);
    expect(applied).toEqual([VAD_TEACHER_SPEAKING_SPEAKERS]);
    frames(0.7, VOICE, NOISE_AFTER_MS + 100); // below 0.8: not clear voice with her talking
    expect(applied.at(-1)?.negativeSpeechThreshold).toBe(1.01);
  });
});
