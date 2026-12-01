/**
 * Meaningful gestures (pure): each is a pose of the whole upper body, not just an arm. A real
 * person who points also leans in and lifts their brows; one who shrugs tilts their head. Some
 * gestures move inside the pose (a wave, a nod, a head shake).
 *
 * Values are Cubism parameter deltas added on top of the idle motion. Arms use Mao's parameters
 * (degrees: ArmXA01 lifts the whole arm outward, ArmXA02 the forearm; L is the arm on screen
 * right); head, body and face parameters are standard and work on every model.
 *
 * Mao's arms hang down in their first drawing ("A"): lifting them only swings the arm out from the
 * shoulder, like a puppet. Her left arm has a second drawing ("B") bent at the elbow with the hand
 * up by her head: a wave, a cheer and a raised finger use it (`raisedArm`), and the avatar shows
 * that drawing instead of the hanging one while the gesture lasts (`armDrawings`).
 */
import type { ParamDeltas } from "./live2d-motion";

export interface Swing {
  readonly param: string;
  /** Peak value: degrees for angles. */
  readonly amplitude: number;
  readonly hz: number;
  readonly cycles: number;
  /** dip: there and back (a nod). sway: side to side around the pose (a wave, a head shake). */
  readonly shape: "dip" | "sway";
}

export interface GestureSpec {
  readonly pose: ParamDeltas;
  readonly swings: readonly Swing[];
  /** An arm gesture: rarer than the small head ones. */
  readonly arms: boolean;
  /** Seconds the pose is held when the caller gives no length. */
  readonly hold: number;
  /** Drawn with the raised left arm (Mao's arm "B") instead of the hanging one. */
  readonly raisedArm?: boolean;
}

const brows = (y: number): ParamDeltas => ({ ParamBrowLY: y, ParamBrowRY: y });
const eyeSmile = (s: number): ParamDeltas => ({ ParamEyeLSmile: s, ParamEyeRSmile: s });

// the hand up by her head, palm out, the wrist waving
const WAVE: GestureSpec = {
  pose: {
    ParamArmLB02: 20,
    ParamArmLB03: -5,
    ParamHandLB: 10,
    ParamAngleZ: 7,
    ParamBodyAngleZ: 3,
    ...eyeSmile(0.3),
  },
  swings: [
    { param: "ParamArmLB03", amplitude: 14, hz: 2.2, cycles: 3, shape: "sway" },
    { param: "ParamArmLB02", amplitude: 4, hz: 2.2, cycles: 3, shape: "sway" },
  ],
  arms: true,
  hold: 1.3,
  raisedArm: true,
};

// the free hand a little forward and out, not the whole arm spread from the shoulder (her right
// hand holds the wand: moving it swings the wand out like a spear)
const OPEN: GestureSpec = {
  pose: {
    ParamArmLA01: 8,
    ParamArmLA02: 8,
    ParamAngleY: 2,
    ParamAngleZ: 3,
    ...brows(0.15),
  },
  swings: [],
  arms: true,
  hold: 1.1,
};

export const GESTURES: Readonly<Record<string, GestureSpec>> = {
  // hello / goodbye: one arm up, the forearm waves, head tilted, a smile in the eyes
  wave: WAVE,
  handup: WAVE,
  // a tip or a rule: the hand up at her shoulder, leaning in a little, brows up
  index: {
    pose: {
      ParamArmLB01: 10,
      ParamArmLB02: 10,
      ParamHandLB: 10,
      ParamAngleX: -6,
      ParamAngleZ: -5,
      ParamBodyAngleX: -3,
      ParamBodyAngleY: 3,
      ...brows(0.25),
    },
    swings: [{ param: "ParamArmLB02", amplitude: 4, hz: 2, cycles: 2, shape: "dip" }],
    arms: true,
    hold: 1.2,
    raisedArm: true,
  },
  // open hands: an example, an offer, a choice
  open: OPEN,
  side: OPEN,
  // real praise: a fist up by her head ("you did it!"), a happy nod
  thumbup: {
    pose: {
      ParamArmLB01: -10,
      ParamHandLB: -10,
      ParamAngleZ: 5,
      ...eyeSmile(0.4),
      ...brows(0.15),
    },
    swings: [
      { param: "ParamAngleY", amplitude: -8, hz: 1.8, cycles: 1, shape: "dip" },
      { param: "ParamArmLB02", amplitude: 6, hz: 1.8, cycles: 1, shape: "dip" },
    ],
    arms: true,
    hold: 1.0,
    raisedArm: true,
  },
  ok: {
    pose: { ParamArmLA01: 6, ParamArmLA02: 8, ParamAngleZ: 4, ...eyeSmile(0.2) },
    swings: [{ param: "ParamAngleY", amplitude: -6, hz: 1.8, cycles: 1, shape: "dip" }],
    arms: true,
    hold: 0.9,
  },
  shrug: {
    pose: {
      ParamLeftShoulderUp: 8,
      ParamRightShoulderUp: 8,
      ParamArmLA02: 9,
      ParamAngleZ: 10,
      ParamBodyAngleZ: 3,
      ...brows(0.4),
    },
    swings: [],
    arms: true,
    hold: 0.9,
  },
  thumbdown: {
    pose: { ParamArmLA01: 6, ParamAngleZ: -3, ...brows(-0.15) },
    swings: [],
    arms: true,
    hold: 0.9,
  },
  // yes / I agree / go on: two nods
  nod: {
    pose: { ...eyeSmile(0.15) },
    swings: [
      { param: "ParamAngleY", amplitude: -10, hz: 1.9, cycles: 2, shape: "dip" },
      { param: "ParamBodyAngleY", amplitude: -2, hz: 1.9, cycles: 2, shape: "dip" },
    ],
    arms: false,
    hold: 1.05,
  },
  // a gentle no: the head goes side to side, brows soft
  shake: {
    pose: { ParamAngleY: -1.5, ...brows(0.1) },
    swings: [{ param: "ParamAngleX", amplitude: 10, hz: 1.7, cycles: 2, shape: "sway" }],
    arms: false,
    hold: 1.2,
  },
  // hmm: head tilted, eyes up and away
  think: {
    pose: {
      ParamAngleZ: 10,
      ParamAngleX: -8,
      ParamAngleY: 4,
      ParamEyeBallX: -0.55,
      ParamEyeBallY: 0.5,
      ParamBrowLY: 0.25,
      ParamBrowRY: 0.1,
    },
    swings: [],
    arms: false,
    hold: 1.2,
  },
  // now you / tell me more: leaning in, head tilted, brows up
  lean: {
    pose: {
      ParamBodyAngleY: 5,
      ParamBodyAngleZ: -3,
      ParamAngleZ: -8,
      ParamAngleY: 2,
      ...brows(0.3),
    },
    swings: [],
    arms: false,
    hold: 1.2,
  },
};

/** How far the raised-arm drawing is switched in (0..1) for a gesture's weight. Within a few
 *  frames: halfway between the two drawings, each arm is see-through (a ghost arm). */
export function raisedShare(weight: number): number {
  const x = Math.min(1, Math.max(0, (weight - 0.3) / 0.2));
  return x * x * (3 - 2 * x);
}

/** The opacity of each drawing of her left arm (Cubism part ids) for that share. */
export function armDrawings(share: number): Readonly<Record<string, number>> {
  return { PartArmLA: 1 - share, PartArmLB: share };
}

export const RISE_S = 0.3;
export const FALL_S = 0.6;
/** Arm gestures are at least this far apart; small head gestures may come sooner. */
export const ARM_COOLDOWN_S = 3;
export const HEAD_COOLDOWN_S = 1.2;

/** A gesture rises, holds while she says the words, then relaxes (0..1). */
export function gestureWeight(elapsed: number, rise = RISE_S, hold = 1.0, fall = FALL_S): number {
  if (elapsed < 0 || elapsed > rise + hold + fall) return 0;
  if (elapsed < rise) return easeInOut(elapsed / rise);
  if (elapsed < rise + hold) return 1;
  return 1 - easeInOut((elapsed - rise - hold) / fall);
}

function easeInOut(x: number): number {
  return x * x * (3 - 2 * x);
}

/** The hold must be long enough to finish the movement inside it (all the nods, the wave). */
export function holdFor(spec: GestureSpec, wanted = spec.hold): number {
  const moving = Math.max(0, ...spec.swings.map((s) => s.cycles / s.hz));
  return Math.max(wanted, moving);
}

export function gestureLength(spec: GestureSpec, hold: number): number {
  return RISE_S + holdFor(spec, hold) + FALL_S;
}

function swingValue(swing: Swing, elapsed: number): number {
  const t = elapsed - RISE_S * 0.5; // starts as the pose arrives
  if (t <= 0 || t >= swing.cycles / swing.hz) return 0;
  const phase = 2 * Math.PI * swing.hz * t;
  return swing.shape === "dip"
    ? (swing.amplitude * (1 - Math.cos(phase))) / 2
    : swing.amplitude * Math.sin(phase);
}

/** The gesture's parameter deltas `elapsed` seconds after it began. */
export function gestureFrame(spec: GestureSpec, elapsed: number, hold = spec.hold): ParamDeltas {
  const weight = gestureWeight(elapsed, RISE_S, holdFor(spec, hold), FALL_S);
  if (weight <= 0) return {};
  const frame: Record<string, number> = {};
  for (const [id, value] of Object.entries(spec.pose)) frame[id] = value * weight;
  for (const swing of spec.swings) {
    frame[swing.param] = (frame[swing.param] ?? 0) + swingValue(swing, elapsed) * weight;
  }
  return frame;
}

/** The same gesture again soon looks robotic: use a related one instead. */
const GESTURE_VARIANTS: Readonly<Record<string, string>> = {
  thumbup: "ok",
  ok: "thumbup",
  index: "open",
  open: "index",
  side: "index",
  handup: "ok",
  wave: "nod",
  think: "lean",
};
export const GESTURE_REPEAT_WINDOW_S = 30;

export function varyGesture(name: string, last: string | null, sinceLast: number): string {
  if (name !== last || sinceLast > GESTURE_REPEAT_WINDOW_S) return name;
  return GESTURE_VARIANTS[name] ?? name;
}

/** May this gesture start now? `sinceLast` is seconds since the last one began. */
export function gestureAllowed(spec: GestureSpec, sinceLast: number, lastLength: number): boolean {
  if (sinceLast < lastLength - FALL_S) return false; // never cut a gesture in mid-air
  return sinceLast >= (spec.arms ? ARM_COOLDOWN_S : HEAD_COOLDOWN_S);
}

export function gestureMotionIndex(
  name: string,
  map: Readonly<Record<string, number>>,
  available: number,
): number | null {
  const index = map[name];
  if (index === undefined || available <= 0) return null;
  return Math.min(index, available - 1);
}
