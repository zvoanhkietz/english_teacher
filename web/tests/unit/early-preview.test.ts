import { describe, expect, it } from "vitest";
import { EarlyPreview, PREVIEW_QUIET_FRAMES, startsWith } from "../../src/audio/early-preview";
import { FRAME_MS } from "../../src/audio/end-of-speech";

/** A detector that keeps every frame since the speech began, like vad-web's buffer. */
function detector() {
  const early = new EarlyPreview();
  const frames: Float32Array[] = [];
  const sent: Float32Array[] = [];
  let n = 0;
  const feed = (probability: number, count = 1) => {
    for (let i = 0; i < count; i += 1) {
      const frame = new Float32Array([n++, probability]);
      const ahead = early.frame({ probability, isSpeech: probability >= 0.5, speaking: true }, () =>
        concat([...frames, frame]),
      );
      if (ahead) sent.push(ahead);
      frames.push(frame); // added after the callback, as the library does
    }
  };
  return { early, frames, sent, feed, recording: () => concat(frames) };
}

function concat(parts: Float32Array[]): Float32Array {
  const out = new Float32Array(parts.reduce((k, p) => k + p.length, 0));
  let at = 0;
  for (const p of parts) {
    out.set(p, at);
    at += p.length;
  }
  return out;
}

describe("sending what was said so far ahead", () => {
  it("sends once a pause of ~0.3 s, and the recording that only added silence says so", () => {
    const d = detector();
    d.feed(0.9, 20); // speech
    d.feed(0.1, PREVIEW_QUIET_FRAMES - 1);
    expect(d.sent).toHaveLength(0);
    d.feed(0.1); // ~0.3 s quiet
    expect(d.sent).toHaveLength(1);
    expect(d.sent[0]?.length).toBe(2 * (20 + PREVIEW_QUIET_FRAMES)); // all of it, this frame too
    d.feed(0.1, 18); // the detector waits on: no second preview
    expect(d.sent).toHaveLength(1);
    const info = d.early.end(d.recording());
    expect(info.sentAhead).toBe(true);
    expect(info.quietMs).toBe((PREVIEW_QUIET_FRAMES + 18) * FRAME_MS);
  });

  it("a learner who goes on, even softly, makes the preview useless; a new pause sends again", () => {
    const d = detector();
    d.feed(0.9, 20);
    d.feed(0.1, PREVIEW_QUIET_FRAMES);
    d.feed(0.4); // not speech for the detector, but not silence either: it may be a word
    d.feed(0.1, 3);
    expect(d.early.end(d.recording()).sentAhead).toBe(false);
    const again = detector();
    again.feed(0.9, 20);
    again.feed(0.1, PREVIEW_QUIET_FRAMES);
    again.feed(0.9, 10); // they went on
    again.feed(0.1, PREVIEW_QUIET_FRAMES);
    expect(again.sent).toHaveLength(2);
    expect(again.early.end(again.recording()).sentAhead).toBe(true); // the second one stands
  });

  it("sends nothing for a short sound, outside a recording, or when the audio differs", () => {
    const d = detector();
    d.feed(0.9, 3); // shorter than a recording can be
    d.feed(0.1, PREVIEW_QUIET_FRAMES + 2);
    expect(d.sent).toHaveLength(0);
    const quiet = new EarlyPreview();
    expect(
      quiet.frame(
        { probability: 0.1, isSpeech: false, speaking: false },
        () => new Float32Array(4),
      ),
    ).toBeNull();
    expect(startsWith(new Float32Array([1, 2, 3]), new Float32Array([1, 2]))).toBe(true);
    expect(startsWith(new Float32Array([1, 9, 3]), new Float32Array([1, 2]))).toBe(false);
    expect(startsWith(new Float32Array([1]), new Float32Array([1, 2]))).toBe(false);
    expect(startsWith(new Float32Array([1]), new Float32Array([]))).toBe(false);
    const d2 = detector();
    d2.feed(0.9, 20);
    d2.feed(0.1, PREVIEW_QUIET_FRAMES);
    expect(d2.early.end(new Float32Array([42])).sentAhead).toBe(false); // not what was sent
  });

  it("a misfire or a pause starts over", () => {
    const d = detector();
    d.feed(0.9, 20);
    d.feed(0.1, PREVIEW_QUIET_FRAMES);
    d.early.reset();
    expect(d.early.end(d.recording())).toEqual({ sentAhead: false, quietMs: 0 });
  });
});
