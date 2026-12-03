/**
 * Her audio can come by two roads: the socket (through Cloudflare) and the direct path (WebRTC,
 * on the home network), which the Viettel line to Cloudflare makes much faster. The server sends
 * every piece by the socket and, when the direct path is open, by it too (server: direct_link.py
 * DownRoad). This plays each piece once, in the order the server numbered it within its turn.
 *
 * A piece that came early waits for the ones before it. The socket's copy of a missing piece
 * always comes (or the connection is lost, and everything starts over), so the wait is bounded
 * by the socket; past `GAP_WAIT_MS` it is not waited for any longer, so a turn can never stall.
 * Pieces without a number (a listening cue, an older server) are passed on as they come; the
 * same piece again within `DUPLICATE_MS` is the other road's copy (a cue said again later in
 * the same turn is not).
 */
import type { SpeechAudio } from "../protocol";

/** How long a piece that came early waits for a missing one before it is played anyway. */
export const GAP_WAIT_MS = 1500;
/** Two copies of the same unnumbered piece come within this of each other. */
export const DUPLICATE_MS = 3000;

export type Road = "socket" | "direct";

export class AudioOrder {
  private turn = -1;
  private next = 0;
  private readonly held = new Map<number, { audio: SpeechAudio; via: Road }>();
  private readonly loose = new Map<string, number>(); // unnumbered piece -> when it came
  private gapTimer = 0; // bumped to cancel a pending gap timeout

  constructor(
    private readonly deliver: (audio: SpeechAudio, via: Road) => void,
    private readonly after: (ms: number, run: () => void) => void,
    private readonly now: () => number,
    private readonly waitMs = GAP_WAIT_MS,
  ) {}

  push(audio: SpeechAudio, via: Road): void {
    const h = audio.header;
    const order = h.order;
    if (order === null || order === undefined) {
      this.passLoose(audio, via);
      return;
    }
    if (h.turnId < this.turn) {
      this.deliver(audio, via); // a turn already over: the queue drops it, as before
      return;
    }
    if (h.turnId > this.turn) {
      this.turn = h.turnId;
      this.next = 0;
      this.held.clear();
      this.gapTimer += 1;
    }
    if (order < this.next || this.held.has(order)) return; // the other road's copy
    this.held.set(order, { audio, via });
    this.drain();
  }

  /** A new lesson (turns are numbered from 1 again) or a new connection: start over. */
  reset(): void {
    this.turn = -1;
    this.next = 0;
    this.held.clear();
    this.loose.clear();
    this.gapTimer += 1;
  }

  private drain(): void {
    for (let item = this.held.get(this.next); item; item = this.held.get(this.next)) {
      this.held.delete(this.next);
      this.next += 1;
      this.deliver(item.audio, item.via);
    }
    if (this.held.size > 0) this.waitForGap();
  }

  /** A piece is missing: wait for it a moment, then go on without it. */
  private waitForGap(): void {
    this.gapTimer += 1;
    const mine = this.gapTimer;
    const turn = this.turn;
    const missing = this.next;
    this.after(this.waitMs, () => {
      if (mine !== this.gapTimer || turn !== this.turn || this.next !== missing) return;
      if (this.held.size === 0) return;
      this.next = Math.min(...this.held.keys());
      this.drain();
    });
  }

  private passLoose(audio: SpeechAudio, via: Road): void {
    const h = audio.header;
    const key = `${h.turnId}:${h.segmentId}:${h.seq}:${h.cue ? 1 : 0}`;
    const now = this.now();
    const seen = this.loose.get(key);
    if (seen !== undefined && now - seen < DUPLICATE_MS) return;
    for (const [k, at] of this.loose) if (now - at >= DUPLICATE_MS) this.loose.delete(k);
    this.loose.set(key, now);
    this.deliver(audio, via);
  }
}
