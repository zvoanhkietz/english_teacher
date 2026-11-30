/**
 * Feelings (pure): a mood is more than a mouth shape. Happy people tilt their head, curious
 * people lift one brow and lean, sad people look down. Each mood is a set of gentle offsets on
 * the face, the head and the body, in standard Cubism parameters.
 */
import type { ParamDeltas } from "./live2d-motion";

const eyeSmile = (s: number): ParamDeltas => ({ ParamEyeLSmile: s, ParamEyeRSmile: s });
const brows = (y: number): ParamDeltas => ({ ParamBrowLY: y, ParamBrowRY: y });
const browForm = (f: number): ParamDeltas => ({ ParamBrowLForm: f, ParamBrowRForm: f });
const eyesOpen = (o: number): ParamDeltas => ({ ParamEyeLOpen: o, ParamEyeROpen: o });

/** A friendly resting face: a light smile, eyes fully open. */
export const BASE_FACE: ParamDeltas = { ParamMouthForm: 0.25 };

export const MOODS: Readonly<Record<string, ParamDeltas>> = {
  happy: { ParamMouthForm: 0.35, ...eyeSmile(0.3), ParamCheek: 0.4, ParamAngleZ: 4 },
  love: {
    ParamMouthForm: 0.45,
    ...eyeSmile(0.45),
    ParamCheek: 0.7,
    ParamAngleZ: 8,
    ParamBodyAngleZ: 2.5,
  },
  surprised: {
    ...brows(0.5),
    ...eyesOpen(0.2),
    ParamAngleY: 4,
    ParamBodyAngleY: -2,
  },
  curious: {
    ParamBrowLY: 0.4,
    ParamBrowRY: 0.2,
    ParamAngleZ: -5,
    ParamAngleX: 4,
    ParamBodyAngleY: 3,
    ParamMouthForm: 0.1,
  },
  thinking: {
    ParamEyeBallX: -0.45,
    ParamEyeBallY: 0.4,
    ParamAngleZ: 7,
    ParamBrowLY: 0.2,
    ParamMouthForm: -0.15,
  },
  sad: {
    ...brows(-0.3),
    ...browForm(-0.5),
    ParamMouthForm: -0.45,
    ParamAngleY: -6,
    ParamAngleZ: 3,
    ...eyesOpen(-0.12),
  },
  angry: { ParamBrowLAngle: -0.4, ParamBrowRAngle: -0.4, ParamMouthForm: -0.4 },
  fear: { ...brows(0.35), ...eyesOpen(0.12), ParamBodyAngleY: -1.5 },
};

/** Mood (from the teacher's <mood/> tag or the words themselves) as additive offsets. */
export function moodParams(mood: string): ParamDeltas {
  return MOODS[mood] ?? {};
}

/**
 * A mood shows fully for `hold` seconds after she last spoke with it, then fades so the face
 * returns to its base. (How fast it arrives is the smoothing of the slow layer.)
 */
export function moodWeight(elapsed: number, hold = 2.5, fade = 3): number {
  if (elapsed < 0) return 0;
  if (elapsed <= hold) return 1;
  return Math.max(0, 1 - (elapsed - hold) / fade);
}

/**
 * Models name the mouth differently. Mao has no ParamMouthForm: her idle motion already holds a
 * full smile in ParamMouthUp, so only an unhappy mouth needs translating (corners down).
 */
export function adaptToModel(deltas: ParamDeltas, has: (id: string) => boolean): ParamDeltas {
  const form = deltas.ParamMouthForm;
  if (form === undefined || has("ParamMouthForm") || !has("ParamMouthUp")) return deltas;
  const { ParamMouthForm: _dropped, ...rest } = deltas;
  if (form >= 0) return rest;
  return { ...rest, ParamMouthUp: 2 * form, ParamMouthDown: -form };
}
