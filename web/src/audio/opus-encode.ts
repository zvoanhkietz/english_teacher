/** Compresses a recording with the browser's own Opus encoder (WebCodecs). */
import { OPUS_CLOCK, type OpusPacket, oggOpus } from "./ogg-opus";

/**
 * A thirteenth of the raw samples. Measured on 30 lesson recordings (2026-12-02): at 48 kbit/s
 * Whisper hears the same words as from the raw samples (the few differences are on mumbles it
 * was unsure of anyway); at 32 it changed "bird" and a name.
 */
export const OPUS_BITRATE = 48000;
/**
 * The encoder's warm-up, thrown away by the decoder: libopus' 6.5 ms, in 48 kHz samples. Chrome
 * declares it in the microphone's rate instead (104 at 16 kHz), which shifted the sound by 4 ms,
 * so the declared value is not used.
 */
const PRE_SKIP = 312;

function config(sampleRate: number): AudioEncoderConfig {
  return { codec: "opus", sampleRate, numberOfChannels: 1, bitrate: OPUS_BITRATE };
}

export async function opusSupported(sampleRate: number): Promise<boolean> {
  if (typeof AudioEncoder === "undefined" || typeof AudioData === "undefined") return false;
  try {
    return (await AudioEncoder.isConfigSupported(config(sampleRate))).supported === true;
  } catch {
    return false;
  }
}

/** The recording as an Ogg Opus file, or null when this browser cannot make one. */
export async function encodeOpus(
  audio: Float32Array,
  sampleRate: number,
): Promise<Uint8Array | null> {
  if (audio.length === 0 || !(await opusSupported(sampleRate))) return null;
  const packets: OpusPacket[] = [];
  let failed = false;
  const encoder = new AudioEncoder({
    output: (chunk) => {
      const data = new Uint8Array(chunk.byteLength);
      chunk.copyTo(data);
      packets.push({ data, samples: Math.round(((chunk.duration ?? 0) * OPUS_CLOCK) / 1e6) });
    },
    error: () => {
      failed = true;
    },
  });
  try {
    encoder.configure(config(sampleRate));
    const data = new AudioData({
      format: "f32",
      sampleRate,
      numberOfFrames: audio.length,
      numberOfChannels: 1,
      timestamp: 0,
      data: new Float32Array(audio),
    });
    encoder.encode(data);
    data.close();
    await encoder.flush();
  } catch {
    return null;
  } finally {
    if (encoder.state !== "closed") encoder.close();
  }
  if (failed || packets.length === 0 || packets.some((p) => p.samples <= 0)) return null;
  return oggOpus({
    sampleRate,
    preSkip: PRE_SKIP,
    samples: Math.round((audio.length * OPUS_CLOCK) / sampleRate),
    packets,
  });
}
