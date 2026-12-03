/**
 * Pure animation logic for the Live2D teacher, in standard Cubism parameters
 * (ParamMouthOpenY, ParamEyeLSmile, ...). No Live2D runtime needed, so it is unit-tested.
 * Here: the mouth, the hands' beat with her voice, holding still to listen, and framing.
 * Gestures: live2d-gestures.ts. Feelings: live2d-face.ts. Head and body: live2d-posture.ts.
 */

/** Loudness below this is silence (room noise, the end of a word). */
export const MOUTH_NOISE_FLOOR = 0.008;
/** RMS -> openness gain: normal speech (RMS ~0.05–0.15) opens the mouth 0.3–1. */
export const MOUTH_GAIN = 7;

/**
 * Mouth openness from speech loudness, like the Cubism SDK's own lip-sync: opens fast on each
 * syllable (attack) and closes a little slower (release), so it follows the rhythm of any
 * language instead of guessing English mouth shapes.
 */
export function mouthEnvelope(previous: number, rms: number, dt: number): number {
  const target = Math.min(1, Math.max(0, (rms - MOUTH_NOISE_FLOOR) * MOUTH_GAIN)) ** 0.8;
  const rate = target > previous ? 35 : 14;
  return previous + (target - previous) * (1 - Math.exp(-rate * dt));
}

export type ParamDeltas = Readonly<Record<string, number>>;

/**
 * Beat gestures: while talking, people lift a hand a little on stressed words and let it fall in
 * pauses, often switching hands between phrases. Driven by the loudness of her voice.
 */
export interface BeatState {
  readonly lift: number; // 0..1
  readonly side: 0 | 1; // 0 = arm on screen right (L), 1 = screen left (R)
  readonly quiet: number; // seconds of silence so far
  readonly phrase: number; // phrases spoken, for variety
  readonly since: number; // seconds since this phrase began
}

export const BEAT_START: BeatState = { lift: 0, side: 0, quiet: 0, phrase: 0, since: 0 };
/** She counts as talking through pauses shorter than this (between phrases). */
export const TALK_GAP_S = 0.9;
const BEAT_FLOOR = 0.02; // RMS below this is a pause
const BEAT_PAUSE_S = 0.35; // a pause this long ends a phrase

export function beatStep(state: BeatState, rms: number, dt: number): BeatState {
  const speaking = rms > BEAT_FLOOR;
  const quiet = speaking ? 0 : state.quiet + dt;
  const newPhrase = speaking && state.quiet >= BEAT_PAUSE_S;
  const phrase = newPhrase ? state.phrase + 1 : state.phrase;
  const side: 0 | 1 = newPhrase ? (state.side === 0 ? 1 : 0) : state.side;
  const amplitude = 0.55 + 0.45 * ((phrase * 0.618) % 1); // each phrase a little different
  const target = speaking ? Math.min(1, (rms - BEAT_FLOOR) * 6) * amplitude : 0;
  const rate = target > state.lift ? 5 : 2.5;
  const lift = state.lift + (target - state.lift) * (1 - Math.exp(-rate * dt));
  return { lift, side, quiet, phrase, since: newPhrase ? 0 : state.since + dt };
}

/** Is she in the middle of talking (a short pause between phrases still counts)? */
export function talking(state: BeatState, rms: number): boolean {
  return rms > BEAT_FLOOR || (state.lift > 0.01 && state.quiet < TALK_GAP_S);
}

export function beatParams(state: BeatState): ParamDeltas {
  // A beat comes from the forearm, in front of her, not the whole arm swung out from the shoulder.
  // Always her free (left) hand: her right hand holds Mao's wand, which any bend of that elbow
  // swings out sideways like a spear. Her body still turns to a new side each phrase.
  return { ParamArmLA01: 8 * state.lift, ParamArmLA02: 9 * state.lift };
}

/**
 * The sample models' idle motions swing the head and body a lot (Mao: ±9°); a teacher on a video
 * call is calmer. Each listed parameter is scaled toward 0 every frame.
 */
export const CALM_SCALE: Readonly<Record<string, number>> = {
  ParamAngleX: 0.5,
  ParamAngleY: 0.5,
  ParamAngleZ: 0.5,
  ParamBodyAngleX: 0.4,
  ParamBodyAngleY: 0.4,
  ParamBodyAngleZ: 0.4,
};

/**
 * A small bob of the head with the voice itself (degrees), on top of her posture: the bigger
 * movements (turning, nodding on stress) live in live2d-posture.ts.
 */
export function talkSway(t: number, rms: number): { x: number; y: number } {
  const k = Math.min(1, rms * 8);
  return { x: Math.sin(t * 1.7) * 1.2 * k, y: Math.sin(t * 4.1) * 0.8 * k };
}

/**
 * While the learner speaks the teacher holds still and listens: every parameter is held except
 * blinking, breathing and the mouth (closed). The head turns to face the learner.
 */
/**
 * Effects of the sample models that do not belong in a lesson, held off every frame (Mao's idle
 * motion lights floating magic spheres around her).
 */
export const EFFECTS_OFF: Readonly<Record<string, number>> = { ParamSphereOn: 0 };

export const LISTEN_FREE_PARAMS = new Set(["ParamEyeLOpen", "ParamEyeROpen", "ParamBreath"]);
export const LISTEN_FACE_FORWARD: ParamDeltas = {
  ParamAngleX: 0,
  ParamAngleY: 0,
  ParamAngleZ: 0,
  ParamEyeBallX: 0,
  ParamEyeBallY: 0,
  ParamMouthOpenY: 0,
};

/** Blend toward the held pose: 0 = free motion, 1 = fully held; eased in/out. */
export function holdBlend(current: number, holding: boolean, dt: number): number {
  const rate = holding ? 6 : 3; // settle in ~0.3 s, release over ~0.6 s
  return current + ((holding ? 1 : 0) - current) * (1 - Math.exp(-rate * dt));
}

export interface FrameFit {
  readonly scale: number;
  readonly x: number;
  readonly y: number;
}

/**
 * Place the model (anchored at its top centre) so it fills `fill` x the view height starting at
 * `top` x height: values > 1 crop the legs, giving a video-call (waist-up) framing.
 */
/** Taller than wide by this much: framed as on a phone held upright (Live2DFraming.portrait). */
export const PORTRAIT_RATIO = 1.2;

export function fitModel(
  view: { width: number; height: number },
  modelHeight: number,
  framing: {
    fill: number;
    top: number;
    x?: number;
    portrait?: { readonly fill: number; readonly top: number };
  },
): FrameFit {
  // a phone held upright: the view is clearly taller than wide
  const upright = framing.portrait && view.height > view.width * PORTRAIT_RATIO;
  const { fill, top } = upright && framing.portrait ? framing.portrait : framing;
  const scale = (view.height * fill) / Math.max(1, modelHeight);
  return { scale, x: view.width * (0.5 + (framing.x ?? 0)), y: view.height * top };
}
