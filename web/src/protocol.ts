/** WebSocket protocol (mirror of server/src/tutor/protocol.py). */
import { z } from "zod";

export const MAX_HEADER_BYTES = 64 * 1024;

const phase = z.enum(["idle", "listening", "thinking", "speaking"]);
export type Phase = z.infer<typeof phase>;

const serverJson = z.discriminatedUnion("type", [
  z.object({
    type: z.literal("ready"),
    models: z.record(z.string(), z.string()),
    lessonGoal: z
      .object({ seconds: z.number(), turns: z.number(), rounds: z.number() })
      .nullable()
      .default(null),
    // the server reads compressed recordings (an older one does not say so)
    opus: z.boolean().default(false),
    /** It transcribes previews ahead (audio/early-preview.ts); an older server does not. */
    early: z.boolean().default(false),
  }),
  // sent when a lesson with a profile begins: what it asks, and whether it is an exam
  z.object({
    type: z.literal("lesson.info"),
    exam: z.boolean().default(false),
    missionType: z.string().nullable().default(null),
    turns: z.number().default(0),
    rounds: z.number().default(0),
    /** A free talk ends by itself after this long (0: no limit). */
    timeLimitS: z.number().default(0),
  }),
  // how a conversation mission stands: turns alone do not pass it (learner's share of the talking)
  z.object({
    type: z.literal("talk.progress"),
    share: z.number(),
    needShare: z.number(),
    reached: z.boolean(),
    missingVi: z.string().default(""),
  }),
  z.object({ type: z.literal("state"), state: phase }),
  // what Emma is waiting for: an answer to "are you ready?", a sign that they are still there,
  // or nothing more (she is leaving); null: nothing special
  z.object({
    type: z.literal("lesson.wait"),
    what: z.enum(["ready", "answer", "bye"]).nullable().default(null),
  }),
  z.object({
    type: z.literal("stt.result"),
    utteranceId: z.string(),
    text: z.string(),
    language: z.string(),
    words: z.array(z.object({ w: z.string(), start: z.number(), end: z.number(), p: z.number() })),
  }),
  z.object({ type: z.literal("turn.pending") }),
  z.object({
    type: z.literal("speech.segment"),
    turnId: z.number().int(),
    segmentId: z.number().int(),
    lang: z.enum(["en", "vi"]),
    text: z.string(),
    gesture: z.string().nullable().optional(),
    mood: z.string().nullable().optional(),
    /** the turn's main request: highlighted in her bubble */
    ask: z.boolean().optional(),
  }),
  z.object({
    type: z.literal("correction"),
    kind: z.string(),
    said: z.string(),
    better: z.string(),
    whyVi: z.string(),
  }),
  z.object({ type: z.literal("level"), cefr: z.string(), confidence: z.number() }),
  z.object({ type: z.literal("avatar.mood"), name: z.string() }),
  z.object({ type: z.literal("avatar.gesture"), name: z.string() }),
  z.object({ type: z.literal("vision.request") }),
  z.object({ type: z.literal("barge.confirm"), turnId: z.number().int() }),
  // an invitation to send straight to the teacher's computer (see ws/direct-link.ts)
  z.object({
    type: z.literal("rtc.offer"),
    sdp: z.string(),
    stun: z.array(z.string()).default([]),
    /** A relay to meet the Mac on when away from home (short-lived credentials). */
    ice: z
      .array(
        z.object({
          urls: z.array(z.string()),
          username: z.string().nullable().default(null),
          credential: z.string().nullable().default(null),
        }),
      )
      .default([]),
  }),
  // a recording arrived (`ok` false: unreadable, send it again as raw samples)
  z.object({ type: z.literal("utterance.received"), utteranceId: z.string(), ok: z.boolean() }),
  z.object({ type: z.literal("turn.end"), turnId: z.number().int(), interrupted: z.boolean() }),
  // every few seconds: the connection is alive (answered with a pong; ws/client.ts)
  z.object({ type: z.literal("ping") }),
  z.object({ type: z.literal("lesson.saved"), lessonId: z.string() }),
  // the answer to hello.resume: the lesson cut by a drop goes on (ok), or it is over
  z.object({
    type: z.literal("lesson.resumed"),
    ok: z.boolean(),
    awayS: z.number().int().default(0),
  }),
  z.object({ type: z.literal("lesson.report_ready"), lessonId: z.string() }),
  z.object({
    type: z.literal("round.result"),
    kind: z.string(),
    item: z.string(),
    points: z.number(),
    maxPoints: z.number(),
    meaningVi: z.string().default(""),
    hints: z.number().default(0),
    solved: z.boolean().default(true),
    percent: z.number().nullable().default(null),
    said: z.string().default(""),
  }),
  z.object({
    type: z.literal("pron.result"),
    text: z.string(),
    percent: z.number(),
    words: z.array(
      z.object({
        word: z.string(),
        score: z.number(),
        phones: z.array(z.object({ ipa: z.string(), score: z.number(), heard: z.string() })),
      }),
    ),
    tip: z
      .object({
        word: z.string(),
        ipa: z.string(),
        heard: z.string(),
        kind: z.string(),
        tipVi: z.string(),
      })
      .nullable()
      .default(null),
  }),
  z.object({
    type: z.literal("metrics"),
    turnId: z.number().int(),
    sttMs: z.number().nullable().optional(),
    ttftMs: z.number().nullable().optional(),
    ttsFirstMs: z.number().nullable().optional(),
    e2eMs: z.number().nullable().optional(),
  }),
  z.object({
    type: z.literal("error"),
    code: z.string(),
    messageVi: z.string(),
    recoverable: z.boolean(),
  }),
]);
export type ServerJson = z.infer<typeof serverJson>;
export type ServerOf<T extends ServerJson["type"]> = Extract<ServerJson, { type: T }>;

const speechAudioHeader = z.object({
  type: z.literal("speech.audio"),
  turnId: z.number().int(),
  segmentId: z.number().int(),
  seq: z.number().int(),
  sampleRate: z.number().int().positive(),
  last: z.boolean(),
  lang: z.enum(["en", "vi"]).default("en"),
  words: z.array(z.string()).default([]),
  wtimes: z.array(z.number()).default([]),
  wdurations: z.array(z.number()).default([]),
  /** A short listening cue ("Go on.") while the learner thinks: not part of her turns. */
  cue: z.boolean().default(false),
  /** This piece's place in her turn: it may come by two roads (ws/audio-order.ts). */
  order: z.number().int().nonnegative().nullable().default(null),
});
export type SpeechAudioHeader = z.infer<typeof speechAudioHeader>;

export interface SpeechAudio {
  readonly header: SpeechAudioHeader;
  readonly pcm16: Int16Array;
}

export type ClientJson =
  | {
      type: "hello";
      clientVersion: string;
      token: string;
      headphones: boolean;
      direct?: boolean;
      /** This device's lesson was cut by a drop: put it back into it (server parking.py). */
      resume?: boolean;
    }
  | { type: "rtc.answer"; sdp: string }
  /** The socket is slow and the direct path did not open: offer it again with the relay. */
  | { type: "rtc.relay" }
  /** The answer to the server's ping (ws/client.ts). */
  | { type: "pong" }
  | { type: "lesson.start"; avatar?: string; profileId?: string; missionId?: string }
  | { type: "lesson.end" }
  | { type: "speech.started" }
  | { type: "barge_in"; turnId: number; segmentId: number; playedMs: number }
  | { type: "turn.force_end" }
  // "wait, I'm thinking": no reply and no nudge until the learner speaks or releases it
  | { type: "turn.hold"; on: boolean }
  // what the device did with the microphone: written to the local lesson journal (debugging)
  | { type: "diag"; what: string; detail?: string }
  | { type: "hint.request" }
  // the conversation panel is open: the learner can read what Emma says instead of listening
  | { type: "ui.chat"; open: boolean }
  | { type: "vision.off" }
  | { type: "playback.segment_end"; turnId: number; segmentId: number }
  | { type: "playback.idle"; turnId: number }
  | { type: "vision.observation"; facePresent: boolean; lookingAtScreen: boolean };

export function parseServerJson(raw: string): ServerJson | null {
  try {
    const result = serverJson.safeParse(JSON.parse(raw));
    return result.success ? result.data : null;
  } catch {
    return null;
  }
}

export function encodeBinary(header: Record<string, unknown>, payload: ArrayBuffer): ArrayBuffer {
  const head = new TextEncoder().encode(JSON.stringify(header));
  if (head.byteLength > MAX_HEADER_BYTES) throw new Error("binary header too large");
  const out = new Uint8Array(4 + head.byteLength + payload.byteLength);
  new DataView(out.buffer).setUint32(0, head.byteLength, true);
  out.set(head, 4);
  out.set(new Uint8Array(payload), 4 + head.byteLength);
  return out.buffer;
}

export function decodeBinary(frame: ArrayBuffer): { header: unknown; payload: ArrayBuffer } {
  if (frame.byteLength < 4) throw new Error("binary frame too short");
  const headLen = new DataView(frame).getUint32(0, true);
  if (headLen > MAX_HEADER_BYTES || 4 + headLen > frame.byteLength) {
    throw new Error("bad binary header length");
  }
  const header: unknown = JSON.parse(new TextDecoder().decode(new Uint8Array(frame, 4, headLen)));
  return { header, payload: frame.slice(4 + headLen) };
}

export function parseSpeechAudio(frame: ArrayBuffer): SpeechAudio | null {
  try {
    const { header, payload } = decodeBinary(frame);
    const parsed = speechAudioHeader.safeParse(header);
    if (!parsed.success || payload.byteLength % 2 !== 0) return null;
    return { header: parsed.data, pcm16: new Int16Array(payload) };
  } catch {
    return null;
  }
}

/** A recording sent ahead (`preview`), or one that only added silence to one (`earlyId`). */
export interface AheadMark {
  readonly preview?: true;
  readonly earlyId?: string;
}

/** `overlap`: the learner started speaking while the teacher's audio was playing. */
export function utteranceFrame(
  utteranceId: string,
  audio: Float32Array,
  overlap = false,
  mark: AheadMark = {},
): ArrayBuffer {
  const copy = new Float32Array(audio); // little-endian on every platform we target
  return encodeBinary(
    { type: "utterance.audio", utteranceId, sampleRate: 16000, overlap, ...mark },
    copy.buffer,
  );
}

/** The same recording as an Ogg Opus file: a thirteenth of the bytes (see utterance-upload). */
export function opusUtteranceFrame(
  utteranceId: string,
  ogg: Uint8Array,
  overlap = false,
  mark: AheadMark = {},
): ArrayBuffer {
  return encodeBinary(
    { type: "utterance.audio", utteranceId, sampleRate: 16000, overlap, codec: "opus", ...mark },
    new Uint8Array(ogg).buffer,
  );
}

export interface VisionFrame {
  readonly jpeg: ArrayBuffer;
  readonly width: number;
  readonly height: number;
  readonly sceneChanged: boolean;
}

export function visionFrame(frame: VisionFrame): ArrayBuffer {
  return encodeBinary(
    {
      type: "vision.frame",
      width: frame.width,
      height: frame.height,
      sceneChanged: frame.sceneChanged,
    },
    frame.jpeg,
  );
}
