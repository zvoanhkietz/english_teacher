/**
 * Live2D avatar: a hand-drawn anime character animated with Cubism (idle motions, physics hair,
 * blinking from the model itself). Speech, mouth shapes, moods, gestures and listening nods are
 * layered on top through standard Cubism parameters. Browser-only and loaded lazily.
 */
import { Application, extensions } from "pixi.js";
// Type-only: the engine checks for the global Cubism Core when it loads, so it is imported
// dynamically after the core script (see createLive2DAvatar).
import type { Live2DModel } from "untitled-pixi-live2d-engine/cubism";
import { AVATAR, type AvatarPreset } from "../config";
import { FrameMeter, FrameRate } from "./frame-rate";
import {
  ACTING_START,
  type ActingState,
  actingFrame,
  actingStep,
  raisedArm,
  withGesture,
  withMood,
} from "./live2d-acting";
import { adaptToModel, BASE_FACE } from "./live2d-face";
import { armDrawings, GESTURES, gestureMotionIndex } from "./live2d-gestures";
import {
  CALM_SCALE,
  EFFECTS_OFF,
  fitModel,
  LISTEN_FACE_FORWARD,
  LISTEN_FREE_PARAMS,
} from "./live2d-motion";
import { deviceKind, renderResolution } from "./render-scale";
import { SpeechLips } from "./speech-lips";
import type { AvatarControls, AvatarHandle } from "./types";

/** The part of Cubism's model we use. Never the *ById methods: they need id handles. */
interface CoreModel {
  getParameterMinimumValue(index: number): number;
  getParameterMaximumValue(index: number): number;
  getParameterCount(): number;
  getParameterId(index: number): { getString(): { s?: string } | string };
  getParameterValueByIndex(index: number): number;
  setParameterValueByIndex(index: number, value: number, weight?: number): void;
  getPartCount(): number;
  getPartId(index: number): { getString(): { s?: string } | string };
  setPartOpacityByIndex(index: number, opacity: number): void;
}

function idText(handle: { getString(): { s?: string } | string }): string {
  const raw = handle.getString();
  return typeof raw === "string" ? raw : String(raw.s ?? "");
}

function parameterIds(core: CoreModel): string[] {
  return Array.from({ length: core.getParameterCount() }, (_, i) => idText(core.getParameterId(i)));
}

function partIds(core: CoreModel): string[] {
  return Array.from({ length: core.getPartCount() }, (_, i) => idText(core.getPartId(i)));
}

/**
 * The model's own lip-sync parameters (model3.json group "LipSync"): Mao opens her mouth with
 * ParamA, Haru and Hiyori with ParamMouthOpenY. Setting a parameter the model lacks does nothing.
 */
function mouthParameters(ids: readonly string[], model: Live2DModel): string[] {
  const declared =
    (model.internalModel.motionManager as unknown as { lipSyncIds?: string[] }).lipSyncIds ?? [];
  const known = declared.filter((id) => ids.includes(id));
  if (known.length > 0) return known;
  return ids.includes("ParamMouthOpenY") ? ["ParamMouthOpenY"] : [];
}

/** `?probe` in the URL exposes rendered parameter values to E2E checks (window.__avatarProbe). */
const PROBE_IDS = [
  ...["ParamA", "ParamMouthOpenY", "ParamAngleX", "ParamAngleY", "ParamAngleZ"],
  ...["ParamBodyAngleX", "ParamBodyAngleY", "ParamAllX", "ParamArmLA01", "ParamArmRA01"],
  ...["ParamBrowLY", "ParamEyeLSmile", "ParamEyeBallX"],
];
interface Probe {
  snapshot: Record<string, number>;
  lipIds: string[];
  /** Debug only: parameter values forced every frame (to study a model's parameters). */
  overrides: Record<string, number>;
  /** Debug only: part opacities forced every frame (to look at a model's other arm drawings). */
  partOverrides: Record<string, number>;
  ranges: Record<string, [number, number]>;
  /** Debug only: what the app can ask her to do, to look at a gesture or a mood on its own. */
  controls: AvatarControls | null;
  /** The gestures in flight, by name. */
  gestures: string[];
  /** Every gesture and mood she has shown so far, in order ("gesture:wave", "mood:happy"). */
  acted: string[];
}

function parameterRanges(core: CoreModel, ids: readonly string[]): Probe["ranges"] {
  return Object.fromEntries(
    ids.map((id, i) => [
      id,
      [core.getParameterMinimumValue(i), core.getParameterMaximumValue(i)] as [number, number],
    ]),
  );
}

let coreLoaded: Promise<void> | null = null;

/** The Cubism Core runtime is a classic script that defines a global; load it once. */
function loadCubismCore(): Promise<void> {
  coreLoaded ??= new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = AVATAR.live2dCoreUrl;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error("Cubism Core failed to load"));
    document.head.append(script);
  });
  return coreLoaded;
}

export async function createLive2DAvatar(
  node: HTMLElement,
  preset: AvatarPreset,
): Promise<AvatarHandle> {
  await loadCubismCore();
  const { Live2DModel: Model, Live2DPlugin } = await import("untitled-pixi-live2d-engine/cubism");
  extensions.add(Live2DPlugin);
  const { framing } = preset;

  const app = new Application();
  const resolution = renderResolution(window.devicePixelRatio);
  await app.init({
    resizeTo: node,
    backgroundAlpha: 0,
    antialias: false, // drawn at the screen's own density, antialiasing only warmed the GPU
    autoDensity: true,
    resolution,
    preference: "webgl",
  });
  node.append(app.canvas);

  const model: Live2DModel = await Model.from(preset.url, {
    autoFocus: false, // she looks at the learner, not at the mouse pointer
    autoHitTest: false,
  });
  model.anchor.set(0.5, 0);
  app.stage.addChild(model);
  const naturalHeight = model.height / model.scale.y;
  const place = () => {
    const fit = fitModel(app.screen, naturalHeight, framing);
    model.scale.set(fit.scale);
    model.position.set(fit.x, fit.y);
    // eye contact: she looks straight out of the screen, at the learner. (`model.focus(x, y)`
    // would not do: it only takes the direction to that point and turns her eyes and head all
    // the way that way, so any point but her own face made her look aside.)
    model.internalModel.focusController.focus(0, 0, true);
  };
  place();
  // Pixi's resizeTo only follows window resizes; the call tile also changes size when the chat
  // panel opens or closes, so resize the canvas first, then re-centre her.
  const resize = new ResizeObserver(() => {
    app.resize();
    place();
  });
  resize.observe(node);

  const lips = new SpeechLips();
  const core = model.internalModel.coreModel as unknown as CoreModel;
  const ids = parameterIds(core);
  const lipIds = mouthParameters(ids, model);
  const parts = new Map(partIds(core).map((id, i) => [id, i]));
  let acting: ActingState = ACTING_START;
  let listening = false;
  let thinking = false;
  let held: number[] | null = null;
  const paramValue = (id: string): number => {
    const i = ids.indexOf(id);
    return i === -1 ? Number.NaN : core.getParameterValueByIndex(i);
  };
  const probe: Probe | null = new URLSearchParams(location.search).has("probe")
    ? {
        snapshot: {},
        lipIds,
        overrides: {},
        partOverrides: {},
        ranges: parameterRanges(core, ids),
        controls: null,
        gestures: [],
        acted: [],
      }
    : null;
  if (probe) (window as unknown as { __avatarProbe?: Probe }).__avatarProbe = probe;

  const frameRate = new FrameRate();
  const drawn = new FrameMeter();
  const device = deviceKind(navigator.userAgent, navigator.maxTouchPoints ?? 0);
  app.ticker.add((ticker) => {
    drawn.frame(ticker.deltaMS);
    const dt = Math.min(0.1, ticker.deltaMS / 1000);
    lips.update(dt);
    const limit = frameRate.step(lips.rms, dt); // a little faster while she speaks
    if (app.ticker.maxFPS !== limit) app.ticker.maxFPS = limit;
    acting = actingStep(acting, { rms: lips.rms, listening, thinking }, dt);
    if (acting.still < 0.01 && !listening && !thinking) held = null;
    node.dataset.mouthOpen = lips.open.toFixed(2); // for E2E checks and debugging
    node.dataset.listening = String(listening || thinking);
  });

  // Parameters are addressed by index: Cubism 5's *ById methods expect an id handle, and a plain
  // string silently matches nothing (that is why the mouth never moved before).
  const index = new Map(ids.map((id, i) => [id, i]));
  const setParam = (id: string, value: number): void => {
    const i = index.get(id);
    if (i !== undefined) core.setParameterValueByIndex(i, value);
  };
  const addParam = (id: string, delta: number): void => {
    const i = index.get(id);
    if (i !== undefined) core.setParameterValueByIndex(i, core.getParameterValueByIndex(i) + delta);
  };
  const hasParam = (id: string): boolean => index.has(id);

  // Runs after the model's own motions, blinking and physics each frame, so our layer wins.
  model.internalModel.on("beforeModelUpdate", () => {
    for (const [id, scale] of Object.entries(CALM_SCALE)) {
      const i = index.get(id);
      if (i !== undefined)
        core.setParameterValueByIndex(i, core.getParameterValueByIndex(i) * scale);
    }
    const hold = acting.still;
    if (hold > 0.001) {
      // Freeze the pose captured when the learner started talking (blink + breathing stay).
      held ??= ids.map((_, i) => core.getParameterValueByIndex(i));
      ids.forEach((id, i) => {
        if (LISTEN_FREE_PARAMS.has(id)) return;
        const target = LISTEN_FACE_FORWARD[id] ?? (held as number[])[i] ?? 0;
        const now = core.getParameterValueByIndex(i);
        core.setParameterValueByIndex(i, now + (target - now) * hold);
      });
    }
    for (const id of lipIds) setParam(id, lips.open * (1 - hold));
    for (const [id, value] of Object.entries(EFFECTS_OFF)) setParam(id, value);
    // Her acting on top: feelings, posture, gestures, the beat of her hands (live2d-acting.ts).
    for (const [id, delta] of Object.entries(BASE_FACE)) addParam(id, delta);
    for (const [id, delta] of Object.entries(adaptToModel(actingFrame(acting), hasParam))) {
      addParam(id, delta);
    }
    // A raised-arm gesture shows the left arm's other drawing (after the model's pose, so it wins)
    const raised = acting.still < 0.5 ? raisedArm(acting) : 0;
    if (raised > 0) {
      for (const [id, opacity] of Object.entries(armDrawings(raised))) {
        const i = parts.get(id);
        if (i !== undefined) core.setPartOpacityByIndex(i, opacity);
      }
    }
    if (probe) {
      for (const [id, value] of Object.entries(probe.overrides)) setParam(id, value);
      for (const [id, value] of Object.entries(probe.partOverrides)) {
        const i = parts.get(id);
        if (i !== undefined) core.setPartOpacityByIndex(i, value);
      }
      probe.snapshot = Object.fromEntries(PROBE_IDS.map((id) => [id, paramValue(id)]));
      probe.gestures = acting.gestures.map((g) => g.name);
    }
  });

  const hasArms = index.has("ParamArmLA01") && index.has("ParamArmRA01");
  const tapCount = (): number => {
    const defs = (
      model.internalModel.settings as unknown as { motions?: Record<string, unknown[]> }
    ).motions;
    return defs?.TapBody?.length ?? 0;
  };

  const controls: AvatarControls = {
    mood: (name) => {
      acting = withMood(acting, name);
      probe?.acted.push(`mood:${name}`);
    },
    gesture: (name, hold) => {
      const { state, started } = withGesture(acting, name, hold);
      acting = state;
      if (started !== null) probe?.acted.push(`gesture:${started}`);
      if (started === null || hasArms || !GESTURES[started]?.arms) return;
      // A model without Mao's arm parameters: her head and face still act; the arms come from
      // one of the model's own motions.
      const motion = gestureMotionIndex(started, framing.gestures ?? {}, tapCount());
      if (motion !== null) void model.motion("TapBody", motion);
    },
    listen: (on) => {
      listening = on;
    },
    think: (on) => {
      thinking = on;
    },
    pause: () => app.ticker.stop(),
    resume: () => app.ticker.start(),
    // "draw=1600x1100@2 fps=24 dev=mac": canvas pixels, density, frames really drawn
    stats: () =>
      `draw=${app.canvas.width}x${app.canvas.height}@${resolution} fps=${drawn.take()} dev=${device}`,
  };
  if (probe) probe.controls = controls;

  return {
    get out() {
      return lips.player; // made on start(), after the microphone is open
    },
    controls,
    start: () => lips.start(),
    renewAudio: () => lips.renew(),
  };
}
