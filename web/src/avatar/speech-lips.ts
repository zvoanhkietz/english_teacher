/**
 * Plays the teacher's speech and measures its loudness for lip-sync. Browser-only.
 *
 * The audio context is made on `start()`, after the microphone is open: on Android a context
 * made before the microphone switches the phone to call mode stalls (she was heard for a few
 * seconds in half a minute, or not at all).
 */
import { PcmPlayer } from "../audio/pcm-player";
import { renewSpeechContext, speechContext, wake } from "../audio/unlock";
import { mouthEnvelope } from "./live2d-motion";

interface Parts {
  readonly player: PcmPlayer;
  readonly analyser: AnalyserNode;
  readonly samples: Float32Array<ArrayBuffer>;
}

export class SpeechLips {
  private parts: Parts | null = null;
  /** Latest loudness of the teacher's voice (RMS, roughly 0..0.3). */
  rms = 0;
  /** Smoothed mouth openness, 0..1. */
  open = 0;

  get player(): PcmPlayer {
    return this.ready().player;
  }

  /** Her audio is made anew by the next start() (a new audio context: audio/unlock.ts). */
  renew(): void {
    this.parts?.player.stopAll();
    this.parts = null;
    this.rms = 0;
    renewSpeechContext();
  }

  /** Makes (or wakes) her audio; resumed by taps from then on (audio/unlock.ts). */
  async start(): Promise<void> {
    this.ready();
    wake(speechContext()); // never awaited: a phone may hold it until the next tap
  }

  /** Advance by `dt` seconds; returns the mouth openness. */
  update(dt: number): number {
    if (this.parts) {
      const { analyser, samples } = this.parts;
      analyser.getFloatTimeDomainData(samples);
      let sum = 0;
      for (const s of samples) sum += s * s;
      this.rms = Math.sqrt(sum / samples.length);
    } else {
      this.rms = 0;
    }
    this.open = mouthEnvelope(this.open, this.rms, dt);
    return this.open;
  }

  private ready(): Parts {
    if (!this.parts) {
      const ctx = speechContext();
      const player = new PcmPlayer(ctx);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 512;
      player.tap(analyser);
      this.parts = { player, analyser, samples: new Float32Array(analyser.fftSize) };
    }
    return this.parts;
  }
}
