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
import { type DenoisedStream, denoise } from "./denoise";
import { EndOfSpeech, rms } from "./end-of-speech";

export interface MicOptions {
  /** Remove background noise with RNNoise before voice detection. */
  readonly denoise: boolean;
}

export interface MicCallbacks {
  onSpeechStart: () => void;
  onSpeechRealStart: () => void;
  onMisfire: () => void;
  onSpeechEnd: (audio: Float32Array) => void;
}

export class MicVad {
  private constructor(
    private readonly vad: MicVAD,
    /** false when the browser could not enable echo cancellation (barge-in will misfire). */
    readonly echoCancellation: () => boolean,
    /** false when denoising was requested but could not start (raw mic is used). */
    readonly denoiseActive: () => boolean,
    private readonly cleanup: () => void,
    private readonly ending: EndOfSpeech,
  ) {}

  static async create(callbacks: MicCallbacks, options: MicOptions): Promise<MicVad> {
    let echoCancellation = true;
    let denoised: DenoisedStream | null = null;
    const release = () => {
      denoised?.close();
      denoised = null;
    };
    let vadRef: MicVAD | null = null;
    const ending = new EndOfSpeech(VAD_LISTENING, (t) => vadRef?.setOptions({ ...t }));
    const vad = await MicVAD.new({
      model: "v6",
      baseAssetPath: VENDOR_VAD_PATH,
      onnxWASMBasePath: VENDOR_ORT_PATH,
      startOnLoad: false,
      ...VAD_LISTENING,
      ...VAD_TIMING,
      getStream: async () => {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            channelCount: 1,
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        });
        echoCancellation = stream.getAudioTracks()[0]?.getSettings().echoCancellation === true;
        release(); // a resumed stream replaces the previous denoiser
        if (!options.denoise) return stream;
        try {
          denoised = await denoise(stream);
          return denoised.stream;
        } catch {
          return stream; // denoiser unavailable: keep teaching with the browser's own filter
        }
      },
      onSpeechStart: callbacks.onSpeechStart,
      onSpeechRealStart: callbacks.onSpeechRealStart,
      onVADMisfire: callbacks.onMisfire,
      onSpeechEnd: callbacks.onSpeechEnd,
      onFrameProcessed: (probs, frame) => ending.frame(probs.isSpeech, rms(frame)),
    });
    vadRef = vad;
    return new MicVad(
      vad,
      () => echoCancellation,
      () => denoised !== null,
      release,
      ending,
    );
  }

  async start(): Promise<void> {
    await this.vad.start();
  }

  async pause(): Promise<void> {
    await this.vad.pause();
  }

  setThresholds(t: VadThresholds): void {
    this.ending.setBase(t);
  }

  async destroy(): Promise<void> {
    await this.vad.destroy();
    this.cleanup();
  }
}
