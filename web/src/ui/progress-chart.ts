/**
 * Effort and ability over the last days, as two small charts that share their days: the XP won
 * and lost on each day (is the learner still at it?), and under it where their overall level
 * stood on the scale A1…C2 (does the effort show?). Hand-drawn SVG, no library.
 */
import { amountEl } from "./amounts";
import { el } from "./dom";
import { signed } from "./xp";

const NS = "http://www.w3.org/2000/svg";
const WIDTH = 600;
const HEIGHT = 170;
const LEFT = 44; // room for "+120" and "A2"
const RIGHT = 8;
const TOP = 12;
const BOTTOM = 24; // the days' numbers
const PLOT = HEIGHT - TOP - BOTTOM;
const BAR_SHARE = 0.56; // of a day's slot
const MIN_BAR = 2; // a day with any XP always shows a sliver
const BAND_POINTS = 100; // one CEFR band on the ability scale (server: learner/competency.py)
const BANDS = ["A1", "A2", "B1", "B2", "C1", "C2"] as const;
const MIN_BANDS_SHOWN = 2;

export interface DayPoint {
  readonly day: string; // ISO date
  readonly gained: number;
  readonly lost: number;
  readonly level: number | null;
}

export interface XpBar {
  readonly x: number;
  readonly width: number;
  /** The slice above the zero line (XP won) and the one below it (XP lost). */
  readonly up: { readonly y: number; readonly height: number };
  readonly down: { readonly y: number; readonly height: number };
  readonly label: string; // day of the month, on some days only
  readonly today: boolean;
  readonly title: string;
}

export interface XpChart {
  readonly bars: readonly XpBar[];
  readonly zeroY: number;
  readonly top: number; // the largest day's gain, the scale's upper end
  readonly bottom: number; // the largest day's loss
  readonly empty: boolean;
}

const slot = (n: number): number => (WIDTH - LEFT - RIGHT) / Math.max(1, n);
const centre = (i: number, n: number): number => LEFT + slot(n) * (i + 0.5);

function dayNumber(iso: string): string {
  return String(Number(iso.slice(8, 10)));
}

function dayTitle(d: DayPoint): string {
  const [, month, day] = d.day.split("-");
  return `${day}/${month}: ${signed(d.gained)} XP, ${signed(-d.lost)} XP`;
}

/** Where each day's two bars go (pure, so it can be tested without a DOM). */
export function xpChart(days: readonly DayPoint[]): XpChart {
  const top = Math.max(0, ...days.map((d) => d.gained));
  const bottom = Math.max(0, ...days.map((d) => d.lost));
  const unit = PLOT / Math.max(1, top + bottom);
  const zeroY = top + bottom === 0 ? TOP + PLOT : TOP + top * unit;
  const width = slot(days.length) * BAR_SHARE;
  const size = (xp: number): number => (xp > 0 ? Math.max(MIN_BAR, xp * unit) : 0);
  const bars = days.map((d, i) => ({
    x: centre(i, days.length) - width / 2,
    width,
    up: { y: zeroY - size(d.gained), height: size(d.gained) },
    down: { y: zeroY, height: size(d.lost) },
    label: i === days.length - 1 || (days.length - 1 - i) % 2 === 0 ? dayNumber(d.day) : "",
    today: i === days.length - 1,
    title: dayTitle(d),
  }));
  return { bars, zeroY, top, bottom, empty: top + bottom === 0 };
}

export interface LevelChart {
  /** The bands drawn, lowest first, each with the y of its lower and upper edge. */
  readonly bands: readonly { readonly name: string; readonly y0: number; readonly y1: number }[];
  readonly points: readonly { readonly x: number; readonly y: number; readonly today: boolean }[];
  readonly path: string;
}

/** The level line over the same days; null when no day has a level yet. */
export function levelChart(days: readonly DayPoint[]): LevelChart | null {
  const known = days.flatMap((d, i) => (d.level === null ? [] : [{ i, level: d.level }]));
  if (known.length === 0) return null;
  const last = BANDS.length - 1;
  const band = (points: number): number =>
    Math.max(0, Math.min(last, Math.floor(points / BAND_POINTS)));
  let low = band(Math.min(...known.map((k) => k.level)));
  let high = band(Math.max(...known.map((k) => k.level)));
  while (high - low + 1 < MIN_BANDS_SHOWN) {
    if (high < last) high += 1;
    else low -= 1;
  }
  const floor = low * BAND_POINTS;
  const span = (high - low + 1) * BAND_POINTS;
  const yOf = (points: number): number =>
    TOP + (1 - Math.max(0, Math.min(1, (points - floor) / span))) * PLOT;
  const bands = BANDS.slice(low, high + 1).map((name, k) => ({
    name,
    y0: yOf(floor + k * BAND_POINTS),
    y1: yOf(floor + (k + 1) * BAND_POINTS),
  }));
  const points = known.map((k) => ({
    x: centre(k.i, days.length),
    y: yOf(k.level),
    today: k.i === days.length - 1,
  }));
  const path = points
    .map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`)
    .join(" ");
  return { bands, points, path };
}

export interface ProgressView {
  readonly days: readonly DayPoint[];
  readonly xpText: string;
  readonly levelText: string;
}

function bandName(points: number): string {
  return BANDS[Math.max(0, Math.min(BANDS.length - 1, Math.floor(points / BAND_POINTS)))] ?? "A1";
}

export function progressView(days: readonly DayPoint[]): ProgressView {
  const gained = days.reduce((sum, d) => sum + d.gained, 0);
  const lost = days.reduce((sum, d) => sum + d.lost, 0);
  const levels = days.flatMap((d) => (d.level === null ? [] : [d.level]));
  const first = levels[0];
  const now = levels.at(-1);
  const moved = first === undefined || now === undefined ? 0 : now - first;
  return {
    days,
    xpText: `${days.length} ngày qua: +${gained} XP, −${lost} XP`,
    levelText:
      now === undefined
        ? "Trình độ đang được đo: học thêm vài buổi có chấm để thấy đường này."
        : `Hiện tại: ${bandName(now)} · ${now} điểm (${signed(moved)} trong ${days.length} ngày)`,
  };
}

function svg<K extends keyof SVGElementTagNameMap>(
  tag: K,
  attrs: Record<string, string>,
  text = "",
): SVGElementTagNameMap[K] {
  const node = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text) node.textContent = text;
  return node;
}

const px = (n: number): string => n.toFixed(1);

function frame(label: string, kind: string): SVGSVGElement {
  const root = svg("svg", {
    class: `progress-chart ${kind}`,
    viewBox: `0 0 ${WIDTH} ${HEIGHT}`,
    role: "img",
    "aria-label": label,
  });
  return root;
}

function dayLabels(root: SVGSVGElement, bars: readonly XpBar[]): void {
  for (const b of bars) {
    if (!b.label) continue;
    root.append(
      svg(
        "text",
        {
          class: b.today ? "axis today" : "axis",
          x: px(b.x + b.width / 2),
          y: String(HEIGHT - 6),
          "text-anchor": "middle",
        },
        b.label,
      ),
    );
  }
}

export function xpChartSvg(days: readonly DayPoint[]): SVGSVGElement {
  const chart = xpChart(days);
  const said = days.map(dayTitle).join("; ");
  const root = frame(`XP được và mất mỗi ngày. ${said}`, "xp");
  root.append(
    svg("line", {
      class: "zero",
      x1: String(LEFT),
      x2: String(WIDTH - RIGHT),
      y1: px(chart.zeroY),
      y2: px(chart.zeroY),
    }),
  );
  if (chart.top > 0) {
    root.append(
      svg(
        "text",
        { class: "axis", x: String(LEFT - 6), y: String(TOP + 10), "text-anchor": "end" },
        `+${chart.top}`,
      ),
    );
  }
  if (chart.bottom > 0) {
    root.append(
      svg(
        "text",
        { class: "axis", x: String(LEFT - 6), y: String(TOP + PLOT), "text-anchor": "end" },
        `−${chart.bottom}`,
      ),
    );
  }
  for (const b of chart.bars) {
    const group = svg("g", { class: b.today ? "day today" : "day" });
    group.append(svg("title", {}, b.title));
    if (b.up.height > 0) {
      group.append(
        svg("rect", {
          class: "gain",
          x: px(b.x),
          y: px(b.up.y),
          width: px(b.width),
          height: px(b.up.height),
          rx: "3",
        }),
      );
    }
    if (b.down.height > 0) {
      group.append(
        svg("rect", {
          class: "loss",
          x: px(b.x),
          y: px(b.down.y),
          width: px(b.width),
          height: px(b.down.height),
          rx: "3",
        }),
      );
    }
    root.append(group);
  }
  dayLabels(root, chart.bars);
  return root;
}

export function levelChartSvg(days: readonly DayPoint[], chart: LevelChart): SVGSVGElement {
  const said = days
    .filter((d) => d.level !== null)
    .map((d) => `${d.day.slice(8, 10)}/${d.day.slice(5, 7)} ${d.level} điểm`)
    .join("; ");
  const root = frame(`Trình độ chung theo ngày, trên thang A1 đến C2. ${said}`, "level");
  chart.bands.forEach((b, i) => {
    root.append(
      svg("rect", {
        class: i % 2 === 0 ? "band" : "band alt",
        x: String(LEFT),
        y: px(b.y1),
        width: String(WIDTH - LEFT - RIGHT),
        height: px(b.y0 - b.y1),
      }),
      svg(
        "text",
        {
          class: "axis band-name",
          x: String(LEFT - 6),
          y: px((b.y0 + b.y1) / 2 + 4),
          "text-anchor": "end",
        },
        b.name,
      ),
    );
  });
  if (chart.points.length > 1) root.append(svg("path", { class: "line", d: chart.path }));
  for (const p of chart.points) {
    root.append(
      svg("circle", {
        class: p.today ? "dot today" : "dot",
        cx: px(p.x),
        cy: px(p.y),
        r: p.today ? "5" : "3.5",
      }),
    );
  }
  dayLabels(root, xpChart(days).bars);
  return root;
}

/** The body of the home page's "Động lực và trình độ" card. */
export function progressBody(vm: ProgressView): Node[] {
  const level = levelChart(vm.days);
  const legend = el("p", { class: "chart-legend muted" }, [
    el("span", { class: "key gain" }),
    el("span", { text: "XP được" }),
    el("span", { class: "key loss" }),
    el("span", { text: "XP mất" }),
  ]);
  const body: Node[] = [
    el("h3", { class: "chart-title", text: "Nỗ lực: XP mỗi ngày" }),
    amountEl("p", { class: "muted card-text" }, vm.xpText),
    xpChartSvg(vm.days),
    legend,
    el("h3", { class: "chart-title", text: "Trình độ: A1 → C2" }),
    amountEl("p", { class: "muted card-text" }, vm.levelText),
  ];
  if (level) body.push(levelChartSvg(vm.days, level));
  return body;
}
