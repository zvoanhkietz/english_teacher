import { describe, expect, it } from "vitest";
import { type OpusPacket, oggCrc, oggOpus } from "../../src/audio/ogg-opus";

interface Page {
  flags: number;
  granule: number;
  serial: number;
  sequence: number;
  crcOk: boolean;
  packets: Uint8Array[];
}

/** Reads the file back the way a decoder does (whole packets per page, as we write them). */
function pages(file: Uint8Array): Page[] {
  const out: Page[] = [];
  let at = 0;
  while (at < file.length) {
    const view = new DataView(file.buffer, file.byteOffset + at);
    expect(String.fromCharCode(...file.subarray(at, at + 4))).toBe("OggS");
    const segments = view.getUint8(26);
    const table = file.subarray(at + 27, at + 27 + segments);
    const size = table.reduce((sum, n) => sum + n, 0);
    const whole = file.slice(at, at + 27 + segments + size);
    const crc = view.getUint32(22, true);
    whole.fill(0, 22, 26);
    const packets: Uint8Array[] = [];
    let data = at + 27 + segments;
    let length = 0;
    for (const n of table) {
      length += n;
      if (n < 255) {
        packets.push(file.subarray(data, data + length));
        data += length;
        length = 0;
      }
    }
    out.push({
      flags: view.getUint8(5),
      granule: view.getUint32(6, true) + view.getUint32(10, true) * 2 ** 32,
      serial: view.getUint32(14, true),
      sequence: view.getUint32(18, true),
      crcOk: oggCrc(whole) === crc,
      packets,
    });
    at += whole.length;
  }
  return out;
}

function packet(size: number, samples = 960, fill = 7): OpusPacket {
  return { data: new Uint8Array(size).fill(fill), samples };
}

const text = (bytes: Uint8Array) => String.fromCharCode(...bytes);

describe("oggCrc", () => {
  it("is Ogg's checksum (the standard check value)", () => {
    expect(oggCrc(Uint8Array.from("123456789", (c) => c.charCodeAt(0)))).toBe(0x89a1897f);
  });
});

describe("oggOpus", () => {
  const stream = { sampleRate: 16000, preSkip: 312, samples: 2 * 960 - 100 };

  it("starts with the two header pages a decoder needs", () => {
    const [head, tags] = pages(oggOpus({ ...stream, packets: [packet(60), packet(60)] }));
    expect(head?.flags).toBe(0x02); // first page of the stream
    expect(head?.granule).toBe(0);
    const id = head?.packets[0] ?? new Uint8Array();
    expect(text(id.subarray(0, 8))).toBe("OpusHead");
    const view = new DataView(id.buffer, id.byteOffset, id.byteLength);
    expect(id.length).toBe(19);
    expect(view.getUint8(8)).toBe(1); // version
    expect(view.getUint8(9)).toBe(1); // mono
    expect(view.getUint16(10, true)).toBe(312);
    expect(view.getUint32(12, true)).toBe(16000);
    expect(text((tags?.packets[0] ?? new Uint8Array()).subarray(0, 8))).toBe("OpusTags");
    expect(tags?.flags).toBe(0);
  });

  it("ends where the recording ends, not where the padded last packet does", () => {
    // three packets decode to 2880 samples: the warm-up, the recording, then padding
    const all = pages(oggOpus({ ...stream, packets: [packet(60), packet(60), packet(60)] }));
    const last = all.at(-1);
    expect(last?.flags).toBe(0x04); // last page
    expect(last?.granule).toBe(312 + stream.samples);
    expect(last?.packets.map((p) => p.length)).toEqual([60, 60, 60]);
  });

  it("numbers its pages, signs each one and keeps one stream id", () => {
    const all = pages(oggOpus({ ...stream, packets: [packet(60)] }, 77));
    expect(all.map((p) => p.sequence)).toEqual([0, 1, 2]);
    expect(all.every((p) => p.crcOk)).toBe(true);
    expect(all.every((p) => p.serial === 77)).toBe(true);
  });

  it("puts about a second of packets on a page and counts the samples so far", () => {
    const packets = Array.from({ length: 120 }, (_, i) => packet(40 + (i % 5), 960, i));
    const all = pages(oggOpus({ sampleRate: 16000, preSkip: 312, samples: 120 * 960, packets }));
    const audio = all.slice(2);
    expect(audio.map((p) => p.packets.length)).toEqual([50, 50, 20]);
    expect(audio.map((p) => p.granule)).toEqual([50 * 960, 100 * 960, 120 * 960]);
    expect(audio.map((p) => p.flags)).toEqual([0, 0, 0x04]);
    expect(audio.flatMap((p) => p.packets).map((p) => p[0])).toEqual(packets.map((p) => p.data[0]));
  });

  it("writes a packet of exactly 255 bytes so that it still ends (a zero after it)", () => {
    const all = pages(oggOpus({ ...stream, packets: [packet(255), packet(600), packet(10)] }));
    expect(all.at(-1)?.packets.map((p) => p.length)).toEqual([255, 600, 10]);
    expect(all.every((p) => p.crcOk)).toBe(true);
  });

  it("starts a new page before one would list more than 255 pieces", () => {
    // 600 bytes take 3 pieces each: 85 of them fill a page exactly, but 50 packets come first
    const big = Array.from({ length: 30 }, () => packet(2400)); // 10 pieces each
    const all = pages(
      oggOpus({ sampleRate: 16000, preSkip: 312, samples: 30 * 960, packets: big }),
    );
    expect(all.slice(2).map((p) => p.packets.length)).toEqual([25, 5]);
    expect(all.every((p) => p.crcOk)).toBe(true);
  });
});
