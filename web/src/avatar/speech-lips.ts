/**
 * Plays the teacher's speech and measures its loudness for lip-sync. Browser-only.
 */
import { PcmPlayer } from "../audio/pcm-player";
import { speechContext } from "../audio/unlock";
import { mouthEnvelope } from "./live2d-motion";

export class SpeechLips {
  readonly player: PcmPlayer;
  // shared with the rest of the app, which keeps it running (audio/unlock.ts)
  private readonly ctx = speechContext();
  private readonly analyser: AnalyserNode;
  private readonly samples: Float32Array<ArrayBuffer>;
  /** Latest loudness of the teacher's voice (RMS, roughly 0..0.3). */
  rms = 0;
  /** Smoothed mouth openness, 0..1. */
  open = 0;

  constructor() {
    this.player = new PcmPlayer(this.ctx);
    this.analyser = this.ctx.createAnalyser();
    this.analyser.fftSize = 512;
    this.player.tap(this.analyser);
    this.samples = new Float32Array(this.analyser.fftSize);
  }

  /** Call inside a user gesture so the browser allows audio. */
  async start(): Promise<void> {
    await this.ctx.resume();
  }

  /** Advance by `dt` seconds; returns the mouth openness. */
  update(dt: number): number {
    this.analyser.getFloatTimeDomainData(this.samples);
    let sum = 0;
    for (const s of this.samples) sum += s * s;
    this.rms = Math.sqrt(sum / this.samples.length);
    this.open = mouthEnvelope(this.open, this.rms, dt);
    return this.open;
  }
}
