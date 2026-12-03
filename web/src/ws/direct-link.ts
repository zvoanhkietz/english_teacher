/**
 * A direct path to the teacher's computer for everything this device sends, and for her audio
 * coming back (the socket brings a copy too: ws/audio-order.ts plays whichever comes first).
 *
 * The page and the socket come through Cloudflare, and on some networks that road loses a
 * third of the packets (Viettel, measured 2026-12-02): an answer took 6-27 s to arrive. So the
 * server offers a peer connection (WebRTC). Once its channel is open, the socket hands it every
 * message it would send; they then travel straight to that computer, over the home network or
 * the internet. If the channel never opens, or closes, the socket carries them as before.
 */

/** A frame goes in pieces (a channel message has a size limit): `u32 id | u32 last | bytes`. */
export const PIECE_BYTES = 16000;
const PIECE_HEAD = 8;
/** Collecting this device's addresses usually takes well under a second: do not wait longer. */
export const GATHER_MS = 2000;
/** Not open this long after answering: it will not open; say why in the lesson journal. */
export const OPEN_WAIT_MS = 8000;
/** A frame coming down is never larger than this (the server's frame limit, with room). */
export const MAX_FRAME_BYTES = 8 * 1024 * 1024;

/** The kinds of address a description offers: "host2+srflx1" ("none" when there is none). */
export function candidateKinds(sdp: string | undefined): string {
  const counts = new Map<string, number>();
  for (const line of (sdp ?? "").split(/\r?\n/)) {
    const kind = line.startsWith("a=candidate:") ? / typ (\w+)/.exec(line)?.[1] : undefined;
    if (kind) counts.set(kind, (counts.get(kind) ?? 0) + 1);
  }
  return (
    [...counts.entries()]
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([k, n]) => `${k}${n}`)
      .join("+") || "none"
  );
}

/** Puts a frame that came down in pieces back together (pieces arrive in order). */
export class FrameAssembler {
  private id: number | null = null;
  private parts: Uint8Array[] = [];
  private size = 0;

  /** The whole frame when this was its last piece, else null (also for a malformed piece). */
  add(piece: Uint8Array): ArrayBuffer | null {
    if (piece.byteLength < PIECE_HEAD) return null;
    const view = new DataView(piece.buffer, piece.byteOffset, piece.byteLength);
    const id = view.getUint32(0, true);
    const last = view.getUint32(4, true) === 1;
    if (id !== this.id) {
      this.id = id; // a new frame (an unfinished one before it was abandoned)
      this.parts = [];
      this.size = 0;
    }
    const body = piece.subarray(PIECE_HEAD);
    this.size += body.byteLength;
    if (this.size > MAX_FRAME_BYTES) {
      this.id = null;
      this.parts = [];
      this.size = 0;
      return null;
    }
    this.parts.push(body);
    if (!last) return null;
    const frame = new Uint8Array(this.size);
    let at = 0;
    for (const part of this.parts) {
      frame.set(part, at);
      at += part.byteLength;
    }
    this.id = null;
    this.parts = [];
    this.size = 0;
    return frame.buffer;
  }
}

/** What the socket needs from the direct path. */
export interface DirectChannel {
  readonly open: boolean;
  /** false: not sent (the path is not open), use the socket. */
  sendText(text: string): boolean;
  sendFrame(frame: ArrayBuffer): boolean;
  close(): void;
}

/** A TURN relay from the server's offer (credentials good for a short while). */
export interface Relay {
  readonly urls: readonly string[];
  readonly username: string | null;
  readonly credential: string | null;
}

/** The ICE servers for a peer connection: the STUN servers, then the relays. */
export function iceServers(stun: readonly string[], relays: readonly Relay[] = []): RTCIceServer[] {
  return [
    ...(stun.length ? [{ urls: [...stun] }] : []),
    ...relays.map((r) => ({
      urls: [...r.urls],
      ...(r.username ? { username: r.username } : {}),
      ...(r.credential ? { credential: r.credential } : {}),
    })),
  ];
}

export interface DirectDeps {
  readonly createPeer: (stun: readonly string[], relays?: readonly Relay[]) => RTCPeerConnection;
  /** Send this device's side of the connection back to the server. */
  readonly answer: (sdp: string) => void;
  /** The road in use changed: "direct host/v4", "direct srflx/v6"... or "socket". */
  readonly changed: (road: string) => void;
  readonly after?: (ms: number, run: () => void) => void;
  /** A frame of her audio that came down this path. */
  readonly received?: (frame: ArrayBuffer) => void;
}

export const SOCKET_ROAD = "socket";

/** Which address pair the connection settled on, e.g. "direct host/v4" (home network). */
export async function roadOf(pc: RTCPeerConnection): Promise<string> {
  try {
    const stats = await pc.getStats();
    const all: Record<string, unknown>[] = [];
    stats.forEach((entry: Record<string, unknown>) => {
      all.push(entry);
    });
    const pair = all.find(
      (s) => s.type === "candidate-pair" && s.nominated === true && s.state === "succeeded",
    );
    const remote = all.find((s) => pair && s.id === pair.remoteCandidateId);
    if (!remote) return "direct";
    const family = String(remote.address ?? "").includes(":") ? "v6" : "v4";
    return `direct ${String(remote.candidateType ?? "?")}/${family}`;
  } catch {
    return "direct";
  }
}

export class DirectLink implements DirectChannel {
  private pc: RTCPeerConnection | null = null;
  private channel: RTCDataChannel | null = null;
  private nextId = 1;
  /** The road messages take right now. */
  road = SOCKET_ROAD;
  /** Why the path did not open, for the lesson journal: "ice:failed,local:host2,remote:host3". */
  failure: string | null = null;
  private readonly pieces = new FrameAssembler();

  constructor(private readonly deps: DirectDeps) {}

  get open(): boolean {
    return this.channel?.readyState === "open";
  }

  /** The server's offer: answer it; the channel opens a moment later, or never. */
  async accept(sdp: string, stun: readonly string[], relays: readonly Relay[] = []): Promise<void> {
    this.close();
    const pc = this.deps.createPeer(stun, relays);
    this.pc = pc;
    pc.ondatachannel = (event) => this.adopt(pc, event.channel);
    try {
      await pc.setRemoteDescription({ type: "offer", sdp });
      await pc.setLocalDescription(await pc.createAnswer());
      await this.gathered(pc);
    } catch {
      if (this.pc === pc) this.close(); // no direct path: the socket carries everything
      return;
    }
    if (this.pc !== pc) return; // replaced by a newer offer meanwhile
    const answer = pc.localDescription?.sdp;
    if (!answer) return;
    this.deps.answer(answer);
    const after = this.deps.after ?? ((ms, run) => void setTimeout(run, ms));
    after(OPEN_WAIT_MS, () => {
      if (this.pc !== pc || this.open) return;
      // the server's own addresses come in its offer: without "srflx" a device outside the
      // home network cannot reach it (it then sends everything by the socket, as before)
      this.failure = [
        `ice:${pc.iceConnectionState}`,
        `local:${candidateKinds(answer)}`,
        `remote:${candidateKinds(sdp)}`,
      ].join(",");
    });
  }

  sendText(text: string): boolean {
    const channel = this.channel;
    if (channel?.readyState !== "open") return false;
    try {
      channel.send(text);
      return true;
    } catch {
      return false;
    }
  }

  sendFrame(frame: ArrayBuffer): boolean {
    const channel = this.channel;
    if (channel?.readyState !== "open") return false;
    const bytes = new Uint8Array(frame);
    const id = this.nextId;
    this.nextId += 1;
    try {
      for (let at = 0; at === 0 || at < bytes.length; at += PIECE_BYTES) {
        const body = bytes.subarray(at, at + PIECE_BYTES);
        const piece = new Uint8Array(PIECE_HEAD + body.length);
        const view = new DataView(piece.buffer);
        view.setUint32(0, id, true);
        view.setUint32(4, at + PIECE_BYTES >= bytes.length ? 1 : 0, true);
        piece.set(body, PIECE_HEAD);
        channel.send(piece);
      }
      return true;
    } catch {
      return false; // closing under us: the socket sends the whole frame again
    }
  }

  close(): void {
    const pc = this.pc;
    this.pc = null;
    this.channel = null;
    try {
      pc?.close();
    } catch {
      // already closed
    }
    this.setRoad(SOCKET_ROAD);
  }

  private adopt(pc: RTCPeerConnection, channel: RTCDataChannel): void {
    if (this.pc !== pc) return;
    channel.binaryType = "arraybuffer";
    channel.onmessage = (event: MessageEvent) => {
      if (this.pc !== pc || !(event.data instanceof ArrayBuffer)) return;
      const frame = this.pieces.add(new Uint8Array(event.data));
      if (frame) this.deps.received?.(frame);
    };
    const opened = () => {
      if (this.pc !== pc) return;
      this.channel = channel;
      this.failure = null;
      void roadOf(pc).then((road) => {
        if (this.pc === pc && this.channel === channel) this.setRoad(road);
      });
    };
    channel.onclose = () => {
      if (this.channel === channel) this.close();
    };
    if (channel.readyState === "open") opened();
    else channel.onopen = opened;
  }

  /** Resolves once this device knows its addresses (or after `GATHER_MS`, with those it has). */
  private gathered(pc: RTCPeerConnection): Promise<void> {
    if (pc.iceGatheringState === "complete") return Promise.resolve();
    return new Promise((resolve) => {
      const after = this.deps.after ?? ((ms, run) => void setTimeout(run, ms));
      after(GATHER_MS, resolve);
      pc.onicegatheringstatechange = () => {
        if (pc.iceGatheringState === "complete") resolve();
      };
    });
  }

  private setRoad(road: string): void {
    if (road === this.road) return;
    this.road = road;
    this.deps.changed(road);
  }
}
