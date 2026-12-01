import { describe, expect, it } from "vitest";
import { appVersion } from "../../src/ui/account-menu";
import { trackViewport } from "../../src/ui/viewport";

describe("the real window height", () => {
  it("is kept in --app-h and follows the window", () => {
    const root = document.createElement("div");
    Object.defineProperty(window, "innerHeight", { value: 700, configurable: true });
    const stop = trackViewport(root);
    expect(root.style.getPropertyValue("--app-h")).toBe("700px");
    Object.defineProperty(window, "innerHeight", { value: 640, configurable: true });
    window.dispatchEvent(new Event("resize"));
    expect(root.style.getPropertyValue("--app-h")).toBe("640px");
    stop();
    Object.defineProperty(window, "innerHeight", { value: 500, configurable: true });
    window.dispatchEvent(new Event("resize"));
    expect(root.style.getPropertyValue("--app-h")).toBe("640px"); // no longer listening
  });

  it("names the build that runs", () => {
    expect(appVersion()).toMatch(/·/); // "2026-12-01 07:30 · d4c5171"
  });
});
