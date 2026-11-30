/**
 * RNNoise background-noise removal (fans, traffic, keyboard) applied to the microphone before
 * voice detection, on top of Chrome's own noiseSuppression. Browser-only: covered by E2E.
 */
import { loadRnnoise, RnnoiseWorkletNode } from "@sapphi-red/web-noise-suppressor";
import rnnoiseWasmUrl from "@sapphi-red/web-noise-suppressor/rnnoise.wasm?url";
import rnnoiseSimdUrl from "@sapphi-red/web-noise-suppressor/rnnoise_simd.wasm?url";
import rnnoiseWorkletUrl from "@sapphi-red/web-noise-suppressor/rnnoiseWorklet.js?url";

/** RNNoise is trained for 48 kHz audio. */
const RNNOISE_RATE = 48000;

export interface DenoisedStream {
  readonly stream: MediaStream;
  close(): void;
}

export async function denoise(raw: MediaStream): Promise<DenoisedStream> {
  const ctx = new AudioContext({ sampleRate: RNNOISE_RATE });
  try {
    const wasmBinary = await loadRnnoise({ url: rnnoiseWasmUrl, simdUrl: rnnoiseSimdUrl });
    await ctx.audioWorklet.addModule(rnnoiseWorkletUrl);
    await ctx.resume();
    const source = ctx.createMediaStreamSource(raw);
    const rnnoise = new RnnoiseWorkletNode(ctx, { wasmBinary, maxChannels: 1 });
    const out = ctx.createMediaStreamDestination();
    source.connect(rnnoise).connect(out);
    return {
      stream: out.stream,
      close: () => {
        rnnoise.destroy();
        void ctx.close();
      },
    };
  } catch (err) {
    void ctx.close();
    throw err;
  }
}
