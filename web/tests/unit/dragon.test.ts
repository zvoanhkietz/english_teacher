import { describe, expect, it } from "vitest";
import { badgeMedal } from "../../src/pages/badges";
import {
  dragonArt,
  dragonSrc,
  nextStageName,
  STAGE_CODES,
  stageLabel,
  stageName,
} from "../../src/ui/dragon";

describe("the learner's dragon", () => {
  it("grows from an egg to an adult dragon, one stage per band", () => {
    expect(STAGE_CODES.map(stageName)).toEqual([
      "Hatchling",
      "Fledgling",
      "Flyer",
      "Soarer",
      "Legend",
    ]);
    expect([stageName("C2"), stageName(null), stageName("Z9")]).toEqual([
      "Legend",
      "Hatchling",
      "Hatchling",
    ]);
    expect([stageLabel("A2"), stageLabel("C2")]).toEqual(["Fledgling · A2", "Legend · C2"]);
    expect([nextStageName("A1"), nextStageName("B2"), nextStageName("C1")]).toEqual([
      "Fledgling",
      "Legend",
      null,
    ]);
  });

  it("shows each stage's own picture, as decoration", () => {
    const pictures = STAGE_CODES.map((c) => dragonArt(c, 48));
    expect(pictures.map((p) => p.getAttribute("src"))).toEqual(
      STAGE_CODES.map((c) => `/dragons/${c}.webp`),
    );
    const first = pictures[0] as HTMLImageElement;
    expect([first.width, first.height, first.alt]).toEqual([48, 48, ""]);
    expect(first.getAttribute("aria-hidden")).toBe("true");
    expect(first.dataset.stage).toBe("A1");
    expect(dragonArt("C2").dataset.stage).toBe("C1");
    expect(dragonSrc(null)).toBe("/dragons/A1.webp");
    // the Legend glows (CSS), the others do not
    expect(pictures.map((p) => p.classList.contains("legend"))).toEqual([
      false,
      false,
      false,
      false,
      true,
    ]);
    // a badge for growing into a stage shows that stage
    expect(badgeMedal("realm_B1").querySelector(".dragon-art")?.getAttribute("data-stage")).toBe(
      "B1",
    );
    expect(badgeMedal("streak_3").querySelector(".dragon-art")).toBeNull();
  });
});
