/**
 * Opus packets in an Ogg file (RFC 7845), the form the server's audio library reads.
 *
 * A recording goes to the server compressed: raw samples are 64 kB per second, and on a weak
 * phone connection a 2 s answer took 8-15 s to arrive (journal 2026-12-02 19:29). As Opus it
 * is about 4 kB per second.
 */

/** Opus counts time in 48 kHz samples, whatever rate the microphone had. */
export const OPUS_CLOCK = 48000;
const MAX_SEGMENTS = 255; // per page
const SEGMENT = 255; // bytes per lacing value
/** About a second of 20 ms packets per page: the page header stays a small share. */
const PACKETS_PER_PAGE = 50;
const FIRST_PAGE = 0x02;
const LAST_PAGE = 0x04;

export interface OpusPacket {
  readonly data: Uint8Array;
  /** How long it sounds, in 48 kHz samples. */
  readonly samples: number;
}

export interface OpusStream {
  /** The rate the audio was recorded at (the decoder gives it back at this rate). */
  readonly sampleRate: number;
  /** Samples (48 kHz) the decoder throws away at the start: the encoder's warm-up. */
  readonly preSkip: number;
  /** Length of the recording in 48 kHz samples (the last packet is padded beyond it). */
  readonly samples: number;
  readonly packets: readonly OpusPacket[];
}

const CRC_TABLE = (() => {
  const table = new Uint32Array(256);
  for (let i = 0; i < 256; i += 1) {
    let r = i << 24;
    for (let bit = 0; bit < 8; bit += 1) r = r & 0x80000000 ? (r << 1) ^ 0x04c11db7 : r << 1;
    table[i] = r >>> 0;
  }
  return table;
})();

/** Ogg's checksum: CRC-32 with polynomial 04c11db7, not reflected, starting from 0. */
export function oggCrc(bytes: Uint8Array): number {
  let crc = 0;
  for (const byte of bytes)
    crc = ((crc << 8) ^ (CRC_TABLE[((crc >>> 24) ^ byte) & 0xff] ?? 0)) >>> 0;
  return crc;
}

function ascii(text: string): Uint8Array {
  return Uint8Array.from(text, (c) => c.charCodeAt(0));
}

function opusHead(stream: OpusStream): Uint8Array {
  const head = new Uint8Array(19);
  head.set(ascii("OpusHead"));
  const view = new DataView(head.buffer);
  view.setUint8(8, 1); // version
  view.setUint8(9, 1); // one channel
  view.setUint16(10, stream.preSkip, true);
  view.setUint32(12, stream.sampleRate, true);
  // output gain 0, channel mapping family 0: already zero
  return head;
}

function opusTags(): Uint8Array {
  const vendor = ascii("emma");
  const tags = new Uint8Array(8 + 4 + vendor.length + 4);
  tags.set(ascii("OpusTags"));
  new DataView(tags.buffer).setUint32(8, vendor.length, true);
  tags.set(vendor, 12);
  return tags; // no comments: the count is already zero
}

function lacing(packets: readonly Uint8Array[]): number[] {
  return packets.flatMap((p) => [
    ...new Array<number>(Math.floor(p.length / SEGMENT)).fill(SEGMENT),
    p.length % SEGMENT,
  ]);
}

function page(
  sequence: number,
  flags: number,
  granule: number,
  packets: readonly Uint8Array[],
  serial: number,
): Uint8Array {
  const table = lacing(packets);
  const size = packets.reduce((sum, p) => sum + p.length, 0);
  const out = new Uint8Array(27 + table.length + size);
  const view = new DataView(out.buffer);
  out.set(ascii("OggS"));
  view.setUint8(5, flags);
  view.setUint32(6, granule >>> 0, true);
  view.setUint32(10, Math.floor(granule / 2 ** 32), true);
  view.setUint32(14, serial, true);
  view.setUint32(18, sequence, true);
  view.setUint8(26, table.length);
  out.set(table, 27);
  let at = 27 + table.length;
  for (const p of packets) {
    out.set(p, at);
    at += p.length;
  }
  view.setUint32(22, oggCrc(out), true); // computed with the checksum field still zero
  return out;
}

/** Whole packets per page, never more than a page can list. */
function groups(packets: readonly OpusPacket[]): OpusPacket[][] {
  const out: OpusPacket[][] = [];
  let current: OpusPacket[] = [];
  let segments = 0;
  for (const packet of packets) {
    const needs = Math.floor(packet.data.length / SEGMENT) + 1;
    if (current.length >= PACKETS_PER_PAGE || segments + needs > MAX_SEGMENTS) {
      out.push(current);
      current = [];
      segments = 0;
    }
    current.push(packet);
    segments += needs;
  }
  if (current.length > 0) out.push(current);
  return out;
}

function joined(pages: readonly Uint8Array[]): Uint8Array {
  const out = new Uint8Array(pages.reduce((sum, p) => sum + p.length, 0));
  let at = 0;
  for (const p of pages) {
    out.set(p, at);
    at += p.length;
  }
  return out;
}

export function oggOpus(stream: OpusStream, serial = 1): Uint8Array {
  const pages = [
    page(0, FIRST_PAGE, 0, [opusHead(stream)], serial),
    page(1, 0, 0, [opusTags()], serial),
  ];
  const end = stream.preSkip + stream.samples; // where the real recording stops
  const audio = groups(stream.packets);
  let decoded = 0;
  audio.forEach((group, i) => {
    decoded += group.reduce((sum, p) => sum + p.samples, 0);
    const last = i === audio.length - 1;
    pages.push(
      page(
        i + 2,
        last ? LAST_PAGE : 0,
        last ? Math.min(decoded, end) : decoded,
        group.map((p) => p.data),
        serial,
      ),
    );
  });
  return joined(pages);
}
