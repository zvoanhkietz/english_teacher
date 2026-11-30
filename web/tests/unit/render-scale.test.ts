import { describe, expect, it } from "vitest";
import { modelPixelRatio } from "../../src/avatar/render-scale";

describe("render resolution", () => {
  it("supersamples to about 3x CSS pixels, capped for speed", () => {
    expect(modelPixelRatio(2)).toBe(1.5); // Retina: 3x
    expect(modelPixelRatio(1)).toBe(2); // capped at 2x on a plain screen
    expect(modelPixelRatio(3)).toBe(1);
    expect(modelPixelRatio(0)).toBe(2);
  });
});
