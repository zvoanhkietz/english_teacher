/**
 * Microphone + Silero VAD (v6) via @ricky0123/vad-web, with assets served from /vendor.
 * Optionally runs RNNoise on the mic first (see denoise.ts).
 */
import { MicVAD } from "@ricky0123/vad-web";
import {
  VAD_LISTENING,
  VAD_TIMING,
  type VadThresholds,
  VENDOR_ORT_PATH,
  VENDOR_VAD_PATH,
} from "../config";
import { type DenoisedStream, denoise, RNNOISE_RATE } from "./denoise";
import { EarlyPreview, type SpeechEndInfo } from "./early-preview";
import { EndOfSpeech, rms } from "./end-of-speech";
import { FilterRest } from "./filter-rest";
import { MicMeter, type MicReport } from "./mic-health";
import { keepAlsoAwake, wake } from "./unlock";

export interface MicOptions {
  /** Remove background noise with RNNoise before voice detection. */
  readonly denoise: boolean;
}

export interface MicCallbacks {
  onSpeechStart: () => void;
  onSpeechRealStart: () => void;
  onMisfire: () => void;
  onSpeechEnd: (audio: Float32Array, info?: SpeechEndInfo) => void;
  /** What the learner said so far, as they pause: sent ahead (see early-preview.ts). */
  onPreview?: (audio: Float32Array) => void;
  /**
   * The microphone was taken away while in use (another tab or app took it, a headset was
   * unplugged, the phone stopped it). Not called when this page stops it itself.
   */
  onTrackEnded?: () => void;
}

/** Asking for the microphone gives up after this long: a page left over from an earlier visit
 * may hold it, and a request that never answers kept a lesson without a microphone (2026-12-05). */
export const GET_MIC_TIMEOUT_MS = 8000;

/** `promise`, or an error once `ms` have gone by. */
export function within<T>(promise: Promise<T>, ms: number, what: string): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`${what} timed out`)), ms);
    promise.then(
      (value) => {
        clearTimeout(timer);
        resolve(value);
      },
      (error: unknown) => {
        clearTimeout(timer);
        reject(error);
      },
    );
  });
}

/**
 * The detector's recording so far, read from inside the library (pinned at 0.0.31 in
 * package.json: its frame processor keeps `speaking` and `audioBuffer`). Missing: no preview.
 */
interface DetectorInside {
  readonly frameProcessor?: {
    readonly speaking?: boolean;
    readonly audioBuffer?: readonly { readonly frame: Float32Array }[];
  };
}

function concatFrames(frames: readonly Float32Array[]): Float32Array {
  const out = new Float32Array(frames.reduce((n, f) => n + f.length, 0));
  let at = 0;
  for (const f of frames) {
    out.set(f, at);
    at += f.length;
  }
  return out;
}

export class MicVad {
  private constructor(
    private readonly vad: MicVAD,
    private readonly early: EarlyPreview,
    /** false when the browser could not enable echo cancellation (barge-in will misfire). */
    readonly echoCancellation: () => boolean,
    /** false when denoising was requested but could not start (raw mic is used). */
    readonly denoiseActive: () => boolean,
    private readonly cleanup: () => void,
    private readonly ending: EndOfSpeech,
    private readonly meter: MicMeter,
    private readonly context: () => AudioContext | null,
    private readonly source: () => { filter: string; track: string; label: string },
    private readonly wakeFilter: () => void,
    private readonly filter: () => DenoisedStream | null,
  ) {}

  private readonly filterRest = new FilterRest();
  private restingFilter: DenoisedStream | null = null;

  /**
   * Called once a second during a lesson: listens to the room and lets the noise filter rest
   * while it is quiet (see filter-rest.ts).
   */
  everySecond(): void {
    const filter = this.filter();
    if (!filter) return;
    if (filter !== this.restingFilter) {
      // the microphone was opened again: a new filter, in use
      this.restingFilter = filter;
      this.filterRest.reset();
    }
    const rest = this.filterRest.look(filter.level());
    if (rest !== null) filter.rest(rest);
  }

  static async create(callbacks: MicCallbacks, options: MicOptions): Promise<MicVad> {
    let echoCancellation = true;
    let denoised: DenoisedStream | null = null;
    const release = () => {
      denoised?.close();
      denoised = null;
    };
    let vadRef: MicVAD | null = null;
    let track: MediaStreamTrack | null = null;
    const meter = new MicMeter();
    // The detector's own audio context. The library makes one and never resumes it: on a phone
    // that suspends it the detector gets no audio at all, while Emma (whose context every tap
    // resumes) talks on (journal 2026-12-02 10:40: a whole lesson without one voice event).
    // So it runs on ours, made once the microphone is open and resumed like hers.
    let context: AudioContext | null = null;
    let forget = (): void => undefined;
    let stopping = false; // this page stops the microphone itself: its tracks end, not lost
    const close = () => {
      stopping = true;
      if (track) track.onended = null;
      release();
      forget();
      void context?.close();
      context = null;
    };
    const ending = new EndOfSpeech(VAD_LISTENING, (t) => vadRef?.setOptions({ ...t }));
    const early = new EarlyPreview();
    const inside = () => (vadRef as unknown as DetectorInside | null)?.frameProcessor;
    const vad = await MicVAD.new({
      model: "v6",
      baseAssetPath: VENDOR_VAD_PATH,
      onnxWASMBasePath: VENDOR_ORT_PATH,
      startOnLoad: false,
      ...VAD_LISTENING,
      ...VAD_TIMING,
      getStream: async () => {
        const stream = await within(
          navigator.mediaDevices.getUserMedia({
            audio: {
              channelCount: 1,
              echoCancellation: true,
              noiseSuppression: true,
              autoGainControl: true,
            },
          }),
          GET_MIC_TIMEOUT_MS,
          "getUserMedia",
        );
        if (track) track.onended = null; // the one before is stopped on purpose: not a loss
        track = stream.getAudioTracks()[0] ?? null;
        const mine = track;
        if (mine) {
          mine.onended = () => {
            if (track === mine && !stopping) callbacks.onTrackEnded?.();
          };
        }
        echoCancellation = track?.getSettings().echoCancellation === true;
        if (!context && vadRef) {
          // the noise filter runs in it too, and needs this rate
          context = new AudioContext({ sampleRate: RNNOISE_RATE });
          forget = keepAlsoAwake(context);
          vadRef.options.audioContext = context;
        }
        release(); // a resumed stream replaces the previous denoiser
        if (!options.denoise || !context) return stream;
        try {
          denoised = await denoise(stream, context);
          return denoised.stream;
        } catch {
          return stream; // denoiser unavailable: keep teaching with the browser's own filter
        }
      },
      onSpeechStart: callbacks.onSpeechStart,
      onSpeechRealStart: callbacks.onSpeechRealStart,
      onVADMisfire: () => {
        early.reset();
        callbacks.onMisfire();
      },
      onSpeechEnd: (audio) => callbacks.onSpeechEnd(audio, early.end(audio)),
      onFrameProcessed: (probs, frame) => {
        const level = rms(frame);
        meter.frame(probs.isSpeech, level);
        ending.frame(probs.isSpeech, level);
        if (!callbacks.onPreview) return;
        // called before the detector adds this frame to its recording
        const processor = inside();
        const threshold =
          vadRef?.options.positiveSpeechThreshold ?? VAD_LISTENING.positiveSpeechThreshold;
        const ahead = early.frame(
          {
            probability: probs.isSpeech,
            isSpeech: probs.isSpeech >= threshold,
            speaking: processor?.speaking === true,
          },
          () => {
            const held = processor?.audioBuffer;
            return held ? concatFrames([...held.map((x) => x.frame), frame]) : null;
          },
        );
        if (ahead) callbacks.onPreview(ahead);
      },
    });
    vadRef = vad;
    return new MicVad(
      vad,
      early,
      () => echoCancellation,
      () => denoised !== null,
      close,
      ending,
      meter,
      () => context,
      () => ({
        filter: denoised?.state() ?? "off",
        track: !track
          ? "none"
          : track.readyState !== "live"
            ? track.readyState
            : track.muted
              ? "muted"
              : "live",
        label: track?.label ?? "",
      }),
      () => denoised?.wake(),
      () => denoised,
    );
  }

  async start(): Promise<void> {
    await this.vad.start();
    this.wake();
  }

  /** Resume the detector's audio if the phone stopped it (works best inside a tap). */
  wake(): void {
    wake(this.context());
    this.wakeFilter(); // stopped, the noise filter passes pure silence to the detector
  }

  async pause(): Promise<void> {
    this.early.reset();
    await this.vad.pause();
  }

  /** What the microphone delivered since the last call (see mic-health.ts). */
  health(): MicReport {
    const { filter, track } = this.source();
    const parts = { filter, track };
    const room = this.filterRest.room;
    return {
      ...this.meter.take(),
      audio: this.context()?.state ?? "none",
      ...parts,
      // "resting": taken out of the path while the room is quiet; with the room's level
      filter: this.filterRest.isResting && parts.filter === "running" ? "resting" : parts.filter,
      ...(room === null ? {} : { room }),
    };
  }

  /** What the microphone in use is called ("Bluetooth headset", "AirPods Pro", "" unknown). */
  deviceLabel(): string {
    return this.source().label;
  }

  setThresholds(t: VadThresholds): void {
    this.ending.setBase(t);
  }

  async destroy(): Promise<void> {
    await this.vad.destroy();
    this.cleanup();
  }
}
