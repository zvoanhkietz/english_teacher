import { describe, expect, it, vi } from "vitest";
import {
  ENCODE_TIMEOUT_MS,
  type Encode,
  SLOW_UPLOAD_MS,
  UtteranceUpload,
} from "../../src/audio/utterance-upload";
import { decodeBinary } from "../../src/protocol";

const AUDIO = new Float32Array([0.5, -0.25, 0.125]);
const OGG = Uint8Array.from([79, 103, 103, 83, 1, 2, 3]);

interface Header {
  utteranceId: string;
  overlap: boolean;
  codec?: string;
}

function setup(encode?: Encode) {
  let now = 1000;
  const timers: { at: number; run: () => void }[] = [];
  const frames: { header: Header; bytes: number }[] = [];
  const report = vi.fn();
  const weak = vi.fn();
  const upload = new UtteranceUpload({
    encode,
    send: (frame) => {
      const { header, payload } = decodeBinary(frame);
      frames.push({ header: header as Header, bytes: payload.byteLength });
    },
    now: () => now,
    after: (ms, run) => timers.push({ at: now + ms, run }),
    report,
    weak,
  });
  upload.serverReadsCompressed(true);
  const advance = (ms: number) => {
    now += ms;
    for (const t of timers.splice(0).sort((a, b) => a.at - b.at)) {
      if (t.at <= now) t.run();
      else timers.push(t);
    }
  };
  const settle = () => new Promise<void>((resolve) => setTimeout(resolve, 0));
  return { upload, frames, report, weak, advance, settle };
}

describe("UtteranceUpload", () => {
  it("sends raw samples at once when there is nothing to compress with", () => {
    const { upload, frames } = setup();
    upload.push("u1", AUDIO, true);
    expect(frames).toEqual([{ header: expect.objectContaining({ utteranceId: "u1" }), bytes: 12 }]);
    expect(frames[0]?.header.overlap).toBe(true);
    expect(frames[0]?.header.codec).toBeUndefined();
  });

  it("sends the recording compressed when the browser can", async () => {
    const { upload, frames, settle } = setup(async () => OGG);
    upload.push("u1", AUDIO, false);
    await settle();
    expect(frames).toEqual([
      { header: expect.objectContaining({ utteranceId: "u1", codec: "opus" }), bytes: OGG.length },
    ]);
  });

  it("sends raw samples to a server that does not say it reads compressed recordings", () => {
    const encode = vi.fn(async () => OGG);
    const { upload, frames } = setup(encode);
    upload.serverReadsCompressed(false); // an older server
    upload.push("u1", AUDIO, false);
    expect(frames.map((f) => f.header.codec)).toEqual([undefined]);
    expect(encode).not.toHaveBeenCalled();
  });

  it("does not call the connection weak when the server never says what arrived", () => {
    const { upload, weak, advance } = setup();
    upload.serverReadsCompressed(false); // an older server
    upload.push("u1", AUDIO, false);
    advance(SLOW_UPLOAD_MS * 5);
    expect(weak).not.toHaveBeenCalled();
  });

  it("keeps the order spoken, even when a later one is compressed faster", async () => {
    const waits: (() => void)[] = [];
    const { upload, frames, settle } = setup(
      () => new Promise((resolve) => waits.push(() => resolve(OGG))),
    );
    upload.push("u1", AUDIO, false);
    upload.push("u2", AUDIO, false);
    await settle();
    expect(waits).toHaveLength(1); // the second waits for the first
    waits[0]?.();
    await settle();
    waits[1]?.();
    await settle();
    expect(frames.map((f) => f.header.utteranceId)).toEqual(["u1", "u2"]);
  });

  it("falls back to raw samples, for good, when the browser cannot compress", async () => {
    const encode = vi.fn(async () => null);
    const { upload, frames, report, settle } = setup(encode);
    upload.push("u1", AUDIO, false);
    await settle();
    upload.push("u2", AUDIO, false);
    expect(frames.map((f) => f.header.codec)).toEqual([undefined, undefined]);
    expect(encode).toHaveBeenCalledOnce();
    expect(report).toHaveBeenCalledWith("upload.raw", "why=unsupported");
  });

  it("does not wait for a compressor that hangs or fails", async () => {
    const hung = setup(() => new Promise(() => undefined));
    hung.upload.push("u1", AUDIO, false);
    await hung.settle();
    expect(hung.frames).toHaveLength(0);
    hung.advance(ENCODE_TIMEOUT_MS);
    await hung.settle();
    expect(hung.frames.map((f) => f.header.codec)).toEqual([undefined]);
    expect(hung.report).toHaveBeenCalledWith("upload.raw", "why=slow");

    const broken = setup(() => Promise.reject(new Error("no encoder")));
    broken.upload.push("u1", AUDIO, false);
    await broken.settle();
    expect(broken.frames.map((f) => f.header.codec)).toEqual([undefined]);
    expect(broken.report).toHaveBeenCalledWith("upload.raw", "why=failed");
  });

  it("writes down how long each recording was held here and how long it was on its way", async () => {
    let compressed: (ogg: Uint8Array) => void = () => undefined;
    const { upload, report, weak, advance, settle } = setup(
      () => new Promise<Uint8Array>((resolve) => (compressed = resolve)),
    );
    upload.push("u1", AUDIO, false);
    await settle();
    advance(40); // compressing
    compressed(OGG);
    await settle();
    advance(180); // on its way
    upload.received("u1", true);
    expect(report).toHaveBeenCalledWith(
      "upload",
      expect.stringMatching(/^ms=180 held=40 kb=0\.\d codec=opus$/),
    );
    expect(weak).not.toHaveBeenCalled();
  });

  it("says the connection is weak while a recording is long on its way, and when it is over", () => {
    const { upload, weak, advance } = setup();
    upload.push("u1", AUDIO, false);
    advance(SLOW_UPLOAD_MS - 1);
    expect(weak).not.toHaveBeenCalled();
    advance(1);
    expect(weak).toHaveBeenLastCalledWith(true);
    upload.push("u2", AUDIO, false);
    upload.received("u1", true);
    expect(weak).toHaveBeenCalledTimes(1); // one more is still on its way
    upload.received("u2", true);
    expect(weak).toHaveBeenLastCalledWith(false);
  });

  it("sends a recording the server could not read once more, raw, and stops compressing", async () => {
    const encode = vi.fn(async () => OGG);
    const { upload, frames, report, settle } = setup(encode);
    upload.push("u1", AUDIO, true);
    await settle();
    upload.received("u1", false);
    expect(frames.map((f) => [f.header.utteranceId, f.header.codec, f.header.overlap])).toEqual([
      ["u1", "opus", true],
      ["u1", undefined, true],
    ]);
    expect(report).toHaveBeenCalledWith("upload.raw", "why=unreadable");
    upload.push("u2", AUDIO, false);
    expect(frames.at(-1)?.header.codec).toBeUndefined();
    expect(encode).toHaveBeenCalledOnce();
  });

  it("forgets what was on its way when the lesson or the connection starts over", () => {
    const { upload, report, weak, advance } = setup();
    upload.push("u1", AUDIO, false);
    advance(SLOW_UPLOAD_MS);
    upload.reset();
    expect(weak).toHaveBeenLastCalledWith(false);
    upload.received("u1", true); // an answer to something forgotten
    expect(report).not.toHaveBeenCalled();
  });

  it("ignores an arrival it never sent", () => {
    const { upload, report } = setup();
    upload.received("nope", true);
    expect(report).not.toHaveBeenCalled();
  });
});

describe("sending what was said so far ahead (a server that transcribes previews)", () => {
  it("sends a preview marked as one, compressed like a recording, and awaits no answer", async () => {
    const { upload, frames, weak, advance, settle } = setup(async () => OGG);
    upload.serverReadsCompressed(true, true);
    expect(upload.sendsAhead).toBe(true);
    upload.pushAhead("p1", AUDIO, false);
    upload.push("u1", AUDIO, false, "p1");
    await settle();
    const [ahead, final] = frames.map(
      (f) => f.header as Header & { preview?: boolean; earlyId?: string },
    );
    expect([ahead?.utteranceId, ahead?.preview, ahead?.codec]).toEqual(["p1", true, "opus"]);
    expect([final?.utteranceId, final?.earlyId, final?.preview]).toEqual(["u1", "p1", undefined]);
    advance(SLOW_UPLOAD_MS + 1);
    expect(weak).toHaveBeenCalledTimes(1); // the recording is awaited, never the preview
  });

  it("an older server gets no preview and no mark (it would take a preview for a turn)", () => {
    const { upload, frames } = setup();
    expect(upload.sendsAhead).toBe(false);
    upload.pushAhead("p1", AUDIO, false);
    upload.push("u1", AUDIO, false, "p1");
    expect(frames.map((f) => f.header.utteranceId)).toEqual(["u1"]);
    expect((frames[0]?.header as { earlyId?: string } | undefined)?.earlyId).toBeUndefined();
  });
});
