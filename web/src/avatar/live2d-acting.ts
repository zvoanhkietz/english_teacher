/**
 * Her acting, as one pure state: what she feels, the gestures in flight, whether she is talking,
 * listening or thinking. `actingStep` advances it every frame from the loudness of her voice;
 * `actingFrame` turns it into the parameter deltas to add on top of the model's idle motion.
 * No Live2D runtime here, so the whole performance is unit-tested.
 */
import { moodParams, moodWeight } from "./live2d-face";
import {
  GESTURES,
  type GestureSpec,
  gestureAllowed,
  gestureFrame,
  gestureLength,
  gestureWeight,
  holdFor,
  RISE_S,
  raisedShare,
  varyGesture,
} from "./live2d-gestures";
import {
  BEAT_START,
  type BeatState,
  beatParams,
  beatStep,
  holdBlend,
  type ParamDeltas,
  talking,
  talkSway,
} from "./live2d-motion";
import {
  chaseAll,
  EMPHASIS_START,
  type EmphasisState,
  emphasisParams,
  emphasisStep,
  glance,
  LISTEN_POSE,
  listenNodPose,
  mixLayers,
  softLimit,
  THINK_POSE,
  talkPosture,
} from "./live2d-posture";

interface Playing {
  readonly name: string;
  readonly spec: GestureSpec;
  readonly at: number; // when it began (seconds on the acting clock)
  readonly hold: number;
}

export interface ActingState {
  readonly t: number;
  readonly rms: number;
  readonly beat: BeatState;
  readonly emphasis: EmphasisState;
  readonly speaking: boolean;
  readonly listening: boolean;
  readonly thinking: boolean;
  /** Seconds since the learner began to talk (drives her nods). */
  readonly listenFor: number;
  /** 0..1: how much she is in her listening manner (eases in and out, so a nod never snaps). */
  readonly attentive: number;
  /** 0 = moving freely, 1 = holding still (listening or thinking). */
  readonly still: number;
  readonly mood: ParamDeltas;
  /** The last moment she spoke with this mood: it stays while she talks, then fades. */
  readonly moodAt: number;
  /** Gestures in flight: the newest last (an older one may still be relaxing). */
  readonly gestures: readonly Playing[];
  /** The last gesture begun (it may be over): what it was, when, and how long it takes. */
  readonly lastGesture: {
    readonly name: string;
    readonly at: number;
    readonly length: number;
  } | null;
  /** The eased layer: feelings and posture. */
  readonly slow: ParamDeltas;
}

export const ACTING_START: ActingState = {
  t: 0,
  rms: 0,
  beat: BEAT_START,
  emphasis: EMPHASIS_START,
  speaking: false,
  listening: false,
  thinking: false,
  listenFor: 0,
  attentive: 0,
  still: 0,
  mood: {},
  moodAt: -100,
  gestures: [],
  lastGesture: null,
  slow: {},
};

export interface ActingInput {
  /** Loudness of her voice right now. */
  readonly rms: number;
  /** The learner is talking. */
  readonly listening: boolean;
  /** She is working out her answer. */
  readonly thinking: boolean;
}

function slowTarget(state: ActingState): ParamDeltas {
  const free = !state.listening && !state.thinking;
  return mixLayers([
    [state.mood, moodWeight(state.t - state.moodAt)],
    [talkPosture(state.beat.phrase, state.beat.side, 1), state.speaking && free ? 1 : 0],
    [glance(state.beat.phrase, state.beat.since), state.speaking && free ? 1 : 0],
    [LISTEN_POSE, state.listening ? 1 : 0],
    [THINK_POSE, state.thinking && !state.listening ? 1 : 0],
  ]);
}

export function actingStep(state: ActingState, input: ActingInput, dt: number): ActingState {
  const t = state.t + dt;
  const beat = beatStep(state.beat, input.rms, dt);
  const speaking = talking(beat, input.rms);
  const next: ActingState = {
    ...state,
    t,
    rms: input.rms,
    beat,
    emphasis: emphasisStep(state.emphasis, input.rms, dt),
    speaking,
    listening: input.listening,
    thinking: input.thinking,
    // the clock restarts when the learner begins again; it runs on while a nod eases out
    listenFor: input.listening && !state.listening ? 0 : state.listenFor + dt,
    attentive: holdBlend(state.attentive, input.listening, dt),
    still: holdBlend(state.still, input.listening || input.thinking, dt),
    moodAt: speaking ? t : state.moodAt,
    gestures: state.gestures.filter((g) => t - g.at < gestureLength(g.spec, g.hold)),
  };
  return { ...next, slow: chaseAll(state.slow, slowTarget(next), dt) };
}

export function withMood(state: ActingState, name: string): ActingState {
  return { ...state, mood: moodParams(name), moodAt: state.t };
}

export interface GestureStart {
  readonly state: ActingState;
  /** The gesture that began (it may be a variant of the one asked for), or null if refused. */
  readonly started: string | null;
}

/**
 * Begin a gesture, unless she is listening or the last one is too recent. `hold` is how long the
 * words it goes with take.
 */
export function withGesture(state: ActingState, name: string, hold?: number): GestureStart {
  const last = state.lastGesture;
  const sinceLast = last ? state.t - last.at : Number.POSITIVE_INFINITY;
  const shown = varyGesture(name, last?.name ?? null, sinceLast);
  const spec = GESTURES[shown];
  const refused = { state, started: null };
  if (!spec || state.listening) return refused;
  if (last && !gestureAllowed(spec, sinceLast, last.length)) return refused;
  const playing: Playing = { name: shown, spec, at: state.t, hold: hold ?? spec.hold };
  return {
    state: {
      ...state,
      gestures: [...state.gestures.slice(-1), playing],
      lastGesture: { name: shown, at: state.t, length: gestureLength(spec, playing.hold) },
    },
    started: shown,
  };
}

/** How much an arm gesture is showing (0..1): her beating hand yields to it. */
function armBusy(state: ActingState): number {
  return Math.max(
    0,
    ...state.gestures
      .filter((g) => g.spec.arms)
      .map((g) => gestureWeight(state.t - g.at, RISE_S, holdFor(g.spec, g.hold))),
  );
}

/** How much the raised-arm drawing shows (0..1): a wave, a cheer or a raised finger in flight. */
export function raisedArm(state: ActingState): number {
  const weights = state.gestures
    .filter((g) => g.spec.raisedArm)
    .map((g) => gestureWeight(state.t - g.at, RISE_S, holdFor(g.spec, g.hold)));
  return raisedShare(Math.max(0, ...weights));
}

const BEAT_UNDER_GESTURE = 0.35; // how much of the beat is left while an arm gesture shows

/** Everything to add on top of the model this frame (the mouth is separate). */
export function actingFrame(state: ActingState): ParamDeltas {
  const awake = 1 - state.still;
  const sway = talkSway(state.t, state.rms);
  return softLimit(
    mixLayers([
      [state.slow, 1],
      [beatParams(state.beat), awake * (1 - (1 - BEAT_UNDER_GESTURE) * armBusy(state))],
      ...state.gestures.map((g) => [gestureFrame(g.spec, state.t - g.at, g.hold), awake] as const),
      [emphasisParams(state.emphasis), awake],
      [listenNodPose(state.listenFor), state.attentive],
      [{ ParamAngleX: sway.x, ParamAngleY: sway.y }, state.still < 0.5 ? 1 : 0],
    ]),
  );
}
