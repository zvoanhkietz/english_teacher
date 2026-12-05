/**
 * WebAudio output for 16-bit PCM chunks, played back to back. When each one starts, and how a
 * gap is softened, is decided in audio/playout.ts (a small buffer before a streamed voice starts,
 * fades instead of clicks when it runs dry).
 */
import type { SpeechAudio } from "../protocol";
import { FADE_S, type Placed, type Plan, Playout } from "./playout";
import type { AudioOut } from "./speech-queue";
import { speechQueued } from "./unlock";

interface Piece {
  readonly audio: SpeechAudio;
  readonly onEnded: () => void;
}

interface Fading {
  readonly gain: GainNode;
  readonly from: number; // when its fade-out begins
}

export class PcmPlayer implements AudioOut {
  private readonly gain: GainNode;
  private readonly sources = new Set<AudioBufferSourceNode>();
  private readonly playout = new Playout<Piece>();
  private previous: Fading | null = null;
  private holdTimer: ReturnType<typeof setTimeout> | null = null;

  constructor(private readonly ctx: AudioContext) {
    this.gain = ctx.createGain();
    this.gain.connect(ctx.destination);
  }

  enqueue(audio: SpeechAudio, onEnded: () => void): void {
    speechQueued(this.ctx);
    const duration = audio.pcm16.length / audio.header.sampleRate;
    this.apply(this.playout.offer({ audio, onEnded }, duration, audio.header.last, this.now()));
  }

  stopAll(): void {
    this.clearHold();
    this.playout.reset();
    this.previous = null;
    const playing = [...this.sources];
    this.sources.clear(); // cleared first so onended callbacks are ignored
    for (const source of playing) {
      try {
        source.stop();
      } catch {
        // already stopped
      }
    }
    this.setGain(1);
  }

  /** How often her voice ran dry mid-sentence since the last call (the lesson journal). */
  takeDry(): { count: number; ms: number } {
    return this.playout.takeDry();
  }

  /** Also feed the played speech to `node` (lip-sync analysis); it is not heard twice. */
  tap(node: AudioNode): void {
    this.gain.connect(node);
  }

  setGain(gain: number): void {
    this.gain.gain.setTargetAtTime(gain, this.ctx.currentTime, 0.03);
  }

  playedMsSince(startMarker: number): number {
    return (this.ctx.currentTime - startMarker) * 1000;
  }

  now(): number {
    return this.ctx.currentTime;
  }

  private apply(plan: Plan<Piece>): void {
    for (const placed of plan.play) this.start(placed);
    if (plan.holdFor === null) return;
    this.clearHold();
    this.holdTimer = setTimeout(() => {
      this.holdTimer = null;
      this.apply(this.playout.flush(this.now()));
    }, plan.holdFor * 1000);
  }

  private start(placed: Placed<Piece>): void {
    const { audio, onEnded } = placed.item;
    const { pcm16 } = audio;
    if (pcm16.length === 0) {
      queueMicrotask(onEnded);
      return;
    }
    if (placed.joinsPrevious && this.previous) {
      // the next piece came in time: the one before plays to its end at full level
      this.previous.gain.gain.cancelScheduledValues(this.previous.from);
    }
    const buffer = this.ctx.createBuffer(1, pcm16.length, audio.header.sampleRate);
    const channel = buffer.getChannelData(0);
    for (let i = 0; i < pcm16.length; i++) channel[i] = (pcm16[i] ?? 0) / 32768;
    const source = this.ctx.createBufferSource();
    source.buffer = buffer;
    const level = this.ctx.createGain();
    source.connect(level);
    level.connect(this.gain);
    const at = placed.startAt;
    const end = at + buffer.duration;
    const fades = buffer.duration > 4 * FADE_S;
    level.gain.setValueAtTime(fades && placed.fadeIn ? 0 : 1, at);
    if (fades && placed.fadeIn) level.gain.linearRampToValueAtTime(1, at + FADE_S);
    if (fades) {
      // fades out unless the next piece follows in time (then cancelled above)
      level.gain.setValueAtTime(1, end - FADE_S);
      level.gain.linearRampToValueAtTime(0, end);
      this.previous = { gain: level, from: end - FADE_S };
    } else {
      this.previous = null;
    }
    source.start(at);
    this.sources.add(source);
    source.onended = () => {
      level.disconnect();
      if (this.sources.delete(source)) onEnded();
    };
  }

  private clearHold(): void {
    if (this.holdTimer !== null) clearTimeout(this.holdTimer);
    this.holdTimer = null;
  }
}
