import { describe, expect, it } from "vitest";
import {
  decodeBinary,
  encodeBinary,
  MAX_HEADER_BYTES,
  opusUtteranceFrame,
  parseServerJson,
  parseSpeechAudio,
  utteranceFrame,
} from "../../src/protocol";

describe("binary codec", () => {
  it("round-trips header and payload", () => {
    const payload = new Uint8Array([1, 2, 3]).buffer;
    const frame = encodeBinary({ type: "x", n: "ổ" }, payload);
    const { header, payload: out } = decodeBinary(frame);
    expect(header).toEqual({ type: "x", n: "ổ" });
    expect([...new Uint8Array(out)]).toEqual([1, 2, 3]);
  });

  it("uses a little-endian u32 header length (same as the server)", () => {
    const frame = new Uint8Array(encodeBinary({}, new ArrayBuffer(0)));
    expect([...frame.slice(0, 4)]).toEqual([2, 0, 0, 0]);
  });

  it("rejects short or inconsistent frames", () => {
    expect(() => decodeBinary(new ArrayBuffer(2))).toThrow();
    const bad = new Uint8Array(8);
    new DataView(bad.buffer).setUint32(0, 100, true);
    expect(() => decodeBinary(bad.buffer)).toThrow();
    const huge = new Uint8Array(8);
    new DataView(huge.buffer).setUint32(0, MAX_HEADER_BYTES + 1, true);
    expect(() => decodeBinary(huge.buffer)).toThrow();
    expect(() => encodeBinary({ x: "a".repeat(MAX_HEADER_BYTES) }, new ArrayBuffer(0))).toThrow();
  });

  it("encodes utterances as float32 at 16 kHz", () => {
    const frame = utteranceFrame("u1", new Float32Array([0.5, -0.25]));
    const { header, payload } = decodeBinary(frame);
    expect(header).toEqual({
      type: "utterance.audio",
      utteranceId: "u1",
      sampleRate: 16000,
      overlap: false,
    });
    expect([...new Float32Array(payload)]).toEqual([0.5, -0.25]);
  });

  it("marks a compressed utterance so the server decodes it", () => {
    const ogg = new Uint8Array(new ArrayBuffer(16), 4, 3); // a view inside a larger buffer
    ogg.set([1, 2, 3]);
    const { header, payload } = decodeBinary(opusUtteranceFrame("u1", ogg, true));
    expect(header).toEqual({
      type: "utterance.audio",
      utteranceId: "u1",
      sampleRate: 16000,
      overlap: true,
      codec: "opus",
    });
    expect([...new Uint8Array(payload)]).toEqual([1, 2, 3]);
  });

  it("reads the server's word that a recording arrived", () => {
    expect(parseServerJson('{"type":"utterance.received","utteranceId":"u1","ok":false}')).toEqual({
      type: "utterance.received",
      utteranceId: "u1",
      ok: false,
    });
  });
});

describe("speech audio", () => {
  const header = {
    type: "speech.audio",
    turnId: 2,
    segmentId: 0,
    seq: 0,
    sampleRate: 24000,
    last: true,
    words: ["hi"],
    wtimes: [0],
    wdurations: [200],
  };

  it("parses PCM16 frames", () => {
    const audio = parseSpeechAudio(encodeBinary(header, new Int16Array([1, -1]).buffer));
    expect(audio?.header.turnId).toBe(2);
    expect([...(audio?.pcm16 ?? [])]).toEqual([1, -1]);
  });

  it("rejects odd payloads and bad headers", () => {
    expect(parseSpeechAudio(encodeBinary(header, new Uint8Array(3).buffer))).toBeNull();
    expect(parseSpeechAudio(encodeBinary({ type: "speech.audio" }, new ArrayBuffer(0)))).toBeNull();
    expect(parseSpeechAudio(new ArrayBuffer(1))).toBeNull();
  });
});

describe("server json", () => {
  it("accepts known messages", () => {
    expect(parseServerJson('{"type":"state","state":"listening"}')).toEqual({
      type: "state",
      state: "listening",
    });
    expect(parseServerJson('{"type":"metrics","turnId":1,"e2eMs":900,"sttMs":null}')).toMatchObject(
      {
        e2eMs: 900,
      },
    );
  });

  it("rejects unknown or malformed messages", () => {
    expect(parseServerJson('{"type":"nope"}')).toBeNull();
    expect(parseServerJson('{"type":"state","state":"dancing"}')).toBeNull();
    expect(parseServerJson("{not json")).toBeNull();
  });
});
