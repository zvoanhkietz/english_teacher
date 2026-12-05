/** WebSocket client: hello handshake, JSON + binary framing, reconnect with backoff. */
import { CLIENT_VERSION, RECONNECT_DELAYS_MS } from "../config";
import {
  type ClientJson,
  parseServerJson,
  parseSpeechAudio,
  type ServerJson,
  type SpeechAudio,
} from "../protocol";
import { AudioOrder, type Road } from "./audio-order";
import type { DirectChannel } from "./direct-link";

export interface SocketHandlers {
  onOpen: () => void;
  onClose: (code: number, willRetry: boolean) => void;
  onJson: (msg: ServerJson) => void;
  /** Her audio, each piece once and in order, whichever road brought it first. */
  onAudio: (audio: SpeechAudio, via: Road) => void;
  onBadMessage: () => void;
}

export interface SocketDeps {
  readonly createSocket: (url: string) => WebSocket;
  readonly fetchToken: () => Promise<string>;
  readonly schedule: (fn: () => void, ms: number) => void;
  /** A direct path for what this device sends, used whenever it is open (see direct-link.ts). */
  readonly direct?: DirectChannel | undefined;
  /** ms clock for the audio's duplicate check (default: performance.now). */
  readonly now?: () => number;
  /** Asked as each socket opens: a lesson was cut by the drop and wants itself back. */
  readonly resume?: () => boolean;
}

/** Sent on the socket itself, always: they set the connection up, or show that it still works. */
const SOCKET_ONLY: ReadonlySet<ClientJson["type"]> = new Set([
  "hello",
  "rtc.answer",
  "rtc.relay",
  "pong",
]);

/** This device gave up a socket that went silent or stuck: to the server, a drop (main.py). */
export const DEAD_CLOSE = 4000;
/** The app let the connection go on purpose: a normal close. */
export const NOT_NEEDED = 1000;
/** Close codes the server uses for permanent refusals: never retry those. */
const PERMANENT_CLOSE = new Set([4403]); // not allowed: trying again cannot help
/** A phone just woken up can leave a request or a socket hanging forever: give up and retry. */
export const TOKEN_TIMEOUT_MS = 8000;
export const OPEN_TIMEOUT_MS = 10000;
/**
 * A lossy line can stall a socket so that nothing arrives while it never closes (2026-12-03: a
 * lesson sat frozen for 15 minutes). The server pings every 5 s (server keep_alive.py): heard
 * nothing for this long, the socket is given up and a new one opened. Checked only once a ping
 * came, so an older server that never pings is not taken for a dead one.
 */
export const SILENT_MS = 15000;
const SILENT_CHECK_MS = 5000;
/** A page just thawed may run this check before the messages that waited: look once more. */
const SILENT_CONFIRM_MS = 2000;
function within<T>(work: Promise<T>, ms: number, schedule: SocketDeps["schedule"]): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    schedule(() => reject(new Error("timed out")), ms);
    work.then(resolve, reject);
  });
}

export class TutorSocket {
  private ws: WebSocket | null = null;
  private attempts = 0;
  private stopped = true; // nothing is wanted until connect() is called
  private headphones = false;
  /** Bumped on every new attempt: callbacks of an older attempt do nothing. */
  private generation = 0;
  /** When this socket last brought anything (ms, `now`), and whether it was ever pinged. */
  private lastHeard = 0;
  private pinged = false;

  private readonly audio: AudioOrder;

  constructor(
    private readonly url: string,
    private readonly handlers: SocketHandlers,
    private readonly deps: SocketDeps,
  ) {
    this.audio = new AudioOrder(
      (audio, via) => this.handlers.onAudio(audio, via),
      (ms, run) => this.deps.schedule(run, ms),
      deps.now ?? (() => performance.now()),
    );
  }

  /** A frame of her audio that came down the direct path (see direct-link.ts). */
  directFrame(frame: ArrayBuffer): void {
    const audio = parseSpeechAudio(frame);
    if (audio) this.audio.push(audio, "direct");
  }

  /** A new lesson: her turns are numbered from 1 again. */
  resetAudio(): void {
    this.audio.reset();
  }

  async connect(headphones: boolean): Promise<void> {
    this.headphones = headphones;
    this.stopped = false;
    const mine = ++this.generation;
    const token = await within(this.deps.fetchToken(), TOKEN_TIMEOUT_MS, this.deps.schedule);
    if (mine !== this.generation || this.stopped) return; // replaced or closed meanwhile
    const ws = this.deps.createSocket(this.url);
    ws.binaryType = "arraybuffer";
    this.ws = ws;
    this.deps.schedule(() => {
      if (this.ws === ws && ws.readyState === 0) {
        // 0: still CONNECTING
        this.drop(ws); // stuck opening (often right after the phone wakes up)
        this.onClose(1006);
      }
    }, OPEN_TIMEOUT_MS);
    ws.onopen = () => {
      if (this.ws !== ws) return;
      this.attempts = 0;
      this.pinged = false;
      this.lastHeard = this.now();
      this.sendJson({
        type: "hello",
        clientVersion: CLIENT_VERSION,
        token,
        headphones: this.headphones,
        direct: this.deps.direct !== undefined,
        resume: this.deps.resume?.() ?? false,
      });
      this.handlers.onOpen();
    };
    ws.onmessage = (event: MessageEvent) => {
      if (this.ws !== ws) return;
      this.lastHeard = this.now();
      this.onMessage(event.data);
    };
    ws.onclose = (event: CloseEvent) => {
      if (this.ws === ws) this.onClose(event.code);
    };
  }

  /** Connect, and keep retrying on failure (never throws). */
  start(headphones: boolean): Promise<void> {
    return this.connect(headphones).catch(() => this.onClose(1006));
  }

  get isConnecting(): boolean {
    return !this.stopped && !this.isOpen;
  }

  /** The page is back (screen unlocked, network up): if a connection is wanted and missing,
   * try now instead of waiting for the next retry. */
  wake(): void {
    if (this.stopped || this.isOpen) return;
    this.attempts = 0;
    if (this.ws) this.drop(this.ws);
    void this.connect(this.headphones).catch(() => this.onClose(1006));
  }

  /**
   * Forget a socket without telling anyone (its late events are ignored). `code` tells the
   * server why: DEAD_CLOSE (silent or stuck: a drop, its lesson waits for the next socket) or
   * NOT_NEEDED (let go on purpose: a lesson on it ends).
   */
  private drop(ws: WebSocket, code: number = DEAD_CLOSE): void {
    this.deps.direct?.close(); // it belongs to this connection
    ws.onopen = ws.onmessage = ws.onclose = null;
    try {
      ws.close(code);
    } catch {
      // already closed
    }
    if (this.ws === ws) this.ws = null;
  }

  get isOpen(): boolean {
    return this.ws?.readyState === WebSocket.OPEN;
  }

  sendJson(msg: ClientJson): void {
    if (!this.isOpen) return;
    const text = JSON.stringify(msg);
    if (!SOCKET_ONLY.has(msg.type) && this.deps.direct?.sendText(text)) return;
    this.ws?.send(text);
  }

  sendBinary(frame: ArrayBuffer): void {
    if (!this.isOpen) return;
    if (this.deps.direct?.sendFrame(frame)) return;
    this.ws?.send(frame);
  }

  /** Not needed any more: close quietly, no retry, no "connection lost". */
  close(): void {
    this.stopped = true;
    this.generation += 1;
    if (this.ws) this.drop(this.ws, NOT_NEEDED);
  }

  private now(): number {
    return (this.deps.now ?? (() => performance.now()))();
  }

  private onPing(): void {
    this.sendJson({ type: "pong" });
    if (this.pinged || !this.ws) return;
    this.pinged = true; // this server pings: from now on its silence means a dead socket
    this.watch(this.ws);
  }

  /** Every few seconds while this socket is the current one: is it still heard? */
  private watch(ws: WebSocket): void {
    this.deps.schedule(() => {
      if (this.ws !== ws) return; // replaced or closed meanwhile
      if (this.now() - this.lastHeard < SILENT_MS) {
        this.watch(ws);
        return;
      }
      this.deps.schedule(() => {
        if (this.ws !== ws) return;
        if (this.now() - this.lastHeard < SILENT_MS) {
          this.watch(ws); // what waited behind a thawed page came after all
          return;
        }
        this.drop(ws); // it never closed by itself: give it up and connect anew
        this.onClose(1006);
      }, SILENT_CONFIRM_MS);
    }, SILENT_CHECK_MS);
  }

  private onMessage(data: unknown): void {
    if (typeof data === "string") {
      const msg = parseServerJson(data);
      if (msg?.type === "ping") this.onPing();
      else if (msg) this.handlers.onJson(msg);
      else this.handlers.onBadMessage();
      return;
    }
    if (data instanceof ArrayBuffer) {
      const audio = parseSpeechAudio(data);
      if (audio) this.audio.push(audio, "socket");
      else this.handlers.onBadMessage();
    }
  }

  private onClose(code: number): void {
    this.ws = null;
    this.audio.reset(); // a new connection: what was on its way is gone
    this.deps.direct?.close(); // it belongs to this connection
    const delay = RECONNECT_DELAYS_MS[Math.min(this.attempts, RECONNECT_DELAYS_MS.length - 1)];
    const willRetry = !this.stopped && !PERMANENT_CLOSE.has(code);
    this.handlers.onClose(code, willRetry);
    if (!willRetry) return;
    this.attempts += 1;
    const mine = this.generation;
    this.deps.schedule(() => {
      if (this.stopped || mine !== this.generation) return; // woken or closed meanwhile
      void this.connect(this.headphones).catch(() => this.onClose(1006));
    }, delay ?? 1000);
  }
}
