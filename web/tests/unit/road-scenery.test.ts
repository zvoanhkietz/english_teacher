import { describe, expect, it } from "vitest";
import { levelInfo } from "../../src/pages/levels";
import { renderGates, renderScenery, sceneryLayout } from "../../src/pages/road-scenery";
import { type LevelBlock, layoutRoad } from "../../src/pages/roadmap";

function block(level: string, state: LevelBlock["state"]): LevelBlock {
  const info = levelInfo(level);
  if (!info) throw new Error(level);
  return {
    level,
    info,
    state,
    caption: "",
    current: state === "open",
    mastered: 0,
    skills: Array.from({ length: 8 }, (_, i) => ({
      id: `${level}-${i}`,
      missionTypes: ["free_talk"],
      title: `Kỹ năng ${i}`,
      strand: "speak" as const,
      percent: 0,
      mastered: false,
      locked: state === "locked",
    })),
  };
}

const LEVELS = [
  block("A1", "done"),
  block("A2", "open"),
  block("B1", "locked"),
  block("B2", "locked"),
  block("C1", "locked"),
];

describe("the land around the road", () => {
  it("gives each stretch its own landscape, from the top to the finish", () => {
    const { nodes, height, width } = layoutRoad(LEVELS);
    const land = sceneryLayout(LEVELS, nodes, height, width);
    expect(land.zones.map((z) => z.level)).toEqual(["A1", "A2", "B1", "B2", "C1", "finish"]);
    expect(land.zones[0]?.top).toBe(0);
    const last = land.zones.at(-1);
    expect((last?.top ?? 0) + (last?.height ?? 0)).toBe(height);
    for (const [a, b] of land.zones.slice(0, -1).map((z, i) => [z, land.zones[i + 1]] as const)) {
      expect(a.top + a.height).toBe(b?.top); // no gap, no overlap
    }
  });

  it("puts a closed exam barrier before every stretch not open yet", () => {
    const { nodes, height, width } = layoutRoad(LEVELS);
    const land = sceneryLayout(LEVELS, nodes, height, width);
    expect(land.gates.map((g) => [g.to, g.open])).toEqual([
      ["A2", true],
      ["B1", false],
      ["B2", false],
      ["C1", false],
    ]);
    const stations = nodes.filter((n) => n.kind === "station");
    land.gates.forEach((g, i) => {
      expect(g.y).toBeLessThan(stations[i + 1]?.y ?? 0); // before the station, never on it
    });
    expect(land.signs.map((s) => s.text)).toEqual([
      "Còn 5 giai đoạn",
      "Còn 4 giai đoạn",
      "Còn 3 giai đoạn",
      "Còn 2 giai đoạn",
      "Giai đoạn cuối",
    ]);
  });

  it("keeps the roadside things clear of the station cards and on the free side", () => {
    const { nodes, height, width } = layoutRoad(LEVELS);
    const land = sceneryLayout(LEVELS, nodes, height, width);
    const stations = nodes.filter((n) => n.kind === "station");
    expect(land.props.length).toBeGreaterThan(20);
    for (const p of land.props) {
      expect(stations.every((s) => Math.abs(s.y - p.y) >= 70)).toBe(true);
      // by the road: the outer edge; farther out (wide screens only): a step inwards
      if (p.inner) expect(p.x < 23 || p.x > 77).toBe(true);
      else expect(p.x < 15 || p.x > 85).toBe(true);
    }
    const wide = layoutRoad(LEVELS, true);
    const big = sceneryLayout(LEVELS, wide.nodes, wide.height, wide.width);
    expect(Math.max(...big.props.map((p) => p.size))).toBeGreaterThan(
      Math.max(...land.props.map((p) => p.size)),
    );
  });

  it("draws the land hidden from screen readers, and the barriers on the road", () => {
    const { nodes, height, width } = layoutRoad(LEVELS);
    const land = sceneryLayout(LEVELS, nodes, height, width);
    const root = renderScenery(land);
    expect(root.getAttribute("aria-hidden")).toBe("true");
    expect(root.querySelectorAll(".zone")).toHaveLength(6);
    expect(root.querySelector(".prop svg path")).not.toBeNull();
    const gates = renderGates(land);
    expect(gates.filter((g) => g.classList.contains("road-gate"))).toHaveLength(4);
    expect(gates.some((g) => g.classList.contains("finish-line"))).toBe(true);
    expect(gates[0]?.textContent).toBe("✓ Fledgling");
    expect(gates[1]?.textContent).toBe("Thi lên Flyer");
  });
});
