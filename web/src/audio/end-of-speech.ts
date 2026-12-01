/**
 * Finding the end of speech in a noisy room. The voice detector ends a recording after ~0.9 s of
 * frames it scores as not speech. A fan next to a phone can score as speech for as long as it
 * runs: answers of 4 s were sent after 15-30 s (journals 2026-12-01). So a frame counts as the
 * learner's voice only when it is also clearly louder than the room (its noise floor, from the
 * last few seconds); once no such frame has come for a while, every frame counts as silence and
 * the recording ends. The first loud voice frame restores the normal thresholds, so a learner
 * who pauses mid-sentence is still waited for as before.
 */
import type { VadThresholds } from "../config";

/** Silero v6 frames: 512 samples at 16 kHz. */
export const FRAME_MS = 32;
/** No clear voice for this long: what remains is room noise. */
export const NOISE_AFTER_MS = 700;
/**
 * Voice is at least this many times louder (RMS) than the room: about 5 dB. 8 dB cut a quiet
 * child into fragments when family talked nearby (journal 2026-12-02).
 */
export const VOICE_OVER_FLOOR = 1.8;
/** The room's noise floor: the quieter fifth of the last ~5 s of frames. */
const FLOOR_FRAMES = 150;
const FLOOR_PERCENTILE = 0.2;
/** Too little heard yet to know the room: trust the detector alone. */
const MIN_FLOOR_FRAMES = 30;
/** Above any probability: every frame counts as silence. */
const ALL_SILENCE = 1.01;

export function rms(frame: Float32Array): number {
  let sum = 0;
  for (const s of frame) sum += s * s;
  return frame.length ? Math.sqrt(sum / frame.length) : 0;
}

export class EndOfSpeech {
  private quietMs = 0;
  private raised = false;
  private readonly levels: number[] = [];

  constructor(
    private base: VadThresholds,
    private readonly apply: (t: VadThresholds) => void,
  ) {}

  /** New thresholds from outside (her voice playing, or not): the new normal. */
  setBase(base: VadThresholds): void {
    this.base = base;
    this.raised = false;
    this.quietMs = 0;
    this.apply(base);
  }

  /** The room's noise floor (RMS), or null while too little has been heard. */
  floor(): number | null {
    if (this.levels.length < MIN_FLOOR_FRAMES) return null;
    const sorted = [...this.levels].sort((a, b) => a - b);
    return sorted[Math.floor(sorted.length * FLOOR_PERCENTILE)] ?? null;
  }

  /** One processed frame: its speech probability and loudness (RMS). */
  frame(probability: number, level: number): void {
    const floor = this.floor();
    this.levels.push(level);
    if (this.levels.length > FLOOR_FRAMES) this.levels.shift();
    const loud = floor === null || level >= floor * VOICE_OVER_FLOOR;
    if (probability >= this.base.positiveSpeechThreshold && loud) {
      this.quietMs = 0;
      if (this.raised) {
        this.raised = false;
        this.apply(this.base);
      }
      return;
    }
    this.quietMs += FRAME_MS;
    if (!this.raised && this.quietMs >= NOISE_AFTER_MS) {
      this.raised = true;
      this.apply({ ...this.base, negativeSpeechThreshold: ALL_SILENCE });
    }
  }
}
