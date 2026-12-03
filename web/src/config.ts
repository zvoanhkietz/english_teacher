/** All tunable client thresholds live here. */
export const CLIENT_VERSION = "1";

export interface VadThresholds {
  readonly positiveSpeechThreshold: number;
  readonly negativeSpeechThreshold: number;
}

/** Normal listening: tuned for learners who pause mid-sentence (server Smart Turn decides the end). */
export const VAD_LISTENING: VadThresholds = {
  positiveSpeechThreshold: 0.5,
  negativeSpeechThreshold: 0.35,
};

/** While the teacher talks through laptop speakers: only clear, loud speech counts (echo guard). */
export const VAD_TEACHER_SPEAKING_SPEAKERS: VadThresholds = {
  positiveSpeechThreshold: 0.8,
  negativeSpeechThreshold: 0.6,
};

export const VAD_TIMING = {
  redemptionMs: 900, // learners pause mid-sentence; Smart Turn + short-turn wait decide the real end
  preSpeechPadMs: 400,
  minSpeechMs: 300,
} as const;

/** Ignore speech that starts this soon after teacher audio stops (tail echo). */
export const POST_PLAYBACK_GUARD_MS = 400;
/** Volume while the learner may be starting to speak over the teacher. */
export const DUCK_GAIN = 0.5;
export const RECONNECT_DELAYS_MS = [500, 1000, 2000, 4000, 8000] as const;
export const MAX_CAPTIONS = 40;
export const MAX_CORRECTIONS = 20;
export const VENDOR_VAD_PATH = "/vendor/vad/";
export const VENDOR_ORT_PATH = "/vendor/ort/";

export const AVATAR = {
  /** Live2D Cubism Core (Live2D's redistributable runtime, downloaded by copy-vendor). */
  live2dCoreUrl: "/vendor/live2d/live2dcubismcore.min.js",
} as const;

export const CAMERA = {
  width: 640,
  height: 480,
  /** Photos sent to the teacher: 448x336 ≈ 192 image tokens instead of ~414 at 640x480. */
  snapWidth: 448,
  snapHeight: 336,
  jpegQuality: 0.7,
  // twice a second is enough to know whether a face is there, and easy on the battery (it was 8)
  observeFps: 2,
  mediapipeWasm: "/vendor/mediapipe",
  faceModel: "/models/face_landmarker.task",
} as const;

export const SCENE = {
  thumbWidth: 32,
  thumbHeight: 24,
  /** Mean absolute grayscale difference (0..1) that counts as "the scene changed". */
  changeThreshold: 0.12,
  maxYaw: 0.35,
  minPitch: 0.1,
  maxPitch: 1.2,
  /** Consecutive identical face observations before reporting a change (~0.4 s at 8 fps). */
  stableSamples: 3,
} as const;

export interface Live2DFraming {
  /** Model height as a multiple of the view height; > 1 crops at the waist (video-call view). */
  readonly fill: number;
  /** Where the top of the model sits, as a fraction of the view height. */
  readonly top: number;
  /** Horizontal offset as a fraction of the view width (0 = centred). */
  readonly x?: number;
  /**
   * On a tall, narrow view (a phone held upright) she is framed this way instead: the landscape
   * framing cut her hands off at both sides, under the call's buttons.
   */
  readonly portrait?: { readonly fill: number; readonly top: number };
  /** Teacher gesture name -> index into the model's "TapBody" motions. */
  readonly gestures?: Readonly<Record<string, number>>;
}

export interface AvatarPreset {
  readonly label: string;
  /** Cubism 3-5 model settings file (.model3.json). */
  readonly url: string;
  readonly framing: Live2DFraming;
}

/**
 * Live2D official sample characters (Free Material License; personal/small-scale use),
 * downloaded by scripts/copy-vendor.mjs.
 */
export const AVATARS = {
  mao: {
    label: "Mao",
    url: "/live2d/Mao/Mao.model3.json",
    framing: {
      fill: 3.6,
      top: -0.05,
      portrait: { fill: 2.7, top: 0.03 },
      // Mao's gestures are drawn from her arm parameters (avatar/live2d-gestures.ts); these
      // motions are only a fallback
      gestures: { thumbup: 0, ok: 0, handup: 1, wave: 1, index: 1, shrug: 2 },
    },
  },
  haru: {
    label: "Haru",
    url: "/live2d/Haru/Haru.model3.json",
    framing: {
      fill: 1.9,
      top: 0.03,
      gestures: { thumbup: 0, ok: 1, handup: 2, wave: 2, shrug: 3 },
    },
  },
  hiyori: {
    label: "Hiyori",
    url: "/live2d/Hiyori/Hiyori.model3.json",
    framing: { fill: 1.9, top: 0.03, gestures: { handup: 0, wave: 0, thumbup: 0 } },
  },
} as const satisfies Record<string, AvatarPreset>;
export type AvatarId = keyof typeof AVATARS;

export interface BackgroundPreset {
  readonly label: string;
  readonly url: string;
}

/** Rendered from CC0 Poly Haven panoramas by scripts/make_background.py. */
export const BACKGROUNDS = {
  classroom: { label: "Lớp học", url: "/backgrounds/classroom.png" },
  lounge: { label: "Phòng khách", url: "/backgrounds/lounge.jpg" },
  cafe: { label: "Quán cà phê", url: "/backgrounds/cafe.jpg" },
} as const satisfies Record<string, BackgroundPreset>;
export type BackgroundId = keyof typeof BACKGROUNDS;

export const DEFAULT_AVATAR: AvatarId = "mao";
// Every learner gets Mao in the lounge: the choice was taken off the call and the settings
export const DEFAULT_BACKGROUND: BackgroundId = "lounge";
