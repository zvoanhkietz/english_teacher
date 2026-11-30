/** The skill triangle: Nói (speaking), Nghe (listening), Từ vựng (vocabulary), 0..100 each. */

const NS = "http://www.w3.org/2000/svg";
const SIZE = 240;
const CENTER = SIZE / 2;
const RADIUS = 84;

export interface TriangleScores {
  readonly speaking: number;
  readonly listening: number;
  readonly vocabulary: number | null;
}

export interface Corner {
  readonly key: "speaking" | "listening" | "vocabulary";
  readonly label: string;
  readonly tone: string;
  readonly angle: number; // degrees, 0 = up
}

export const CORNERS: readonly Corner[] = [
  { key: "speaking", label: "Nói", tone: "coral", angle: 0 },
  { key: "listening", label: "Nghe", tone: "sky", angle: 120 },
  { key: "vocabulary", label: "Từ vựng", tone: "violet", angle: 240 },
];

/** A point at `share` (0..1) of the radius toward a corner. */
export function cornerPoint(angle: number, share: number): { x: number; y: number } {
  const rad = (angle * Math.PI) / 180;
  const r = RADIUS * Math.max(0, Math.min(1, share));
  return { x: CENTER + r * Math.sin(rad), y: CENTER - r * Math.cos(rad) };
}

export function polygon(shares: readonly number[]): string {
  return CORNERS.map((c, i) => {
    const p = cornerPoint(c.angle, shares[i] ?? 0);
    return `${p.x.toFixed(1)},${p.y.toFixed(1)}`;
  }).join(" ");
}

function node<K extends keyof SVGElementTagNameMap>(
  tag: K,
  attrs: Record<string, string>,
  text?: string,
): SVGElementTagNameMap[K] {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (text !== undefined) n.textContent = text;
  return n;
}

export function skillTriangle(scores: TriangleScores, title: string): SVGSVGElement {
  const values = CORNERS.map((c) => scores[c.key]);
  const svg = node("svg", { class: "triangle", viewBox: `0 0 ${SIZE} ${SIZE}`, role: "img" });
  const said = CORNERS.map((c, i) => `${c.label} ${values[i] ?? "chưa có"}`).join(", ");
  svg.append(node("title", {}, `${title}: ${said}`));
  for (const share of [1, 0.75, 0.5, 0.25]) {
    svg.append(node("polygon", { class: "tri-grid", points: polygon([share, share, share]) }));
  }
  for (const c of CORNERS) {
    const tip = cornerPoint(c.angle, 1);
    svg.append(
      node("line", {
        class: "tri-axis",
        x1: String(CENTER),
        y1: String(CENTER),
        x2: String(tip.x),
        y2: String(tip.y),
      }),
    );
  }
  const shares = values.map((v) => (v ?? 0) / 100);
  svg.append(node("polygon", { class: "tri-shape", points: polygon(shares) }));
  CORNERS.forEach((c, i) => {
    const dot = cornerPoint(c.angle, shares[i] ?? 0);
    svg.append(
      node("circle", { class: `tri-dot ${c.tone}`, cx: `${dot.x}`, cy: `${dot.y}`, r: "6" }),
    );
    const at = cornerPoint(c.angle, 1.32);
    const label = node("text", { class: `tri-label ${c.tone}`, x: `${at.x}`, y: `${at.y}` });
    label.append(node("tspan", { x: `${at.x}`, dy: "-0.2em" }, c.label));
    label.append(
      node("tspan", { class: "tri-value", x: `${at.x}`, dy: "1.25em" }, String(values[i] ?? "–")),
    );
    svg.append(label);
  });
  return svg;
}
