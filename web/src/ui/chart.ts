/** A small hand-drawn SVG line chart (no library): scores 0..100 over the latest lessons. */

const NS = "http://www.w3.org/2000/svg";
const WIDTH = 600;
const HEIGHT = 160;
const PAD = 24;

export interface ChartPoint {
  readonly label: string;
  readonly value: number;
}

export interface ChartGeometry {
  readonly points: readonly { readonly x: number; readonly y: number }[];
  readonly path: string;
}

/** Where each point goes (pure, so it can be tested without a DOM). */
export function chartGeometry(values: readonly number[]): ChartGeometry {
  const n = values.length;
  const step = n > 1 ? (WIDTH - 2 * PAD) / (n - 1) : 0;
  const points = values.map((v, i) => ({
    x: n > 1 ? PAD + i * step : WIDTH / 2,
    y: PAD + (1 - Math.max(0, Math.min(100, v)) / 100) * (HEIGHT - 2 * PAD),
  }));
  const path = points
    .map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`)
    .join(" ");
  return { points, path };
}

function svg<K extends keyof SVGElementTagNameMap>(
  tag: K,
  attrs: Record<string, string>,
): SVGElementTagNameMap[K] {
  const node = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  return node;
}

export function lineChart(points: readonly ChartPoint[], title: string): SVGSVGElement {
  const root = svg("svg", {
    class: "line-chart",
    viewBox: `0 0 ${WIDTH} ${HEIGHT}`,
    role: "img",
    preserveAspectRatio: "none",
  });
  const label = svg("title", {});
  label.textContent = `${title}: ${points.map((p) => `${p.label} ${Math.round(p.value)}`).join(", ")}`;
  root.append(label);
  for (const level of [0, 50, 100]) {
    const y = String(PAD + (1 - level / 100) * (HEIGHT - 2 * PAD));
    root.append(svg("line", { class: "grid", x1: "0", x2: String(WIDTH), y1: y, y2: y }));
  }
  const geo = chartGeometry(points.map((p) => p.value));
  if (geo.points.length > 1) root.append(svg("path", { class: "line", d: geo.path }));
  // a dot is a zero-length stroke with round caps: it stays round however the chart is
  // stretched (a <circle> became an oval with preserveAspectRatio="none")
  for (const p of geo.points) {
    root.append(svg("path", { class: "dot", d: `M${p.x.toFixed(1)},${p.y.toFixed(1)} h0` }));
  }
  return root;
}
