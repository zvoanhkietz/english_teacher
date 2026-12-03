import { describe, expect, it, vi } from "vitest";
import { BargeInController } from "../../src/audio/barge-in";
import { type AudioOut, SpeechQueue } from "../../src/audio/speech-queue";
import {
  DUCK_GAIN,
  POST_PLAYBACK_GUARD_MS,
  VAD_LISTENING,
  VAD_TEACHER_SPEAKING_SPEAKERS,
} from "../../src/config";
import type { ClientJson, SpeechAudio } from "../../src/protocol";

class FakeOut implements AudioOut {
  readonly ended: (() => void)[] = [];
  stopped = 0;
  gains: number[] = [];
  t = 0;
  enqueue(audio: SpeechAudio, onEnded: () => void): void {
    if (audio.pcm16.length === 0) queueMicrotask(onEnded);
    else this.ended.push(onEnded);
  }
  stopAll(): void {
    this.stopped += 1;
    this.ended.length = 0;
  }
  setGain(g: number): void {
    this.gains.push(g);
  }
  playedMsSince(start: number): number {
    return (this.t - start) * 1000;
  }
  now(): number {
    return this.t;
  }
  finishNext(): void {
    this.ended.shift()?.();
  }
}

function audio(turnId: number, segmentId: number, last: boolean, samples = 10): SpeechAudio {
  return {
    header: {
      type: "speech.audio",
      turnId,
      segmentId,
      seq: 0,
      sampleRate: 24000,
      last,
      lang: "en",
      words: [],
      wtimes: [],
      cue: false,
      wdurations: [],
      order: null,
    },
    pcm16: new Int16Array(samples),
  };
}

function setup() {
  const out = new FakeOut();
  const sent: ClientJson[] = [];
  const playing: boolean[] = [];
  const started: string[] = [];
  const queue = new SpeechQueue(
    out,
    (m) => sent.push(m),
    (p) => playing.push(p),
    (t, seg) => started.push(`${t}:${seg}`),
  );
  return { out, sent, playing, queue, started };
}

describe("SpeechQueue", () => {
  it("reports segment end and idle once all chunks played", () => {
    const { out, sent, playing, queue } = setup();
    queue.push(audio(1, 0, false));
    queue.push(audio(1, 0, true));
    queue.push(audio(1, 1, true));
    expect(queue.playing).toBe(true);
    out.finishNext();
    out.finishNext();
    expect(sent).toEqual([{ type: "playback.segment_end", turnId: 1, segmentId: 0 }]);
    out.finishNext();
    expect(sent.slice(1)).toEqual([
      { type: "playback.segment_end", turnId: 1, segmentId: 1 },
      { type: "playback.idle", turnId: 1 },
    ]);
    expect(playing).toEqual([true, false]);
  });

  it("tells when each segment starts to be heard (for gestures in time with words)", () => {
    const { out, queue, started } = setup();
    queue.push(audio(1, 0, true));
    queue.push(audio(1, 1, true));
    expect(started).toEqual(["1:0"]);
    out.finishNext(); // segment 0 done: segment 1 is heard now
    expect(started).toEqual(["1:0", "1:1"]);
    out.finishNext();
    expect(started).toEqual(["1:0", "1:1"]);
  });

  it("drops audio from older turns", () => {
    const { out, queue } = setup();
    queue.push(audio(2, 0, true));
    queue.push(audio(1, 0, true));
    expect(out.ended).toHaveLength(1);
  });

  it("barge-in stops playback, reports position and ignores the rest of the turn", () => {
    const { out, sent, playing, queue } = setup();
    queue.push(audio(3, 1, false));
    out.t = 0.4;
    queue.bargeIn();
    expect(out.stopped).toBe(1);
    expect(sent).toEqual([{ type: "barge_in", turnId: 3, segmentId: 1, playedMs: 400 }]);
    expect(playing).toEqual([true, false]);
    queue.push(audio(3, 2, true));
    expect(out.ended).toHaveLength(0);
    queue.push(audio(4, 0, true));
    expect(out.ended).toHaveLength(1);
  });

  it("a new turn stops leftover audio of the old turn and still reports idle", () => {
    const { out, sent, playing, queue } = setup();
    queue.push(audio(1, 0, false));
    queue.push(audio(1, 0, false));
    const staleEnd = out.ended[0];
    queue.push(audio(2, 0, true));
    expect(out.stopped).toBe(1);
    staleEnd?.(); // a stale callback must not disturb the new turn
    out.finishNext();
    out.finishNext();
    expect(sent.at(-1)).toEqual({ type: "playback.idle", turnId: 2 });
    expect(playing.at(-1)).toBe(false);
  });

  it("barge-in with nothing playing is a no-op", () => {
    const { sent, queue } = setup();
    queue.bargeIn();
    expect(sent).toEqual([]);
  });

  it("empty last chunk still closes the segment", async () => {
    const { sent, queue } = setup();
    queue.push(audio(1, 0, true, 0));
    await Promise.resolve();
    expect(sent.map((m) => m.type)).toEqual(["playback.segment_end", "playback.idle"]);
  });

  it("startLesson accepts turn 1 again", () => {
    const { out, queue } = setup();
    queue.push(audio(5, 0, true));
    queue.startLesson();
    queue.push(audio(1, 0, true));
    expect(out.ended).toHaveLength(1);
    expect(queue.activeTurn).toBe(1);
  });
});

function controller(opts: { playing?: boolean; headphones?: boolean } = {}) {
  let playing = opts.playing ?? false;
  let now = 10_000;
  const deps = {
    isPlaying: () => playing,
    bargeIn: vi.fn(),
    setGain: vi.fn(),
    setVad: vi.fn(),
    send: vi.fn(),
    now: () => now,
    headphones: () => opts.headphones ?? false,
  };
  const c = new BargeInController(deps);
  return {
    c,
    deps,
    setPlaying: (p: boolean) => {
      playing = p;
      c.onPlayingChange(p);
    },
    advance: (ms: number) => {
      now += ms;
    },
  };
}

describe("BargeInController", () => {
  it("normal speech when teacher is silent", () => {
    const { c, deps } = controller();
    c.onSpeechStart();
    c.onSpeechRealStart();
    expect(deps.send).toHaveBeenCalledWith({ type: "speech.started" });
    c.onSpeechEnd();
    expect(deps.bargeIn).not.toHaveBeenCalled();
  });

  it("raises VAD thresholds on speakers while the teacher talks", () => {
    const { deps, setPlaying } = controller();
    setPlaying(true);
    expect(deps.setVad).toHaveBeenLastCalledWith(VAD_TEACHER_SPEAKING_SPEAKERS);
    setPlaying(false);
    expect(deps.setVad).toHaveBeenLastCalledWith(VAD_LISTENING);
  });

  it("keeps normal thresholds with headphones", () => {
    const { deps, setPlaying } = controller({ headphones: true });
    setPlaying(true);
    expect(deps.setVad).toHaveBeenLastCalledWith(VAD_LISTENING);
  });

  it("ducks over the teacher and waits for the server to confirm real words", () => {
    const { c, deps } = controller({ playing: true });
    c.onSpeechStart();
    expect(deps.setGain).toHaveBeenLastCalledWith(DUCK_GAIN);
    c.onSpeechRealStart();
    expect(deps.bargeIn).not.toHaveBeenCalled(); // may be her own echo
    c.onSpeechEnd();
    expect(c.lastOverlap).toBe(true);
    c.confirm();
    expect(deps.bargeIn).toHaveBeenCalledOnce();
  });

  it("speech while the teacher is silent is not an overlap", () => {
    const { c } = controller();
    c.onSpeechStart();
    c.onSpeechRealStart();
    c.onSpeechEnd();
    expect(c.lastOverlap).toBe(false);
  });

  it("restores volume on misfire", () => {
    const { c, deps } = controller({ playing: true });
    c.onSpeechStart();
    c.onMisfire();
    expect(deps.setGain).toHaveBeenLastCalledWith(1);
    expect(deps.bargeIn).not.toHaveBeenCalled();
  });

  it("sends speech that starts right after the teacher stopped, marked for the echo check", () => {
    const { c, deps, setPlaying, advance } = controller();
    setPlaying(true);
    setPlaying(false);
    advance(POST_PLAYBACK_GUARD_MS - 100);
    c.onSpeechStart();
    c.onSpeechRealStart();
    expect(deps.send).toHaveBeenCalledWith({ type: "speech.started" });
    c.onSpeechEnd(); // an answer given at once is sent, not lost
    expect(c.lastOverlap).toBe(true); // the server compares it with her words
    advance(1000);
    c.onSpeechStart();
    c.onSpeechRealStart();
    c.onSpeechEnd();
    expect(c.lastOverlap).toBe(false);
  });
});
