/**
 * Competency: what the learner can do, six skills on one scale (0..600, 100 per CEFR band) and
 * the overall level. It is never mixed with XP, which is effort. A skill without enough
 * evidence yet is "đang đo": it gets no number.
 */

import { el } from "./dom";
import { nextStageName } from "./dragon";
import { type LineIcon, lineIcon } from "./icons";

export interface AbilityShown {
  readonly skill: string;
  readonly points: number;
  readonly band: string;
  readonly measured: boolean;
  readonly declining: boolean;
  readonly atGate: boolean;
  readonly lost: number;
  readonly lastEvidenceOn: string | null;
}

export interface CompetencyShown {
  readonly skills: readonly AbilityShown[];
  readonly overall: number | null;
  readonly band: string | null;
}

export const SKILL_LOOK: Readonly<
  Record<string, { readonly label: string; readonly tone: string; readonly icon: LineIcon }>
> = {
  listening: { label: "Nghe", tone: "sky", icon: "ear" },
  fluency: { label: "Lưu loát", tone: "coral", icon: "audio" },
  grammar: { label: "Ngữ pháp", tone: "teal", icon: "check" },
  pronunciation: { label: "Phát âm", tone: "violet", icon: "mic" },
  vocabulary: { label: "Từ vựng", tone: "sun", icon: "words" },
  interaction: { label: "Tương tác", tone: "teal", icon: "chat" },
};

const BANDS = ["A1", "A2", "B1", "B2", "C1", "C2"] as const;
const POINTS_PER_BAND = 100;
/** The chart always shows the whole road, A1 to the top of C1 (C2 sits on the edge). */
export const FULL_SCALE = 500;

export function skillLabel(skill: string): string {
  return SKILL_LOOK[skill]?.label ?? skill;
}

export interface SkillRowView {
  readonly key: string;
  readonly label: string;
  readonly tone: string;
  readonly icon: LineIcon;
  /** "235" or "đang đo". */
  readonly value: string;
  readonly band: string;
  /** What to know about it right now ("" when nothing). */
  readonly note: string;
  readonly noteKind: "" | "pending" | "declining" | "gate";
  readonly measured: boolean;
  readonly points: number;
  /** Where the skill stood before a lesson (the report shows the change); null otherwise. */
  readonly before?: number | null;
}

export interface CompetencyCardView {
  readonly overall: string;
  readonly band: string;
  readonly scale: number;
  readonly rings: readonly { readonly at: number; readonly label: string }[];
  readonly rows: readonly SkillRowView[];
  /** The breakthrough's threshold (points every skill needs), drawn as a dashed ring. */
  readonly threshold: number | null;
}

function nextBand(band: string): string {
  const at = BANDS.indexOf(band as (typeof BANDS)[number]);
  return BANDS[Math.min(BANDS.length - 1, at + 1)] ?? band;
}

export function skillRow(s: AbilityShown): SkillRowView {
  const look = SKILL_LOOK[s.skill] ?? { label: s.skill, tone: "teal", icon: "target" as const };
  let note = "";
  let noteKind: SkillRowView["noteKind"] = "";
  if (!s.measured) {
    note = "đang đo";
    noteKind = "pending";
  } else if (s.declining) {
    note = `đang giảm (−${s.lost}), cần ôn`;
    noteKind = "declining";
  } else if (s.atGate) {
    const next = nextStageName(s.band);
    note = next ? `đỉnh ${s.band}: chờ thi lên ${next}` : `đỉnh ${s.band}`;
    noteKind = "gate";
  }
  return {
    key: s.skill,
    label: look.label,
    tone: look.tone,
    icon: look.icon,
    value: s.measured ? String(s.points) : "đang đo",
    band: s.measured ? s.band : "",
    note: noteKind === "pending" ? "" : note,
    noteKind,
    measured: s.measured,
    points: s.measured ? s.points : 0,
  };
}

export function competencyCardView(
  c: CompetencyShown,
  threshold: number | null = null,
): CompetencyCardView {
  const rows = c.skills.map(skillRow);
  const scale = FULL_SCALE;
  const rings = Array.from({ length: scale / POINTS_PER_BAND }, (_, i) => ({
    at: (i + 1) * POINTS_PER_BAND,
    label: BANDS[i] ?? "",
  }));
  return {
    overall: c.overall === null ? "đang đo" : String(c.overall),
    band: c.band ?? "",
    scale,
    rings,
    rows,
    threshold: threshold !== null && threshold > 0 && threshold <= scale ? threshold : null,
  };
}

const NS = "http://www.w3.org/2000/svg";
const CENTER = 130;
const RADIUS = 88;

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

/** A point at `share` (0..1) of the radius toward corner `i` of `n` (corner 0 is up). */
export function radarPoint(i: number, n: number, share: number): { x: number; y: number } {
  const rad = (2 * Math.PI * i) / n;
  const r = RADIUS * Math.max(0, Math.min(1.5, share));
  return { x: CENTER + r * Math.sin(rad), y: CENTER - r * Math.cos(rad) };
}

function ring(n: number, share: number): string {
  return Array.from({ length: n }, (_, i) => {
    const p = radarPoint(i, n, share);
    return `${p.x.toFixed(1)},${p.y.toFixed(1)}`;
  }).join(" ");
}

export function competencyRadar(vm: CompetencyCardView): SVGSVGElement {
  const n = vm.rows.length;
  const svg = node("svg", { class: "radar", viewBox: "0 0 260 260", role: "img" });
  const said = vm.rows.map((r) => `${r.label} ${r.value}${r.band ? ` ${r.band}` : ""}`).join(", ");
  svg.append(node("title", {}, `Năng lực: ${said}`));
  for (const r of vm.rings) {
    svg.append(node("polygon", { class: "tri-grid", points: ring(n, r.at / vm.scale) }));
    const at = radarPoint(0, n, r.at / vm.scale);
    svg.append(node("text", { class: "radar-ring", x: `${at.x + 4}`, y: `${at.y + 11}` }, r.label));
  }
  if (vm.threshold !== null) {
    const at = vm.threshold / vm.scale;
    svg.append(node("polygon", { class: "radar-threshold", points: ring(n, at) }));
    const mark = radarPoint(Math.floor(n / 2), n, at);
    svg.append(
      node(
        "text",
        { class: "radar-threshold-label", x: `${mark.x + 4}`, y: `${mark.y - 4}` },
        "ngưỡng để thi",
      ),
    );
  }
  const share = (points: number): number => Math.min(1, points / vm.scale);
  const outline = (pick: (r: SkillRowView) => number): string =>
    vm.rows
      .map((r, i) => {
        const p = radarPoint(i, n, share(pick(r)));
        return `${p.x.toFixed(1)},${p.y.toFixed(1)}`;
      })
      .join(" ");
  if (vm.rows.some((r) => typeof r.before === "number" && r.before !== r.points)) {
    // before the lesson: a dashed outline under the new shape
    svg.append(
      node("polygon", { class: "tri-before", points: outline((r) => r.before ?? r.points) }),
    );
  }
  svg.append(node("polygon", { class: "tri-shape", points: outline((r) => r.points) }));
  vm.rows.forEach((r, i) => {
    const dot = radarPoint(i, n, share(r.points));
    // a skill still being measured is a hollow dot at the centre: colour is not the only sign
    const kind = r.measured ? "tri-dot" : "tri-dot pending";
    svg.append(
      node("circle", { class: `${kind} ${r.tone}`, cx: `${dot.x}`, cy: `${dot.y}`, r: "5" }),
    );
    const at = radarPoint(i, n, 1.3);
    svg.append(
      node("text", { class: `tri-label ${r.tone}`, x: `${at.x}`, y: `${at.y + 4}` }, r.label),
    );
  });
  return svg;
}

function row(r: SkillRowView): HTMLElement {
  const value = el("span", { class: `skill-value${r.measured ? "" : " pending"}`, text: r.value });
  const children: Node[] = [
    el("span", { class: `icon-badge small ${r.tone}` }, [lineIcon(r.icon, 16)]),
    el("span", { class: "skill-name", text: r.label }),
    value,
  ];
  if (r.band) children.push(el("span", { class: "skill-band", text: r.band }));
  if (r.note) children.push(el("span", { class: `skill-note ${r.noteKind}`, text: r.note }));
  return el("li", { class: "skill-row", "data-skill": r.key }, children);
}

/** The body of the "Năng lực" card: overall level, the radar, one row per skill. */
export function competencyBody(
  c: CompetencyShown,
  threshold: number | null = null,
): readonly Node[] {
  const vm = competencyCardView(c, threshold);
  const head = el("p", { class: "competency-overall" }, [
    el("span", { class: "muted", text: "Tổng quan" }),
    el("strong", { class: vm.band ? "" : "pending", text: vm.overall }),
    ...(vm.band ? [el("span", { class: "skill-band", text: vm.band })] : []),
  ]);
  return [
    head,
    competencyRadar(vm),
    el("ul", { class: "skill-rows" }, vm.rows.map(row)),
    el("p", {
      class: "muted competency-note",
      text: "Năng lực là điều bạn làm được, đo từ các buổi học. Nó không tăng theo XP và giảm dần khi lâu không luyện.",
    }),
  ];
}

export interface EvidenceShown {
  readonly skill: string;
  readonly source: string;
  readonly detail: string;
  readonly weight: number;
  readonly value: number;
  readonly before: number;
  readonly after: number;
}

export interface SkillChangeView {
  readonly key: string;
  readonly label: string;
  readonly tone: string;
  /** "+6", "−4" or "0". */
  readonly delta: string;
  readonly direction: "up" | "down" | "same";
  readonly details: readonly string[];
  /** How much this lesson's evidence could be trusted. */
  readonly trust: string;
}

const STRONG_EVIDENCE = 0.5;
const WEAK_EVIDENCE = 0.2;

/** One line per skill this lesson said something about, in the fixed order of the skills. */
export function skillChanges(evidence: readonly EvidenceShown[]): readonly SkillChangeView[] {
  const order = Object.keys(SKILL_LOOK);
  const skills = [...new Set(evidence.map((e) => e.skill))].sort(
    (a, b) => order.indexOf(a) - order.indexOf(b),
  );
  return skills.map((skill) => {
    const rows = evidence.filter((e) => e.skill === skill);
    const first = rows[0];
    const last = rows[rows.length - 1];
    const change = (last?.after ?? 0) - (first?.before ?? 0);
    const strongest = Math.max(...rows.map((r) => r.weight));
    const look = SKILL_LOOK[skill] ?? { label: skill, tone: "teal" };
    return {
      key: skill,
      label: look.label,
      tone: look.tone,
      delta: change > 0 ? `+${change}` : change < 0 ? `−${Math.abs(change)}` : "0",
      direction: change > 0 ? "up" : change < 0 ? "down" : "same",
      details: rows.map((r) => r.detail).filter(Boolean),
      trust:
        strongest >= STRONG_EVIDENCE
          ? "bằng chứng tốt"
          : strongest >= WEAK_EVIDENCE
            ? "bằng chứng vừa"
            : "bằng chứng yếu",
    };
  });
}

export function skillChangeList(evidence: readonly EvidenceShown[]): HTMLElement | null {
  const changes = skillChanges(evidence);
  if (changes.length === 0) return null;
  return el("section", { class: "skill-changes", "data-testid": "skill-changes" }, [
    el("h3", { class: "section-title", text: "Năng lực sau buổi này" }),
    el(
      "ul",
      { class: "skill-rows" },
      changes.map((c) =>
        el("li", { class: "skill-row", "data-skill": c.key }, [
          el("span", { class: "skill-name", text: c.label }),
          el("span", { class: `skill-delta ${c.direction}`, text: c.delta }),
          el("span", { class: "skill-note", text: c.trust }),
          ...(c.details.length > 0
            ? [el("span", { class: "muted skill-detail", text: c.details.join(" · ") })]
            : []),
        ]),
      ),
    ),
  ]);
}

/**
 * The radar of one lesson: skills it measured at their value after it (with where they stood
 * before), the others at today's value.
 */
export function lessonRadarView(
  current: CompetencyShown | null,
  evidence: readonly EvidenceShown[],
): CompetencyCardView | null {
  const skills = Object.keys(SKILL_LOOK);
  const now = new Map((current?.skills ?? []).map((s) => [s.skill, s]));
  if (evidence.length === 0 && now.size === 0) return null;
  const rows = skills.map((skill) => {
    const seen = evidence.filter((e) => e.skill === skill);
    const known = now.get(skill);
    const base = known ? skillRow(known) : skillRow(pendingSkill(skill));
    const first = seen[0];
    const last = seen[seen.length - 1];
    if (!first || !last) return { ...base, before: null };
    return {
      ...base,
      value: String(last.after),
      band: bandOf(last.after),
      measured: true,
      points: last.after,
      before: first.before,
      note: "",
      noteKind: "" as const,
    };
  });
  return { ...competencyCardView({ skills: [], overall: null, band: null }), rows };
}

function pendingSkill(skill: string): AbilityShown {
  return {
    skill,
    points: 0,
    band: "",
    measured: false,
    declining: false,
    atGate: false,
    lost: 0,
    lastEvidenceOn: null,
  };
}

function bandOf(points: number): string {
  return BANDS[Math.max(0, Math.min(BANDS.length - 1, Math.floor(points / POINTS_PER_BAND)))] ?? "";
}

/** The report's radar: this lesson's change on the same six-skill chart as the home page. */
export function lessonRadar(vm: CompetencyCardView): SVGSVGElement {
  const svg = competencyRadar(vm);
  svg.setAttribute("data-testid", "lesson-radar");
  return svg;
}
