/**
 * The land the road runs through: one landscape for each stretch (fields, a small town, wooded
 * hills, a mountain pass, the sky, space at the finish), things by the roadside, a sign with
 * the stretches left, and a barrier across the road before each new stretch: the exam to pass.
 *
 * `sceneryLayout` is pure (positions only); `renderScenery` draws it behind the road.
 */

import { el } from "../ui/dom";
import { stageName } from "../ui/dragon";
import type { LevelBlock, RoadNode } from "./roadmap";

export type Prop =
  | "flower"
  | "tree"
  | "house"
  | "lamp"
  | "pine"
  | "hill"
  | "mountain"
  | "rock"
  | "cloud"
  | "bird"
  | "star"
  | "moon";

export interface Zone {
  readonly level: string; // "A1" ... or "finish"
  readonly top: number;
  readonly height: number;
}

export interface Placed {
  readonly prop: Prop;
  readonly x: number; // % of the road's width
  readonly y: number; // px from the top
  readonly size: number; // px
  readonly flip: boolean;
  readonly inner: boolean; // farther from the road: only drawn where the land is wide
}

export interface Gate {
  readonly y: number;
  readonly to: string; // the level it opens
  readonly open: boolean;
}

export interface Sign {
  readonly y: number;
  readonly left: boolean;
  readonly text: string;
}

export interface Scenery {
  readonly finishY: number | null; // the chequered line across the road
  readonly zones: readonly Zone[];
  readonly props: readonly Placed[];
  readonly gates: readonly Gate[];
  readonly signs: readonly Sign[];
}

/** What grows or stands by the road on each stretch. */
const PROPS: Readonly<Record<string, readonly Prop[]>> = {
  A1: ["flower", "tree", "flower", "tree"],
  A2: ["house", "lamp", "tree", "house"],
  B1: ["pine", "hill", "pine", "tree"],
  B2: ["mountain", "pine", "rock", "mountain"],
  C1: ["cloud", "bird", "cloud", "cloud"],
  finish: ["star", "moon", "star", "star"],
};
const SIZE: Readonly<Record<Prop, number>> = {
  flower: 26,
  tree: 46,
  house: 50,
  lamp: 40,
  pine: 48,
  hill: 70,
  mountain: 84,
  rock: 30,
  cloud: 64,
  bird: 24,
  star: 18,
  moon: 40,
};
const CLEAR_OF_STATION = 70; // px above and below a station card kept free
const GATE_ABOVE_STATION = 104; // between the last stop and the next station card
const NARROW_ROAD = 400; // wider roads get bigger, denser scenery

/** The road's own side at height y: props go on the other side, away from the stops. */
function roadSide(nodes: readonly RoadNode[], y: number, width: number): number {
  let best = nodes[0];
  for (const n of nodes) {
    if (best === undefined || Math.abs(n.y - y) < Math.abs(best.y - y)) best = n;
  }
  return best ? best.x / width - 0.5 : 0;
}

function zonesOf(nodes: readonly RoadNode[], height: number): Zone[] {
  const starts = nodes.flatMap((n) =>
    n.kind === "station" ? [{ level: n.block.level, y: n.y }] : [],
  );
  const finish = nodes.find((n) => n.kind === "finish");
  const marks = [...starts, ...(finish ? [{ level: "finish", y: finish.y - 60 }] : [])];
  return marks.map((m, i) => {
    const top = i === 0 ? 0 : m.y - 40;
    const next = marks[i + 1];
    const bottom = next ? next.y - 40 : height;
    return { level: m.level, top, height: Math.max(0, bottom - top) };
  });
}

function nearStation(nodes: readonly RoadNode[], y: number): boolean {
  return nodes.some((n) => n.kind === "station" && Math.abs(n.y - y) < CLEAR_OF_STATION);
}

function propsOf(zone: Zone, nodes: readonly RoadNode[], width: number): Placed[] {
  const kinds = PROPS[zone.level] ?? PROPS.A1 ?? [];
  const out: Placed[] = [];
  const wide = width > NARROW_ROAD;
  const scale = wide ? 1.4 : 1;
  const step = zone.level === "finish" ? 44 : wide ? 70 : 84;
  for (let y = zone.top + 60, i = 0; y < zone.top + zone.height - 30; y += step, i += 1) {
    if (nearStation(nodes, y)) continue;
    const prop = kinds[i % kinds.length] ?? "tree";
    const awayLeft = roadSide(nodes, y, width) > 0; // the road swings right: use the left side
    const inset = 4 + ((i * 37) % 7); // a little irregular, never random
    out.push({
      prop,
      x: awayLeft ? inset : 100 - inset,
      y,
      size: Math.round(SIZE[prop] * scale),
      flip: i % 2 === 1,
      inner: false,
    });
    // on a wide screen the land runs far past the road: fill both sides of it
    if (nearStation(nodes, y + 34)) continue;
    const far = kinds[(i + 1) % kinds.length] ?? "tree";
    const spread = 14 + ((i * 53) % 9);
    for (const x of [spread, 100 - spread]) {
      out.push({
        prop: far,
        x,
        y: y + 34,
        size: Math.round(SIZE[far] * 1.3),
        flip: x > 50,
        inner: true,
      });
    }
  }
  return out;
}

function gatesOf(nodes: readonly RoadNode[]): Gate[] {
  const stations = nodes.filter((n) => n.kind === "station");
  return stations
    .slice(1)
    .flatMap((n) =>
      n.kind === "station"
        ? [{ y: n.y - GATE_ABOVE_STATION, to: n.block.level, open: n.block.state !== "locked" }]
        : [],
    );
}

function signsOf(levels: readonly LevelBlock[], nodes: readonly RoadNode[], width: number): Sign[] {
  const stations = nodes.filter((n) => n.kind === "station");
  return stations.map((n, i) => {
    const left = levels.length - i; // stretches still to drive, this one included
    const text = left <= 1 ? "Giai đoạn cuối" : `Còn ${left} giai đoạn`;
    const y = n.y + 116;
    // on the side the road is not on at that height, so it never covers a stop's name
    return { y, left: roadSide(nodes, y, width) > 0, text };
  });
}

export function sceneryLayout(
  levels: readonly LevelBlock[],
  nodes: readonly RoadNode[],
  height: number,
  width: number,
): Scenery {
  const zones = zonesOf(nodes, height);
  const finish = nodes.find((n) => n.kind === "finish");
  return {
    finishY: finish ? finish.y - 84 : null,
    zones,
    props: zones.flatMap((z) => propsOf(z, nodes, width)),
    gates: gatesOf(nodes),
    signs: signsOf(levels, nodes, width),
  };
}

// ---------- drawing ----------
const NS = "http://www.w3.org/2000/svg";

/** Each prop as a few flat shapes in a 0..100 box (colours come from CSS classes). */
const DRAWINGS: Readonly<Record<Prop, readonly [string, string][]>> = {
  flower: [
    ["stem", "M50 95 L50 50"],
    ["petal", "M50 20 a15 15 0 1 0 0.1 0 M30 40 a12 12 0 1 0 0.1 0 M70 40 a12 12 0 1 0 0.1 0"],
    ["heart", "M50 38 a9 9 0 1 0 0.1 0"],
  ],
  tree: [
    ["trunk", "M44 95 L44 60 L56 60 L56 95 Z"],
    ["leaf", "M50 8 C80 8 92 40 78 58 C70 70 30 70 22 58 C8 40 20 8 50 8 Z"],
  ],
  house: [
    ["wall", "M18 50 L82 50 L82 95 L18 95 Z"],
    ["roof", "M8 54 L50 18 L92 54 Z"],
    ["window", "M30 62 L46 62 L46 76 L30 76 Z M58 66 L72 66 L72 95 L58 95 Z"],
  ],
  lamp: [
    ["pole", "M47 95 L47 22 L53 22 L53 95 Z M47 22 L70 22 L70 27 L47 27 Z"],
    ["light", "M62 27 a8 8 0 1 0 0.1 0"],
  ],
  pine: [
    ["trunk", "M45 95 L45 78 L55 78 L55 95 Z"],
    ["needle", "M50 5 L80 45 L66 45 L88 80 L12 80 L34 45 L20 45 Z"],
  ],
  hill: [["hill", "M0 95 C20 40 45 30 60 50 C72 38 88 45 100 95 Z"]],
  mountain: [
    ["rock-dark", "M0 95 L42 15 L62 50 L72 35 L100 95 Z"],
    ["snow", "M42 15 L54 38 L46 34 L38 42 L33 33 Z M72 35 L79 49 L72 46 L67 50 Z"],
  ],
  rock: [["rock-dark", "M10 90 L25 55 L55 45 L85 60 L92 90 Z"]],
  cloud: [["cloud", "M20 70 a18 18 0 0 1 10 -34 a24 24 0 0 1 44 -4 a18 18 0 0 1 10 38 Z"]],
  bird: [["bird", "M10 50 Q30 30 50 50 Q70 30 90 50 Q70 42 50 58 Q30 42 10 50 Z"]],
  star: [["star", "M50 5 L61 38 L95 38 L67 58 L78 92 L50 72 L22 92 L33 58 L5 38 L39 38 Z"]],
  moon: [["moon", "M60 10 A40 40 0 1 0 90 70 A32 32 0 1 1 60 10 Z"]],
};

function drawing(prop: Prop): SVGSVGElement {
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 100 100");
  svg.setAttribute("aria-hidden", "true");
  for (const [cls, d] of DRAWINGS[prop]) {
    const p = document.createElementNS(NS, "path");
    p.setAttribute("class", `ink ${cls}`);
    p.setAttribute("d", d);
    svg.append(p);
  }
  return svg;
}

function at(node: HTMLElement, x: number, y: number): HTMLElement {
  node.style.left = `${x}%`;
  node.style.top = `${y}px`;
  return node;
}

function gate(g: Gate): HTMLElement {
  const label = g.open ? `Đã qua cổng thi ${g.to}` : `Cổng thi lên ${g.to}`;
  return at(
    el("div", { class: `road-gate${g.open ? " open" : ""}`, title: label }, [
      el("span", { class: "gate-post" }),
      el("span", { class: "gate-arm" }),
      el("span", {
        class: "gate-label",
        text: g.open ? `✓ ${stageName(g.to)}` : `Thi lên ${stageName(g.to)}`,
      }),
    ]),
    50,
    g.y,
  );
}

/** The land behind the road (purely decorative: hidden from screen readers). */
export function renderScenery(s: Scenery): HTMLElement {
  const land = el("div", { class: "scenery", "aria-hidden": "true" });
  for (const z of s.zones) {
    const zone = el("div", { class: `zone zone-${z.level.toLowerCase()}` });
    zone.style.top = `${z.top}px`;
    zone.style.height = `${z.height}px`;
    land.append(zone);
  }
  for (const p of s.props) {
    const cls = `prop prop-${p.prop}${p.flip ? " flip" : ""}${p.inner ? " inner" : ""}`;
    const item = at(el("div", { class: cls }), p.x, p.y);
    item.style.width = `${p.size}px`;
    item.style.height = `${p.size}px`;
    item.append(drawing(p.prop));
    land.append(item);
  }
  return land;
}

/** The signs stand by the road itself (positions are shares of the road's width). */
export function renderSigns(s: Scenery): HTMLElement[] {
  return s.signs.map((sign) =>
    at(
      el("div", { class: `road-sign${sign.left ? " left" : " right"}` }, [
        el("span", { class: "sign-board", text: sign.text }),
        el("span", { class: "sign-post" }),
      ]),
      sign.left ? 4 : 96,
      sign.y,
    ),
  );
}

/** The exam barriers sit on the road itself, above the road's drawing. */
export function renderGates(s: Scenery): HTMLElement[] {
  const finish =
    s.finishY === null
      ? []
      : [at(el("div", { class: "finish-line", title: "Về đích" }), 50, s.finishY)];
  return [...s.gates.map(gate), ...finish];
}
