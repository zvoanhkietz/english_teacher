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
  return {
    stream: out.stream,
    state: () => ctx.state,
    wake: () => wake(ctx),
    close: () => {
      source.disconnect();
      rnnoise.disconnect();
      rnnoise.destroy();
    },
  };
}
