/** WebAudio output for 16-bit PCM chunks, scheduled back to back without gaps. */
import type { SpeechAudio } from "../protocol";
import type { AudioOut } from "./speech-queue";
import { speechQueued } from "./unlock";

export class PcmPlayer implements AudioOut {
  private readonly gain: GainNode;
  private nextTime = 0;
  private readonly sources = new Set<AudioBufferSourceNode>();

  constructor(private readonly ctx: AudioContext) {
    this.gain = ctx.createGain();
    this.gain.connect(ctx.destination);
  }

  enqueue(audio: SpeechAudio, onEnded: () => void): void {
    speechQueued(this.ctx);
    const { pcm16 } = audio;
    if (pcm16.length === 0) {
      queueMicrotask(onEnded);
      return;
    }
    const sampleRate = audio.header.sampleRate;
    const buffer = this.ctx.createBuffer(1, pcm16.length, sampleRate);
    const channel = buffer.getChannelData(0);
    for (let i = 0; i < pcm16.length; i++) channel[i] = (pcm16[i] ?? 0) / 32768;
    const source = this.ctx.createBufferSource();
    source.buffer = buffer;
    source.connect(this.gain);
    const startAt = Math.max(this.ctx.currentTime + 0.02, this.nextTime);
    source.start(startAt);
    this.nextTime = startAt + buffer.duration;
    this.sources.add(source);
    source.onended = () => {
      if (this.sources.delete(source)) onEnded();
    };
  }

  stopAll(): void {
    const playing = [...this.sources];
    this.sources.clear(); // cleared first so onended callbacks are ignored
    for (const source of playing) {
      try {
        source.stop();
      } catch {
        // already stopped
      }
    }
    this.nextTime = 0;
    this.setGain(1);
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
}
