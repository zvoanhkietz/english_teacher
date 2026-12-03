import { describe, expect, it } from "vitest";
import type { SpeechAudio } from "../../src/protocol";
import { AudioOrder, DUPLICATE_MS, GAP_WAIT_MS, type Road } from "../../src/ws/audio-order";

function audio(turnId: number, order: number | null, extra: Partial<SpeechAudio["header"]> = {}) {
  return {
    header: {
      type: "speech.audio",
      turnId,
      segmentId: 0,
      seq: order ?? 0,
      sampleRate: 24000,
      last: false,
      lang: "en",
      words: [],
      wtimes: [],
      wdurations: [],
      cue: false,
      order,
      ...extra,
    },
    pcm16: new Int16Array(4),
  } as SpeechAudio;
}

function setup() {
  const played: string[] = [];
  const timers: { at: number; run: () => void }[] = [];
  let now = 0;
  const gate = new AudioOrder(
    (a, via) => played.push(`${a.header.turnId}.${a.header.order ?? `c${a.header.seq}`}@${via}`),
    (ms, run) => timers.push({ at: now + ms, run }),
    () => now,
  );
  const advance = (ms: number) => {
    now += ms;
    for (const t of timers.splice(0)) {
      if (t.at <= now) t.run();
      else timers.push(t);
    }
  };
  const push = (a: SpeechAudio, via: Road) => gate.push(a, via);
  return { gate, played, push, advance };
}

describe("her audio by two roads: each piece once, in order", () => {
  it("plays whichever copy comes first, and drops the other", () => {
    const { push, played } = setup();
    push(audio(1, 0), "direct");
    push(audio(1, 1), "direct");
    push(audio(1, 0), "socket");
    push(audio(1, 1), "socket");
    push(audio(1, 2), "socket"); // the direct path was slow for this one
    push(audio(1, 2), "direct");
    expect(played).toEqual(["1.0@direct", "1.1@direct", "1.2@socket"]);
  });

  it("a piece that came early waits for the one before it", () => {
    const { push, played } = setup();
    push(audio(1, 0), "direct");
    push(audio(1, 2), "direct"); // 1 lost on the direct path
    expect(played).toEqual(["1.0@direct"]);
    push(audio(1, 1), "socket"); // the socket's copy
    expect(played).toEqual(["1.0@direct", "1.1@socket", "1.2@direct"]);
  });

  it("never stalls a turn: a piece missing on both roads is not waited for long", () => {
    const { push, played, advance } = setup();
    push(audio(1, 0), "direct");
    push(audio(1, 2), "direct");
    push(audio(1, 3), "socket");
    advance(GAP_WAIT_MS - 1);
    expect(played).toEqual(["1.0@direct"]);
    advance(1);
    expect(played).toEqual(["1.0@direct", "1.2@direct", "1.3@socket"]);
    push(audio(1, 1), "socket"); // too late: dropped
    expect(played).toHaveLength(3);
  });

  it("a new turn starts over; a piece of an older turn is passed on (the queue drops it)", () => {
    const { push, played } = setup();
    push(audio(1, 0), "direct");
    push(audio(2, 0), "direct");
    push(audio(1, 1), "socket");
    push(audio(2, 0), "socket");
    expect(played).toEqual(["1.0@direct", "2.0@direct", "1.1@socket"]);
  });

  it("a new lesson numbers her turns from 1 again", () => {
    const { gate, push, played } = setup();
    push(audio(5, 0), "socket");
    gate.reset();
    push(audio(1, 0), "socket");
    push(audio(1, 1), "socket");
    expect(played).toEqual(["5.0@socket", "1.0@socket", "1.1@socket"]);
  });

  it("an unnumbered piece (a cue) is passed on once; the same cue said later is played again", () => {
    const { push, played, advance } = setup();
    const cue = audio(3, null, { cue: true, segmentId: 9999, seq: 0 });
    push(cue, "direct");
    push(cue, "socket"); // the other road's copy
    expect(played).toEqual(["3.c0@direct"]);
    advance(DUPLICATE_MS);
    push(cue, "socket"); // "Go on." again, later in the same turn
    expect(played).toEqual(["3.c0@direct", "3.c0@socket"]);
  });
});
