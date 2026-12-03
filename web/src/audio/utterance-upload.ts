/**
 * Sends each recording to the server and watches how long it takes to arrive.
 *
 * On a weak phone connection the raw samples of a 2 s answer took 8-15 s to reach the server,
 * and Emma seemed to ignore the learner (journal 2026-12-02 19:29). So a recording goes
 * compressed when the browser can do that, the server says when each one arrived (the time is
 * written in the lesson journal), and the learner is told when the connection is the reason
 * Emma is slow.
 */
import { type AheadMark, opusUtteranceFrame, utteranceFrame } from "../protocol";

/** Compressing takes about 10 ms per second of speech; a browser that needs longer sends raw. */
export const ENCODE_TIMEOUT_MS = 500;
/** A recording not arrived after this long: the connection is weak, say so. */
export const SLOW_UPLOAD_MS = 2000;
/** Recordings kept for a second try; more than this unanswered means nobody answers. */
const MAX_WAITING = 8;

export type Encode = (audio: Float32Array) => Promise<Uint8Array | null>;

export interface UploadDeps {
  /** Compresses a recording (null result: this browser cannot); absent: always send raw. */
  readonly encode?: Encode | undefined;
  readonly send: (frame: ArrayBuffer) => void;
  readonly now: () => number; // ms
  readonly after: (ms: number, run: () => void) => void;
  /** A line for the lesson journal. */
  readonly report: (what: string, detail: string) => void;
  /** The connection is too weak for Emma to hear in time (true), or fine again (false). */
  readonly weak: (weak: boolean) => void;
}

interface Sent {
  readonly audio: Float32Array;
  readonly overlap: boolean;
  /** How long the recording waited on this device before it was sent (compressing, queue). */
  readonly waited: number;
  readonly at: number;
  readonly bytes: number;
  readonly codec: "opus" | "f32";
}

export class UtteranceUpload {
  /** The server said it reads compressed recordings and tells when each one arrived. */
  private serverReads = false;
  /** The server said it transcribes previews ahead (an older one would take them for turns). */
  private serverAhead = false;
  /** Compressing did not work here: raw samples from now on. */
  private gaveUp = false;
  /** Recordings being compressed: later ones wait, so they arrive in the order spoken. */
  private tail: Promise<void> = Promise.resolve();
  private busy = 0;
  private readonly waiting = new Map<string, Sent>();
  /** When each recording not yet sent was handed over. */
  private readonly handed = new Map<string, number>();
  private weak = false;

  constructor(private readonly deps: UploadDeps) {}

  private get compress(): boolean {
    return this.deps.encode !== undefined && this.serverReads && !this.gaveUp;
  }

  /**
   * What the server said when the connection opened. An older server reads raw samples only
   * and never says a recording arrived, so nothing is expected from it.
   */
  serverReadsCompressed(reads: boolean, ahead = false): void {
    this.serverReads = reads;
    this.serverAhead = ahead;
  }

  /** Previews may be sent (the server transcribes them ahead). */
  get sendsAhead(): boolean {
    return this.serverAhead;
  }

  /** `earlyId`: the preview this recording only added silence to (see early-preview.ts). */
  push(id: string, audio: Float32Array, overlap: boolean, earlyId: string | null = null): void {
    const mark: AheadMark = earlyId && this.serverAhead ? { earlyId } : {};
    this.handed.set(id, this.deps.now());
    this.queue(id, audio, overlap, mark);
  }

  /** What the learner said so far, sent ahead: no answer is awaited for it, nothing retried. */
  pushAhead(id: string, audio: Float32Array, overlap: boolean): void {
    if (!this.serverAhead) return;
    this.queue(id, audio, overlap, { preview: true });
  }

  private queue(id: string, audio: Float32Array, overlap: boolean, mark: AheadMark): void {
    if (!this.compress && this.busy === 0) {
      this.sendRaw(id, audio, overlap, mark);
      return;
    }
    this.busy += 1;
    this.tail = this.tail
      .then(() => this.sendSmall(id, audio, overlap, mark))
      .finally(() => {
        this.busy -= 1;
      });
  }

  /** The server has this recording (`ok`), or could not read it: once more, as raw samples. */
  received(id: string, ok: boolean): void {
    const sent = this.waiting.get(id);
    if (!sent) return;
    this.waiting.delete(id);
    if (!ok) {
      this.sendRawFromNowOn("unreadable");
      this.sendRaw(id, sent.audio, sent.overlap);
      return;
    }
    // ms: on its way (and until this page got to read the answer); held: before it was sent
    const ms = Math.round(this.deps.now() - sent.at);
    const kb = (sent.bytes / 1024).toFixed(1);
    this.deps.report("upload", `ms=${ms} held=${sent.waited} kb=${kb} codec=${sent.codec}`);
    if (this.waiting.size === 0) this.setWeak(false);
  }

  /** A new lesson, or the connection was lost: nothing sent before will be answered. */
  reset(): void {
    this.waiting.clear();
    this.handed.clear();
    this.setWeak(false);
  }

  private async sendSmall(
    id: string,
    audio: Float32Array,
    overlap: boolean,
    mark: AheadMark,
  ): Promise<void> {
    const ogg = this.compress ? await this.compressed(audio) : null;
    if (!ogg) {
      this.sendRaw(id, audio, overlap, mark);
      return;
    }
    this.sent(id, audio, overlap, opusUtteranceFrame(id, ogg, overlap, mark), "opus", mark);
  }

  private compressed(audio: Float32Array): Promise<Uint8Array | null> {
    const encode = this.deps.encode;
    if (!encode) return Promise.resolve(null);
    return new Promise((resolve) => {
      let settled = false;
      const settle = (ogg: Uint8Array | null, why: string) => {
        if (settled) return;
        settled = true;
        if (!ogg) this.sendRawFromNowOn(why);
        resolve(ogg);
      };
      this.deps.after(ENCODE_TIMEOUT_MS, () => settle(null, "slow"));
      encode(audio).then(
        (ogg) => settle(ogg, "unsupported"),
        () => settle(null, "failed"),
      );
    });
  }

  private sendRawFromNowOn(why: string): void {
    if (this.gaveUp) return;
    this.gaveUp = true;
    this.deps.report("upload.raw", `why=${why}`);
  }

  private sendRaw(id: string, audio: Float32Array, overlap: boolean, mark: AheadMark = {}): void {
    this.sent(id, audio, overlap, utteranceFrame(id, audio, overlap, mark), "f32", mark);
  }

  private sent(
    id: string,
    audio: Float32Array,
    overlap: boolean,
    frame: ArrayBuffer,
    codec: Sent["codec"],
    mark: AheadMark = {},
  ): void {
    this.deps.send(frame);
    if (mark.preview) return; // a preview is not a recording: nothing to wait for or resend
    const now = this.deps.now();
    const waited = Math.round(now - (this.handed.get(id) ?? now));
    this.handed.delete(id);
    if (!this.serverReads) return; // nobody will say it arrived
    if (this.waiting.size >= MAX_WAITING) {
      const oldest = this.waiting.keys().next().value;
      if (oldest !== undefined) this.waiting.delete(oldest);
    }
    this.waiting.set(id, { audio, overlap, waited, at: now, bytes: frame.byteLength, codec });
    this.deps.after(SLOW_UPLOAD_MS, () => {
      if (this.waiting.has(id)) this.setWeak(true);
    });
  }

  private setWeak(weak: boolean): void {
    if (weak === this.weak) return;
    this.weak = weak;
    this.deps.weak(weak);
  }
}
