/**
 * When each piece of her voice is played (pure; audio/pcm-player.ts applies it to WebAudio).
 *
 * Her Vietnamese streams in pieces (2026-12-05: 16-18 pieces of 0.12-0.3 s a sentence, joined to
 * about half a second on the server since). On a jittery socket one late piece left the device
 * with nothing to play: the voice stopped mid-sound (a click, "rè") and went on after a gap
 * ("lag"). So:
 * - a voice that starts from silence, or again after running dry, waits until it holds
 *   `PREBUFFER_S` of audio (or its segment's last piece, or `MAX_HOLD_S`) before it plays;
 * - every piece fades out over its last `FADE_S` unless the next one follows it seamlessly,
 *   and a piece that starts again after running dry fades in: a gap is quiet, never a click;
 * - each time it ran dry is counted, for the lesson journal.
 */

export const PREBUFFER_S = 0.35;
export const MAX_HOLD_S = 0.45;
export const FADE_S = 0.006;
/** Audio is started this far ahead of now, so the first samples are not cut. */
export const START_AHEAD_S = 0.02;

export interface Placed<T> {
  readonly item: T;
  readonly startAt: number;
  readonly duration: number;
  /** Starts again after running dry: fade in. */
  readonly fadeIn: boolean;
  /** The piece before it is followed seamlessly by this one: cancel its fade-out. */
  readonly joinsPrevious: boolean;
}

export interface Plan<T> {
  readonly play: readonly Placed<T>[];
  /** Ask again (`flush`) after this many seconds, when pieces are held; null: nothing held. */
  readonly holdFor: number | null;
}

interface Held<T> {
  readonly item: T;
  readonly duration: number;
}

export class Playout<T> {
  private nextTime = 0; // when the audio scheduled so far ends
  private lastWasEnd = true; // the last piece scheduled closed its segment
  private held: Held<T>[] = [];
  private heldSince = 0;
  private dryAt: number | null = null; // ran dry mid-segment at this time
  private dryCount = 0;
  private dryMs = 0;

  /** A piece arrived (`last`: it closes its segment). */
  offer(item: T, duration: number, last: boolean, now: number): Plan<T> {
    const running = this.nextTime > now + START_AHEAD_S;
    if (running && this.held.length === 0) {
      return {
        play: [this.place(item, duration, last, this.nextTime, false, true)],
        holdFor: null,
      };
    }
    if (this.held.length === 0) {
      this.heldSince = now;
      if (!this.lastWasEnd && duration > 0) this.dryAt = this.nextTime; // ran dry mid-sentence
    }
    this.held.push({ item, duration });
    const heldS = this.held.reduce((sum, h) => sum + h.duration, 0);
    if (last || heldS >= PREBUFFER_S || now - this.heldSince >= MAX_HOLD_S) {
      return { play: this.release(now, last), holdFor: null };
    }
    return { play: [], holdFor: Math.max(0, this.heldSince + MAX_HOLD_S - now) };
  }

  /** The hold time is over: play what is held. */
  flush(now: number): Plan<T> {
    if (this.held.length === 0) return { play: [], holdFor: null };
    return { play: this.release(now, false), holdFor: null };
  }

  /** Everything stopped (barge-in, a new turn): nothing held, nothing scheduled. */
  reset(): void {
    this.nextTime = 0;
    this.lastWasEnd = true;
    this.held = [];
    this.dryAt = null;
  }

  /** How often, and for how long in all, the voice ran dry mid-sentence since the last call. */
  takeDry(): { count: number; ms: number } {
    const out = { count: this.dryCount, ms: Math.round(this.dryMs) };
    this.dryCount = 0;
    this.dryMs = 0;
    return out;
  }

  private release(now: number, last: boolean): Placed<T>[] {
    const start = Math.max(now + START_AHEAD_S, this.nextTime);
    const restarted = this.dryAt !== null;
    if (this.dryAt !== null) {
      this.dryCount += 1;
      this.dryMs += (start - this.dryAt) * 1000;
      this.dryAt = null;
    }
    const joins = start <= this.nextTime + 1e-6 && this.nextTime > 0;
    const pieces = this.held;
    this.held = [];
    let at = start;
    return pieces.map((h, i) => {
      const isLast = last && i === pieces.length - 1;
      const placed = this.place(
        h.item,
        h.duration,
        isLast,
        at,
        i === 0 && restarted,
        i > 0 || joins,
      );
      at += h.duration;
      return placed;
    });
  }

  private place(
    item: T,
    duration: number,
    last: boolean,
    startAt: number,
    fadeIn: boolean,
    joinsPrevious: boolean,
  ): Placed<T> {
    this.nextTime = startAt + duration;
    if (duration > 0 || last) this.lastWasEnd = last;
    return { item, startAt, duration, fadeIn, joinsPrevious };
  }
}
