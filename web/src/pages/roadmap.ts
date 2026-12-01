/**
 * The roadmap as a winding road from top to bottom: a station for each level (what the level
 * means, in one line), the level's skills as stops along the road, and the finish flag at the
 * end. A pin shows where the learner is. Tapping a stop opens it with a "practise" button.
 */
import type { Roadmap } from "../api/schemas";
import { el, replaceChildren } from "../ui/dom";
import { dragonArt, stageName } from "../ui/dragon";
import { lineIcon, missionLook } from "../ui/icons";
import { MISSION_TYPE_VI } from "../ui/mission-card";
import { FINISH, type LevelInfo, levelInfo } from "./levels";
import { errorBox } from "./profiles";
import { renderGates, renderScenery, renderSigns, sceneryLayout } from "./road-scenery";

/** The road is drawn in a box of this width; wide screens get a wider zigzag. */
export const ROAD_WIDTH = 360;
export const WIDE_ROAD_WIDTH = 860;
const STATION_GAP = 180; // room for a station card
const STOP_GAP = 122;
const WIDE_STOP_GAP = 100;
const BEFORE_STATION = 96; // room for the last stop's name and the exam barrier before the next station
const TOP = 74;
// sideways swing of the stops (share of half the width): the road zigzags left and right
const SWING = [-0.45, -0.62, -0.45, 0, 0.45, 0.62, 0.45, 0];
const WIDE_SWING = [-0.42, -0.72, -0.42, 0, 0.42, 0.72, 0.42, 0];

export interface SkillNode {
  readonly id: string;
  readonly missionTypes: readonly string[];
  readonly title: string;
  readonly strand: "speak" | "listen";
  readonly percent: number;
  readonly mastered: boolean;
  readonly locked: boolean;
}

export interface LevelBlock {
  readonly level: string;
  readonly info: LevelInfo;
  readonly state: "locked" | "open" | "done";
  readonly caption: string;
  readonly current: boolean;
  readonly mastered: number;
  readonly skills: readonly SkillNode[];
}

export interface SkillDetail {
  readonly id: string;
  readonly missionTypes: readonly string[];
  readonly title: string;
  readonly canDo: string;
  readonly progressText: string;
  readonly locked: boolean;
}

export type RoadNode =
  | { readonly kind: "station"; readonly x: number; readonly y: number; readonly block: LevelBlock }
  | { readonly kind: "stop"; readonly x: number; readonly y: number; readonly skill: SkillNode }
  | { readonly kind: "finish"; readonly x: number; readonly y: number };

export interface RoadmapViewModel {
  readonly state: "loading" | "error" | "ready";
  readonly width: number;
  readonly vehicle: LevelInfo | null; // the stretch the learner is on
  readonly levels: readonly LevelBlock[];
  readonly nodes: readonly RoadNode[];
  readonly height: number;
  readonly path: string;
  readonly travelled: string; // the part of the road already walked
  readonly here: string | null; // the skill to work on next
  readonly selected: SkillDetail | null;
  readonly error: string | null;
}

const CAPTION: Readonly<Record<LevelBlock["state"], string>> = {
  locked: "Chưa mở",
  open: "Đang đi",
  done: "Đã qua",
};

/** "can describe their day" (written for Claude) -> "I can describe my day" (for the learner). */
export function firstPerson(canDo: string): string {
  const mine = canDo
    .replace(/\bthemselves\b/g, "myself")
    .replace(/\btheir\b/g, "my")
    .replace(/\bthey\b/g, "I");
  return `I ${mine}`;
}

/** A smooth curve through the points (Catmull-Rom turned into cubic Béziers). */
export function smoothPath(points: readonly { x: number; y: number }[]): string {
  if (points.length === 0) return "";
  const [first] = points;
  let d = `M${first?.x},${first?.y}`;
  for (let i = 0; i < points.length - 1; i++) {
    const p0 = points[i - 1] ?? points[i];
    const p1 = points[i];
    const p2 = points[i + 1];
    const p3 = points[i + 2] ?? p2;
    if (!p0 || !p1 || !p2 || !p3) continue;
    const c1 = { x: p1.x + (p2.x - p0.x) / 6, y: p1.y + (p2.y - p0.y) / 6 };
    const c2 = { x: p2.x - (p3.x - p1.x) / 6, y: p2.y - (p3.y - p1.y) / 6 };
    d += ` C${c1.x.toFixed(1)},${c1.y.toFixed(1)} ${c2.x.toFixed(1)},${c2.y.toFixed(1)} ${p2.x},${p2.y}`;
  }
  return d;
}

function blocks(roadmap: Roadmap): LevelBlock[] {
  return roadmap.levels.map((lv) => ({
    level: lv.level,
    info: levelInfo(lv.level) ?? { ...FINISH, code: lv.level },
    state: lv.state,
    caption:
      lv.state === "locked"
        ? CAPTION.locked
        : lv.state === "done" && lv.mastered < 6
          ? "Đã qua theo trình độ của bạn"
          : `${CAPTION[lv.state]} · ${lv.mastered}/8`,
    current: lv.level === roadmap.current,
    mastered: lv.mastered,
    skills: lv.skills.map((s) => ({
      id: s.id,
      missionTypes: s.missionTypes,
      title: s.titleVi,
      strand: s.strand,
      percent: Math.max(0, Math.min(100, s.mastery)),
      mastered: s.mastered,
      locked: lv.state === "locked",
    })),
  }));
}

/** Where every station and stop sits on the road (pure). */
export function layoutRoad(
  levels: readonly LevelBlock[],
  wide = false,
): {
  nodes: RoadNode[];
  height: number;
  width: number;
} {
  const width = wide ? WIDE_ROAD_WIDTH : ROAD_WIDTH;
  const center = width / 2;
  const swing = wide ? WIDE_SWING : SWING;
  const gap = wide ? WIDE_STOP_GAP : STOP_GAP;
  const nodes: RoadNode[] = [];
  let y = TOP;
  for (const block of levels) {
    nodes.push({ kind: "station", x: center, y, block });
    y += STATION_GAP;
    block.skills.forEach((skill, i) => {
      const x = center + (swing[i % swing.length] ?? 0) * center;
      nodes.push({ kind: "stop", x: Math.round(x), y, skill });
      y += gap;
    });
    y += BEFORE_STATION;
  }
  nodes.push({ kind: "finish", x: center, y: y + 10 });
  return { nodes, height: y + 120, width };
}

function hereOf(levels: readonly LevelBlock[]): string | null {
  const current = levels.find((l) => l.current);
  return current?.skills.find((s) => !s.mastered)?.id ?? null;
}

export function roadmapView(
  roadmap: Roadmap | null,
  error: string | null,
  selectedId: string | null = null,
  wide = false,
): RoadmapViewModel {
  if (roadmap === null) {
    const state = error ? "error" : "loading";
    return {
      state,
      width: ROAD_WIDTH,
      vehicle: null,
      levels: [],
      nodes: [],
      height: 0,
      path: "",
      travelled: "",
      here: null,
      selected: null,
      error,
    };
  }
  const levels = blocks(roadmap);
  const { nodes, height, width } = layoutRoad(levels, wide);
  const here = hereOf(levels);
  const hereIndex = nodes.findIndex((n) => n.kind === "stop" && n.skill.id === here);
  const walked = hereIndex >= 0 ? nodes.slice(0, hereIndex + 1) : [];
  let selected: SkillDetail | null = null;
  for (const lv of roadmap.levels) {
    const s = lv.skills.find((k) => k.id === selectedId);
    if (s) {
      selected = {
        id: s.id,
        missionTypes: s.missionTypes,
        title: s.titleVi,
        canDo: s.canDoEn,
        progressText:
          s.ratings === 0
            ? "Chưa luyện lần nào"
            : `Thành thạo ${s.mastery}% sau ${s.ratings} lần chấm${s.mastered ? " · Đã đạt" : ""}`,
        locked: lv.state === "locked",
      };
    }
  }
  return {
    state: "ready",
    width,
    vehicle: levels.find((l) => l.current)?.info ?? null,
    levels,
    nodes,
    height,
    path: smoothPath(nodes),
    travelled: smoothPath(walked),
    here,
    selected,
    error,
  };
}

export interface RoadmapHandlers {
  readonly onSelect: (skillId: string) => void;
  readonly onPractice: (skillId: string, type?: string) => void;
  readonly onRetry: () => void;
  readonly onClose?: () => void;
}

const NS = "http://www.w3.org/2000/svg";

function roadSvg(vm: RoadmapViewModel): SVGSVGElement {
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("class", "road-svg");
  svg.setAttribute("viewBox", `0 0 ${vm.width} ${vm.height}`);
  svg.setAttribute("aria-hidden", "true");
  // the road stretches with the column; heights stay in pixels like the stops
  svg.setAttribute("preserveAspectRatio", "none");
  for (const [cls, d] of [
    ["road-edge", vm.path],
    ["road-bed", vm.path],
    ["road-line", vm.path],
    ["road-walked", vm.travelled],
  ] as const) {
    if (!d) continue;
    const p = document.createElementNS(NS, "path");
    p.setAttribute("class", cls);
    p.setAttribute("d", d);
    svg.append(p);
  }
  return svg;
}

function place(node: HTMLElement, x: number, y: number, width: number): HTMLElement {
  node.style.left = `${(x / width) * 100}%`;
  node.style.top = `${y}px`;
  return node;
}

function station(block: LevelBlock): HTMLElement {
  const { info } = block;
  const fill = el("span", { class: "mini-fill" });
  fill.style.width = `${Math.round((block.mastered / 8) * 100)}%`;
  const badge = el(
    "span",
    { class: `station-badge dragon ${info.tone}`, title: stageName(info.code) },
    [dragonArt(info.code, 40)],
  );
  if (block.state === "locked") {
    badge.append(el("span", { class: "badge-lock" }, [lineIcon("lock", 14)]));
  }
  return el(
    "section",
    {
      class: `level-block station ${block.state}${block.current ? " current" : ""}`,
      "data-level": block.level,
    },
    [
      badge,
      el("div", { class: "station-text" }, [
        el("div", { class: "station-name" }, [
          el("span", { class: `level-code ${info.tone}`, text: info.code }),
          el("strong", { text: `${stageName(info.code)} · ${info.name}` }),
        ]),
        el("p", { class: "station-meaning", text: info.meaning }),
        el("div", { class: "station-foot" }, [
          el("span", { class: `mini-bar ${info.tone}` }, [fill]),
          el("span", { class: "station-caption", text: block.caption }),
        ]),
      ]),
    ],
  );
}

function stop(skill: SkillNode, here: LevelInfo | null, selected: boolean, on: RoadmapHandlers) {
  const glyph = skill.locked
    ? lineIcon("lock", 22)
    : skill.mastered
      ? lineIcon("check", 26)
      : lineIcon(skill.strand === "speak" ? "mic" : "ear", 24);
  const ring = el("span", { class: "stop-ring" }, [glyph]);
  ring.style.setProperty("--p", String(skill.percent));
  const label = `${skill.title}, ${skill.percent}%${skill.locked ? ", chưa mở" : ""}`;
  const children: Node[] = [ring, el("span", { class: "skill-title", text: skill.title })];
  if (here) {
    children.unshift(el("span", { class: "here-pin" }, [dragonArt(here.code, 20), "Bạn ở đây"]));
  }
  const button = el(
    "button",
    {
      class: `skill stop ${skill.strand}${skill.mastered ? " mastered" : ""}${
        skill.locked ? " locked" : ""
      }${selected ? " selected" : ""}${here ? " here" : ""}`,
      type: "button",
      "aria-label": label,
      "aria-pressed": String(selected),
      "data-skill": skill.id,
    },
    children,
  );
  button.addEventListener("click", () => on.onSelect(skill.id));
  return button;
}

function detailPanel(detail: SkillDetail, on: RoadmapHandlers): HTMLElement {
  // one button per kind of challenge that trains this skill
  const choices = (detail.missionTypes.length > 0 ? detail.missionTypes : ["free_talk"]).map(
    (type, n) => {
      const look = missionLook(type);
      const button = el(
        "button",
        {
          class: `practice-choice ${look.tone}`,
          type: "button",
          ...(n === 0 ? { "data-testid": "practice-skill" } : {}),
        },
        [lineIcon(look.icon, 20), el("span", { text: MISSION_TYPE_VI[type] ?? "Luyện" })],
      );
      button.addEventListener("click", () => on.onPractice(detail.id, type));
      return button;
    },
  );
  const practice = el("div", { class: "practice-choices" }, choices);
  const close = el("button", { class: "icon-button", type: "button", "aria-label": "Đóng" }, [
    lineIcon("close", 18),
  ]);
  close.addEventListener("click", () => on.onClose?.());
  const children: Node[] = [
    el("header", { class: "card-head" }, [
      el("h2", { class: "section-title", text: detail.title }),
      close,
    ]),
    el("p", { class: "goal-en", lang: "en", text: `“${firstPerson(detail.canDo)}.”` }),
    el("p", { class: "muted", text: detail.progressText }),
  ];
  if (detail.locked) {
    children.push(
      el("p", { class: "muted", text: "Kỹ năng này chưa mở, nhưng bạn vẫn thử được." }),
    );
  }
  children.push(practice);
  return el("section", { class: "sheet skill-detail", "data-testid": "skill-detail" }, children);
}

export function renderRoadmap(root: HTMLElement, vm: RoadmapViewModel, on: RoadmapHandlers): void {
  const children: Node[] = [
    el("header", { class: "page-head" }, [
      el("h1", { class: "page-title", text: "Lộ trình" }),
      el("p", {
        class: "muted",
        text: "Mỗi điểm dừng là một kỹ năng. Đi hết một đoạn đường, rồng của bạn lớn thêm một giai đoạn.",
      }),
    ]),
  ];
  if (vm.state === "loading") children.push(el("p", { class: "muted", text: "Đang tải…" }));
  if (vm.error) children.push(errorBox(vm.error, on.onRetry));
  if (vm.state === "ready") {
    const jump = vm.levels.map((lv) => {
      const b = el(
        "button",
        {
          class: `jump ${lv.info.tone}${lv.current ? " current" : ""}`,
          type: "button",
          "aria-label": `Tới ${stageName(lv.level)} (${lv.level}) · ${lv.info.name}`,
        },
        [dragonArt(lv.level, 18), el("span", { text: lv.level })],
      );
      b.addEventListener("click", () => {
        const target = root.querySelector<HTMLElement>(`[data-level="${lv.level}"]`);
        if (target && typeof target.scrollIntoView === "function") {
          target.scrollIntoView({ block: "start", behavior: "smooth" });
        }
      });
      return b;
    });
    children.push(el("nav", { class: "road-jump", "aria-label": "Các giai đoạn" }, jump));
    const w = vm.width;
    const land = sceneryLayout(vm.levels, vm.nodes, vm.height, w);
    const road = el("div", { class: w > ROAD_WIDTH ? "road wide" : "road" }, [
      roadSvg(vm),
      ...renderSigns(land),
      ...renderGates(land),
    ]);
    road.style.height = `${vm.height}px`;
    // the land spans the whole page; the road runs down its middle
    const country = el("div", { class: "road-land" }, [renderScenery(land), road]);
    for (const node of vm.nodes) {
      if (node.kind === "station") {
        road.append(place(station(node.block), node.x, node.y, w));
      } else if (node.kind === "stop") {
        const here = node.skill.id === vm.here ? vm.vehicle : null;
        const s = stop(node.skill, here, vm.selected?.id === node.skill.id, on);
        road.append(place(s, node.x, node.y, w));
      } else {
        const finish = el("div", { class: "finish" }, [
          el("span", { class: "station-badge dragon sun", title: stageName(FINISH.code) }, [
            dragonArt(FINISH.code, 44),
          ]),
          el("strong", { text: `${FINISH.code} · ${FINISH.name}` }),
          el("span", { class: "muted", text: FINISH.meaning }),
        ]);
        road.append(place(finish, node.x, node.y, w));
      }
    }
    children.push(country);
  }
  if (vm.selected) children.push(detailPanel(vm.selected, on));
  replaceChildren(root, [el("div", { class: "roadmap", "data-testid": "roadmap" }, children)]);
}

/** Bring the "you are here" stop into view (first visit of the page). */
export function scrollToHere(root: HTMLElement): void {
  const here = root.querySelector<HTMLElement>(".stop.here");
  if (here && typeof here.scrollIntoView === "function") {
    here.scrollIntoView({ block: "center", behavior: "smooth" });
  }
}
