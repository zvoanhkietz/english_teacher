/**
 * Plays the teacher's speech in order and reports playback progress to the server.
 * The actual audio output sits behind `AudioOut` so this logic is testable without WebAudio.
 */
import type { ClientJson, SpeechAudio } from "../protocol";

export interface AudioOut {
  /**
   * Play this chunk right after anything already queued and call `onEnded` once it has played
   * (immediately for an empty chunk). Chunks arrive in order; `header.last` closes a segment.
   */
  enqueue(audio: SpeechAudio, onEnded: () => void): void;
  /** Stop everything now; returns ms of audio already played since the last `markStart`. */
  stopAll(): void;
  setGain(gain: number): void;
  /** Milliseconds of audio played since the current segment started. */
  playedMsSince(startMarker: number): number;
  now(): number;
  /** How often her voice ran dry mid-sentence since the last call (audio/playout.ts). */
  takeDry?(): { count: number; ms: number };
}

interface Current {
  readonly turnId: number;
  readonly segmentId: number;
  readonly startedAt: number;
}

export class SpeechQueue {
  private turnId = 0;
  private pendingChunks = 0;
  private current: Current | null = null;

  constructor(
    private readonly out: AudioOut,
    private readonly send: (msg: ClientJson) => void,
    private readonly onPlayingChange: (playing: boolean) => void,
    /** A segment starts to be heard (gestures are timed to it). */
    private readonly onSegmentStart: (turnId: number, segmentId: number) => void = () => {},
  ) {}

  get playing(): boolean {
    return this.pendingChunks > 0;
  }

  get activeTurn(): number {
    return this.turnId;
  }

  /** Server started a new teacher turn: anything older is stale. */
  push(audio: SpeechAudio): void {
    const { turnId, segmentId, last } = audio.header;
    if (turnId < this.turnId) return; // late audio from a cancelled turn
    if (turnId > this.turnId) {
      // The server only starts a new turn once the old one is finished or cancelled, so any
      // audio still queued from the old turn must stop (e.g. "end lesson" while talking).
      if (this.pendingChunks > 0) {
        this.out.stopAll();
        this.pendingChunks = 0;
        this.current = null;
      }
      this.turnId = turnId;
    }
    if (!this.current || this.current.segmentId !== segmentId) {
      this.current = { turnId, segmentId, startedAt: this.out.now() };
    }
    const wasPlaying = this.playing;
    this.pendingChunks += 1;
    this.out.enqueue(audio, () => this.chunkEnded(turnId, segmentId, last));
    if (!wasPlaying) {
      this.onPlayingChange(true);
      this.onSegmentStart(turnId, segmentId); // nothing queued before it: heard right away
    }
  }

  /** Learner barged in: silence now and tell the server how far we got. */
  bargeIn(): void {
    if (!this.playing && !this.current) return;
    const segmentId = this.current?.segmentId ?? 0;
    const playedMs = this.current ? this.out.playedMsSince(this.current.startedAt) : 0;
    const turnId = this.turnId;
    this.reset();
    this.turnId = turnId + 1; // drop the rest of this turn
    this.send({ type: "barge_in", turnId, segmentId, playedMs: Math.max(0, Math.round(playedMs)) });
  }

  /** New lesson: the server numbers teacher turns from 1 again. */
  startLesson(): void {
    this.reset();
    this.turnId = 0;
  }

  /** Lesson ended or connection lost. */
  reset(): void {
    const wasPlaying = this.playing;
    this.out.stopAll();
    this.pendingChunks = 0;
    this.current = null;
    if (wasPlaying) this.onPlayingChange(false);
  }

  private chunkEnded(turnId: number, segmentId: number, last: boolean): void {
    if (turnId !== this.turnId || this.pendingChunks === 0) return;
    this.pendingChunks -= 1;
    if (last) this.send({ type: "playback.segment_end", turnId, segmentId });
    if (last && this.pendingChunks > 0) this.onSegmentStart(turnId, segmentId + 1);
    if (this.pendingChunks === 0) {
      this.current = null;
      this.onPlayingChange(false);
      this.send({ type: "playback.idle", turnId });
    }
  }
}
