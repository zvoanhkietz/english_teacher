import { describe, expect, it, vi } from "vitest";
import { DirectLink, GATHER_MS, PIECE_BYTES, roadOf, SOCKET_ROAD } from "../../src/ws/direct-link";

class FakeChannel {
  readyState: "connecting" | "open" | "closed" = "connecting";
  binaryType = "";
  sent: (string | Uint8Array)[] = [];
  onopen: (() => void) | null = null;
  onclose: (() => void) | null = null;
  failAfter = Number.POSITIVE_INFINITY;
  send(data: string | Uint8Array): void {
    if (this.sent.length >= this.failAfter) throw new Error("closing");
    this.sent.push(data);
  }
  open(): void {
    this.readyState = "open";
    this.onopen?.();
  }
  shut(): void {
    this.readyState = "closed";
    this.onclose?.();
  }
}

class FakePeer {
  iceGatheringState: "new" | "gathering" | "complete" = "complete";
  localDescription: { sdp: string } | null = null;
  remote: { type: string; sdp: string } | null = null;
  ondatachannel: ((e: { channel: FakeChannel }) => void) | null = null;
  onicegatheringstatechange: (() => void) | null = null;
  closed = false;
  stats: Record<string, unknown>[] = [
    {
      id: "p",
      type: "candidate-pair",
      nominated: true,
      state: "succeeded",
      remoteCandidateId: "r",
    },
    { id: "r", type: "remote-candidate", candidateType: "host", address: "192.168.0.10" },
  ];
  async setRemoteDescription(d: { type: string; sdp: string }): Promise<void> {
    if (d.sdp === "bad") throw new Error("bad offer");
    this.remote = d;
  }
  async createAnswer(): Promise<{ type: string; sdp: string }> {
    return { type: "answer", sdp: "the answer" };
  }
  async setLocalDescription(d: { sdp: string }): Promise<void> {
    this.localDescription = d;
  }
  async getStats(): Promise<{ forEach: (fn: (s: Record<string, unknown>) => void) => void }> {
    return { forEach: (fn) => this.stats.forEach(fn) };
  }
  close(): void {
    this.closed = true;
  }
}

function setup() {
  const peers: FakePeer[] = [];
  const stuns: (readonly string[])[] = [];
  const answer = vi.fn();
  const changed = vi.fn();
  const timers: (() => void)[] = [];
  const link = new DirectLink({
    createPeer: (stun) => {
      stuns.push(stun);
      const peer = new FakePeer();
      peers.push(peer);
      return peer as unknown as RTCPeerConnection;
    },
    answer,
    changed,
    after: (ms, run) => {
      expect(ms).toBe(GATHER_MS);
      timers.push(run);
    },
  });
  const settle = () => new Promise<void>((resolve) => setTimeout(resolve, 0));
  const opened = async (peer = peers[0] as FakePeer) => {
    const channel = new FakeChannel();
    peer.ondatachannel?.({ channel });
    channel.open();
    await settle();
    return channel;
  };
  return { link, peers, stuns, answer, changed, timers, settle, opened };
}

function pieces(channel: FakeChannel) {
  return channel.sent
    .filter((d): d is Uint8Array => typeof d !== "string")
    .map((d) => {
      const view = new DataView(d.buffer, d.byteOffset, d.byteLength);
      return { id: view.getUint32(0, true), last: view.getUint32(4, true), bytes: d.length - 8 };
    });
}

describe("DirectLink", () => {
  it("answers the server's offer with this device's side", async () => {
    const { link, peers, stuns, answer } = setup();
    await link.accept("the offer", ["stun:a"]);
    expect(stuns).toEqual([["stun:a"]]);
    expect(peers[0]?.remote).toEqual({ type: "offer", sdp: "the offer" });
    expect(answer).toHaveBeenCalledWith("the answer");
    expect(link.open).toBe(false); // not until the channel opens
    expect(link.sendText("x")).toBe(false);
  });

  it("carries messages once its channel is open, and says which road it took", async () => {
    const { link, changed, opened } = setup();
    await link.accept("the offer", []);
    const channel = await opened();
    expect(link.open).toBe(true);
    expect(changed).toHaveBeenLastCalledWith("direct host/v4");
    expect(link.sendText('{"type":"speech.started"}')).toBe(true);
    expect(channel.sent).toEqual(['{"type":"speech.started"}']);
    expect(channel.binaryType).toBe("arraybuffer");
  });

  it("sends a frame in numbered pieces, the last one marked", async () => {
    const { link, opened } = setup();
    await link.accept("the offer", []);
    const channel = await opened();
    expect(link.sendFrame(new ArrayBuffer(PIECE_BYTES * 2 + 5))).toBe(true);
    expect(link.sendFrame(new ArrayBuffer(10))).toBe(true);
    expect(pieces(channel)).toEqual([
      { id: 1, last: 0, bytes: PIECE_BYTES },
      { id: 1, last: 0, bytes: PIECE_BYTES },
      { id: 1, last: 1, bytes: 5 },
      { id: 2, last: 1, bytes: 10 },
    ]);
  });

  it("gives a frame back to the socket when the channel fails under it", async () => {
    const { link, opened } = setup();
    await link.accept("the offer", []);
    const channel = await opened();
    channel.failAfter = 1;
    expect(link.sendFrame(new ArrayBuffer(PIECE_BYTES * 3))).toBe(false);
  });

  it("falls back to the socket when the channel closes", async () => {
    const { link, changed, opened } = setup();
    await link.accept("the offer", []);
    const channel = await opened();
    channel.shut();
    expect(link.open).toBe(false);
    expect(link.road).toBe(SOCKET_ROAD);
    expect(changed).toHaveBeenLastCalledWith(SOCKET_ROAD);
    expect(link.sendFrame(new ArrayBuffer(4))).toBe(false);
  });

  it("does not wait for ever for this device's addresses", async () => {
    const { link, peers, answer, timers, settle } = setup();
    const accepting = link.accept("the offer", []);
    await settle();
    // the first peer was made before we could mark it: make gathering slow on a second offer
    await accepting;
    answer.mockClear();
    const second = link.accept("another offer", []);
    const peer = peers[1] as FakePeer;
    peer.iceGatheringState = "gathering";
    await settle();
    expect(answer).not.toHaveBeenCalled();
    timers.at(-1)?.();
    await second;
    expect(answer).toHaveBeenCalledWith("the answer");
  });

  it("a newer offer replaces the connection; a bad one only costs the direct path", async () => {
    const { link, peers, answer } = setup();
    await link.accept("the offer", []);
    await link.accept("a newer offer", []);
    expect(peers[0]?.closed).toBe(true);
    answer.mockClear();
    await link.accept("bad", []);
    expect(answer).not.toHaveBeenCalled();
    expect(link.open).toBe(false);
  });
});

describe("roadOf", () => {
  it("names the kind of address pair, and falls back when it cannot tell", async () => {
    const peer = new FakePeer();
    peer.stats[1] = {
      id: "r",
      type: "remote-candidate",
      candidateType: "srflx",
      address: "2001:db8::1",
    };
    expect(await roadOf(peer as unknown as RTCPeerConnection)).toBe("direct srflx/v6");
    peer.stats = [];
    expect(await roadOf(peer as unknown as RTCPeerConnection)).toBe("direct");
  });
});
