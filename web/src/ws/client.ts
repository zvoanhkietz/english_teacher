/** WebSocket client: hello handshake, JSON + binary framing, reconnect with backoff. */
import { CLIENT_VERSION, RECONNECT_DELAYS_MS } from "../config";
import {
  type ClientJson,
  parseServerJson,
  parseSpeechAudio,
  type ServerJson,
  type SpeechAudio,
} from "../protocol";

export interface SocketHandlers {
  onOpen: () => void;
  onClose: (code: number, willRetry: boolean) => void;
  onJson: (msg: ServerJson) => void;
  onAudio: (audio: SpeechAudio) => void;
  onBadMessage: () => void;
}

export interface SocketDeps {
  readonly createSocket: (url: string) => WebSocket;
  readonly fetchToken: () => Promise<string>;
  readonly schedule: (fn: () => void, ms: number) => void;
}

/** Close codes the server uses for permanent refusals: never retry those. */
const PERMANENT_CLOSE = new Set([4403]); // not allowed: trying again cannot help

export class TutorSocket {
  private ws: WebSocket | null = null;
  private attempts = 0;
  private stopped = false;
  private headphones = false;

  constructor(
    private readonly url: string,
    private readonly handlers: SocketHandlers,
    private readonly deps: SocketDeps,
  ) {}

  async connect(headphones: boolean): Promise<void> {
    this.headphones = headphones;
    this.stopped = false;
    const token = await this.deps.fetchToken();
    const ws = this.deps.createSocket(this.url);
    ws.binaryType = "arraybuffer";
    this.ws = ws;
    ws.onopen = () => {
      this.attempts = 0;
      this.sendJson({
        type: "hello",
        clientVersion: CLIENT_VERSION,
        token,
        headphones: this.headphones,
      });
      this.handlers.onOpen();
    };
    ws.onmessage = (event: MessageEvent) => this.onMessage(event.data);
    ws.onclose = (event: CloseEvent) => this.onClose(event.code);
  }

  get isOpen(): boolean {
    return this.ws?.readyState === WebSocket.OPEN;
  }

  sendJson(msg: ClientJson): void {
    if (this.isOpen) this.ws?.send(JSON.stringify(msg));
  }

  sendBinary(frame: ArrayBuffer): void {
    if (this.isOpen) this.ws?.send(frame);
  }

  close(): void {
    this.stopped = true;
    this.ws?.close();
  }

  private onMessage(data: unknown): void {
    if (typeof data === "string") {
      const msg = parseServerJson(data);
      if (msg) this.handlers.onJson(msg);
      else this.handlers.onBadMessage();
      return;
    }
    if (data instanceof ArrayBuffer) {
      const audio = parseSpeechAudio(data);
      if (audio) this.handlers.onAudio(audio);
      else this.handlers.onBadMessage();
    }
  }

  private onClose(code: number): void {
    this.ws = null;
    const delay = RECONNECT_DELAYS_MS[Math.min(this.attempts, RECONNECT_DELAYS_MS.length - 1)];
    const willRetry = !this.stopped && !PERMANENT_CLOSE.has(code);
    this.handlers.onClose(code, willRetry);
    if (!willRetry) return;
    this.attempts += 1;
    this.deps.schedule(() => {
      if (!this.stopped) void this.connect(this.headphones).catch(() => this.onClose(1006));
    }, delay ?? 1000);
  }
}
