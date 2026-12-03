import { describe, expect, it } from "vitest";
import { deviceKind, renderResolution } from "../../src/avatar/render-scale";

describe("render resolution", () => {
  it("is the screen's own density, no supersampling", () => {
    expect(renderResolution(2)).toBe(2); // Retina Mac: was 3
    expect(renderResolution(1)).toBe(1); // plain screen: was 2
    expect(renderResolution(3)).toBe(3);
    expect(renderResolution(1.25)).toBe(1.25);
    expect(renderResolution(0)).toBe(1);
    expect(renderResolution(Number.NaN)).toBe(1);
  });
});

describe("device kind", () => {
  const mac = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/131";
  it("names the device for the journal", () => {
    expect(deviceKind(mac)).toBe("mac");
    expect(deviceKind(mac, 5)).toBe("ipad"); // an iPad asks for the desktop site
    expect(deviceKind("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)")).toBe("iphone");
    expect(deviceKind("Mozilla/5.0 (Linux; Android 15; Pixel 9)")).toBe("android");
    expect(deviceKind("Mozilla/5.0 (Windows NT 10.0; Win64; x64)")).toBe("windows");
    expect(deviceKind("Mozilla/5.0 (X11; Linux x86_64)")).toBe("linux");
    expect(deviceKind("")).toBe("other");
  });
});
