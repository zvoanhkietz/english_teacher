import { describe, expect, it } from "vitest";
import { FilterRest, NOISY_RMS, QUIET_RMS, ROOM_LOOKS } from "../../src/audio/filter-rest";

function looks(rest: FilterRest, levels: number[]): (boolean | null)[] {
  return levels.map((level) => rest.look(level));
}

const QUIET = QUIET_RMS / 4;
const FAN = NOISY_RMS * 2;
const VOICE = 0.2;

describe("FilterRest", () => {
  it("decides nothing before it has listened to the room for a while", () => {
    const rest = new FilterRest();
    expect(looks(rest, new Array(ROOM_LOOKS - 1).fill(QUIET))).toEqual(
      new Array(ROOM_LOOKS - 1).fill(null),
    );
    expect(rest.room).toBeNull();
    expect(rest.isResting).toBe(false);
  });

  it("lets the filter rest once the room has been quiet, and says so once", () => {
    const rest = new FilterRest();
    const said = looks(rest, new Array(ROOM_LOOKS + 3).fill(QUIET));
    expect(said.filter((v) => v !== null)).toEqual([true]);
    expect(rest.isResting).toBe(true);
    expect(rest.room).toBe(QUIET);
  });

  it("someone talking in a quiet room does not bring the filter back", () => {
    const rest = new FilterRest();
    looks(rest, new Array(ROOM_LOOKS).fill(QUIET));
    // speech comes and goes: the quietest recent look is still the quiet room
    expect(looks(rest, [VOICE, VOICE, QUIET, VOICE, VOICE, VOICE, QUIET, VOICE])).toEqual(
      new Array(8).fill(null),
    );
    expect(rest.isResting).toBe(true);
  });

  it("a steady noise brings the filter back", () => {
    const rest = new FilterRest();
    looks(rest, new Array(ROOM_LOOKS).fill(QUIET));
    const said = looks(rest, new Array(ROOM_LOOKS).fill(FAN));
    expect(said.filter((v) => v !== null)).toEqual([false]);
    expect(rest.isResting).toBe(false);
  });

  it("a room that is neither quiet nor noisy changes nothing", () => {
    const rest = new FilterRest();
    const between = (QUIET_RMS + NOISY_RMS) / 2;
    expect(looks(rest, new Array(ROOM_LOOKS * 2).fill(between)).every((v) => v === null)).toBe(
      true,
    );
    looks(rest, new Array(ROOM_LOOKS).fill(QUIET));
    expect(looks(rest, new Array(ROOM_LOOKS).fill(between)).every((v) => v === null)).toBe(true);
    expect(rest.isResting).toBe(true); // it rests until the room is really noisy
  });

  it("starts in use again with a new filter", () => {
    const rest = new FilterRest();
    looks(rest, new Array(ROOM_LOOKS).fill(QUIET));
    rest.reset();
    expect(rest.isResting).toBe(false);
    expect(rest.room).toBeNull();
  });
});
