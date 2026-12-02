/**
 * RNNoise background-noise removal (fans, traffic, keyboard) applied to the microphone before
 * voice detection, on top of Chrome's own noiseSuppression. Browser-only: covered by E2E.
 */
import { loadRnnoise, RnnoiseWorkletNode } from "@sapphi-red/web-noise-suppressor";
import rnnoiseWasmUrl from "@sapphi-red/web-noise-suppressor/rnnoise.wasm?url";
import rnnoiseSimdUrl from "@sapphi-red/web-noise-suppressor/rnnoise_simd.wasm?url";
import rnnoiseWorkletUrl from "@sapphi-red/web-noise-suppressor/rnnoiseWorklet.js?url";
import { wake } from "./unlock";

/** RNNoise is trained for 48 kHz audio: the context it runs in must have this rate. */
export const RNNOISE_RATE = 48000;

export interface DenoisedStream {
  readonly stream: MediaStream;
  /** The state of the audio context the filter runs in: while it is stopped it passes silence. */
  state(): string;
  /** Resume that audio if the phone stopped it. */
  wake(): void;
  /** How loud the microphone is right now, before the filter (RMS, 0..1). */
  level(): number;
  /** Take the filter out of the path (true) or put it back (false); see filter-rest.ts. */
  rest(on: boolean): void;
  close(): void;
}

/**
 * Filters `raw` inside `ctx`, the voice detector's own audio context. The filter used to have
 * a context of its own, which a phone kept suspended while the detector's ran: the detector
 * then got pure silence and Emma heard nothing (journals 2026-12-02 20:31, 20:38, 20:48:
 * "filter=suspended"). One context for both cannot be half asleep.
 */
export async function denoise(raw: MediaStream, ctx: AudioContext): Promise<DenoisedStream> {
  const wasmBinary = await loadRnnoise({ url: rnnoiseWasmUrl, simdUrl: rnnoiseSimdUrl });
  await ctx.audioWorklet.addModule(rnnoiseWorkletUrl);
  const source = ctx.createMediaStreamSource(raw);
  const rnnoise = new RnnoiseWorkletNode(ctx, { wasmBinary, maxChannels: 1 });
  const out = ctx.createMediaStreamDestination();
  source.connect(rnnoise).connect(out);
  // a tap on the raw microphone, to hear how noisy the room is
  const probe = ctx.createAnalyser();
  probe.fftSize = 1024;
  source.connect(probe);
  const samples = new Float32Array(probe.fftSize);
  let resting = false;
  return {
    stream: out.stream,
    state: () => ctx.state,
    wake: () => wake(ctx),
    level: () => {
      probe.getFloatTimeDomainData(samples);
      let sum = 0;
      for (const sample of samples) sum += sample * sample;
      return Math.sqrt(sum / samples.length);
    },
    rest: (on) => {
      if (on === resting) return;
      resting = on;
      if (on) {
        source.disconnect(rnnoise);
        rnnoise.disconnect(out);
        source.connect(out); // the microphone goes straight to the voice detector
      } else {
        source.disconnect(out);
        source.connect(rnnoise).connect(out);
      }
    },
    close: () => {
      source.disconnect();
      rnnoise.disconnect();
      rnnoise.destroy();
    },
  };
}
