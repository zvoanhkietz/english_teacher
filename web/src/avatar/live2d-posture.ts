/**
 * Posture (pure): how her head and body carry what she is doing.
 *
 * - talking: with each phrase she shifts her weight and turns a little, head leading the body,
 *   toward the hand that is moving; stressed words get a small nod and a flash of the brows;
 *   now and then her eyes leave the learner for a moment as a thought begins;
 * - listening: head tilted, leaning in, nodding from time to time;
 * - thinking about her answer: eyes up and away.
 *
 * Everything here is a slow layer: targets that the avatar eases toward (`chaseAll`), so no pose
 * ever snaps.
 */
import type { ParamDeltas } from "./live2d-motion";

/** Ease `current` toward `target`: `rate` per second (3 ≈ settled in about 1 s). */
export function chase(current: number, target: number, rate: number, dt: number): number {
  return current + (target - current) * (1 - Math.exp(-rate * dt));
}

const FACE_RATE = 7;
const BODY_RATE = 3.5;
const EYE_RATE = 14;
const SETTLED = 1e-4;

/** The head and body are heavy, the face is quick, the eyes dart. */
export function chaseRate(id: string): number {
  if (id.startsWith("ParamEyeBall")) return EYE_RATE;
  if (id.startsWith("ParamAngle") || id.startsWith("ParamBodyAngle")) return BODY_RATE;
  return FACE_RATE;
}

export function chaseAll(current: ParamDeltas, target: ParamDeltas, dt: number): ParamDeltas {
  const next: Record<string, number> = {};
  for (const id of new Set([...Object.keys(current), ...Object.keys(target)])) {
    const value = chase(current[id] ?? 0, target[id] ?? 0, chaseRate(id), dt);
    if (Math.abs(value) > SETTLED || target[id] !== undefined) next[id] = value;
  }
  return next;
}

/** Sum of weighted layers. */
export function mixLayers(layers: readonly (readonly [ParamDeltas, number])[]): ParamDeltas {
  const out: Record<string, number> = {};
  for (const [deltas, weight] of layers) {
    if (weight === 0) continue;
    for (const [id, value] of Object.entries(deltas)) out[id] = (out[id] ?? 0) + value * weight;
  }
  return out;
}

const HEAD_LIMIT = 12; // degrees our layers may add to the head (the model's range is ±30)
const BODY_LIMIT = 6; // and to the body (±10)

/**
 * A mood, a stance, a gesture and a nod can all tilt the head at once. Their sum is bent gently
 * toward a limit instead of adding up to a broken neck: small values pass almost unchanged.
 */
export function softLimit(deltas: ParamDeltas): ParamDeltas {
  const out: Record<string, number> = {};
  for (const [id, value] of Object.entries(deltas)) {
    const limit = id.startsWith("ParamBodyAngle")
      ? BODY_LIMIT
      : id.startsWith("ParamAngle")
        ? HEAD_LIMIT
        : null;
    out[id] = limit === null ? value : limit * Math.tanh(value / limit);
  }
  return out;
}

/** A repeatable "random" number 0..1 for step `n`: variety without Math.random (testable). */
export function varied(n: number, salt: number): number {
  const x = Math.sin(n * 12.9898 + salt * 78.233) * 43758.5453;
  return x - Math.floor(x);
}

const TURN_MIN = 2.5; // degrees of body turn per phrase
const TURN_MAX = 5.5;
const HEAD_LEADS = 1.6; // the head turns further than the body

/**
 * Her stance for phrase number `phrase`. `side` is the hand that beats (0 = screen right):
 * she turns toward it. `engaged` 0..1 fades the stance out when she stops talking.
 */
export function talkPosture(phrase: number, side: 0 | 1, engaged: number): ParamDeltas {
  if (engaged <= 0) return {};
  const direction = side === 0 ? 1 : -1;
  const turn = direction * (TURN_MIN + (TURN_MAX - TURN_MIN) * varied(phrase, 1));
  const lean = (varied(phrase, 2) - 0.5) * 3;
  const tilt = (varied(phrase, 3) - 0.5) * 6;
  const lift = varied(phrase, 4) * 2;
  return {
    ParamBodyAngleX: turn * engaged,
    ParamBodyAngleZ: lean * engaged,
    ParamAngleX: turn * HEAD_LEADS * engaged,
    ParamAngleZ: tilt * engaged,
    ParamAngleY: lift * engaged,
  };
}

/** Every third phrase her eyes leave the learner for a moment as the thought begins. */
const GLANCE_EVERY = 3;
const GLANCE_S = 0.4;

export function glance(phrase: number, sincePhrase: number): ParamDeltas {
  if (phrase % GLANCE_EVERY !== GLANCE_EVERY - 1 || sincePhrase > GLANCE_S) return {};
  const away = varied(phrase, 5) > 0.5 ? 0.3 : -0.3;
  return { ParamEyeBallX: away, ParamEyeBallY: 0.15 };
}

/** Stressed words: a small nod and a flash of the brows. */
export interface EmphasisState {
  readonly level: number; // 0..1, how much of the nod is showing
  readonly average: number; // her recent loudness
  readonly pulse: number; // seconds left of the current nod
  readonly cool: number; // seconds until the next nod may start
}

export const EMPHASIS_START: EmphasisState = { level: 0, average: 0, pulse: 0, cool: 0 };
const EMPHASIS_MIN_RMS = 0.07;
const EMPHASIS_RATIO = 1.5; // this much louder than her recent average is a stress
const EMPHASIS_PULSE_S = 0.14;
const EMPHASIS_COOLDOWN_S = 1.3;

export function emphasisStep(state: EmphasisState, rms: number, dt: number): EmphasisState {
  const average = chase(state.average, rms, 1.5, dt);
  const cool = Math.max(0, state.cool - dt);
  const hit = cool === 0 && rms > EMPHASIS_MIN_RMS && rms > state.average * EMPHASIS_RATIO;
  const pulse = hit ? EMPHASIS_PULSE_S : Math.max(0, state.pulse - dt);
  const level = chase(state.level, pulse > 0 ? 1 : 0, pulse > 0 ? 16 : 5, dt);
  return { level, average, pulse, cool: hit ? EMPHASIS_COOLDOWN_S : cool };
}

export function emphasisParams(state: EmphasisState): ParamDeltas {
  return {
    ParamAngleY: -4.5 * state.level,
    ParamBrowLY: 0.18 * state.level,
    ParamBrowRY: 0.18 * state.level,
  };
}

const NOD_FIRST_S = 1.6;
const NOD_EVERY_S = 3.4;
const NOD_JITTER_S = 1.2;
const NOD_S = 0.55;
const NOD_DEGREES = 5;

/** How deep the listening nod is at `elapsed` seconds of listening (0..1). */
export function listenNod(elapsed: number): number {
  const k = Math.max(0, Math.floor((elapsed - NOD_FIRST_S) / NOD_EVERY_S));
  for (const n of [k - 1, k]) {
    if (n < 0) continue;
    const start = NOD_FIRST_S + n * NOD_EVERY_S + NOD_JITTER_S * varied(n, 6);
    const double = varied(n, 7) > 0.6; // sometimes two quick nods
    const length = double ? NOD_S * 1.7 : NOD_S;
    const x = (elapsed - start) / length;
    if (x > 0 && x < 1) return (1 - Math.cos(2 * Math.PI * x * (double ? 2 : 1))) / 2;
  }
  return 0;
}

/**
 * Listening to the learner: head tilted (the same way as her curious look, so a question flows
 * into listening to the answer), leaning in, a soft smile. Her nods are added by `listenNodPose`.
 */
export const LISTEN_POSE: ParamDeltas = {
  ParamAngleZ: -5,
  ParamBodyAngleY: 3,
  ParamBrowLY: 0.1,
  ParamBrowRY: 0.1,
  ParamEyeLSmile: 0.12,
  ParamEyeRSmile: 0.12,
};

/** The nod itself is quick, so it is not eased like the rest of her posture. */
export function listenNodPose(elapsed: number): ParamDeltas {
  return { ParamAngleY: -NOD_DEGREES * listenNod(elapsed) };
}

/** Working out her answer: eyes up and away, head tilted the other way. */
export const THINK_POSE: ParamDeltas = {
  ParamEyeBallX: 0.5,
  ParamEyeBallY: 0.45,
  ParamAngleZ: -7,
  ParamAngleX: 5,
  ParamBrowLY: 0.15,
  ParamBrowRY: 0.2,
};
