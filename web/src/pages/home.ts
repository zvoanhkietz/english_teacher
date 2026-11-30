/**
 * Home dashboard: one big "talk now" button, then the learner's day at a glance (level, streak,
 * minutes today, XP this week), where they are on the roadmap, the Speaking / Listening /
 * Vocabulary triangle, three topic ideas and the last seven days. Few words, many pictures.
 */
import type { Home, Mission } from "../api/schemas";
import { activityChart, type DayBar, dayBars } from "../ui/activity";
import { el, replaceChildren } from "../ui/dom";
import { type LineIcon, lineIcon, missionLook } from "../ui/icons";
import { MISSION_TYPE_VI } from "../ui/mission-card";
import { skillTriangle, type TriangleScores } from "../ui/radar";
import { type XpBarView, xpBarView } from "../ui/xp";
import { type LessonRow, lessonRow } from "./format";
import { LEVELS, type LevelInfo, levelInfo } from "./levels";
import { errorBox } from "./profiles";

export interface TopicCard {
  readonly id: string;
  readonly icon: LineIcon;
  readonly tone: string;
  readonly kind: string;
  readonly title: string;
  readonly why: string;
}

export interface StatTile {
  readonly key: string;
  readonly icon: LineIcon;
  readonly tone: string;
  readonly value: string;
  readonly label: string;
  readonly percent: number | null; // a small progress bar under the value
}

export interface Station {
  readonly info: LevelInfo;
  readonly mastered: number;
  readonly total: number;
  readonly index: number; // which of the four stations
}

export interface GoalCard {
  readonly title: string;
  readonly meaning: string;
  readonly timeText: string;
  readonly progressText: string;
  readonly percent: number;
  readonly paceText: string;
  readonly status: string;
  readonly tone: "teal" | "coral" | "sun";
}

export function goalCard(goal: NonNullable<Home["goal"]>): GoalCard {
  const info = levelInfo(goal.target);
  const status = goal.achieved
    ? "Đã đạt mục tiêu!"
    : goal.overdue
      ? "Đã quá hạn"
      : goal.onTrack
        ? "Đúng nhịp"
        : "Cần tăng tốc";
  return {
    title: `Mục tiêu: ${goal.target}${info ? ` · ${info.name}` : ""}`,
    meaning: info?.meaning ?? "",
    timeText: goal.achieved
      ? "Đặt mục tiêu mới trong Cài đặt nhé."
      : goal.overdue
        ? "Đặt lại thời hạn trong Cài đặt nhé."
        : `Còn ${goal.weeksLeft} tuần`,
    progressText: `${goal.skillsDone}/${goal.skillsTotal} kỹ năng`,
    percent: goal.percent,
    paceText:
      goal.achieved || goal.lessonsPerWeek === 0
        ? ""
        : `Nhịp gợi ý: khoảng ${goal.lessonsPerWeek} buổi mỗi tuần`,
    status,
    tone: goal.achieved ? "sun" : goal.onTrack && !goal.overdue ? "teal" : "coral",
  };
}

export interface HomeViewModel {
  readonly state: "loading" | "error" | "ready";
  readonly greeting: string;
  readonly subtitle: string;
  readonly startLabel: string;
  readonly first: boolean;
  readonly stats: readonly StatTile[];
  readonly station: Station | null;
  /** The learner's goal and pace; null = none set yet. */
  readonly target: GoalCard | null;
  readonly triangle: TriangleScores | null;
  readonly bars: readonly DayBar[];
  readonly goal: number;
  readonly lessons: readonly LessonRow[];
  readonly emptyText: string | null;
  readonly canSeeAll: boolean;
  readonly error: string | null;
  readonly xp: XpBarView | null;
  /** Three topic ideas (none before the first lesson: that one is for getting to know Emma). */
  readonly topics: readonly TopicCard[];
  /** The newest graded lesson: its score and what to practise next. */
  readonly last: {
    readonly id: string;
    readonly score: number;
    readonly focus: readonly string[];
  } | null;
}

export function topicCard(m: Mission): TopicCard {
  const look = missionLook(m.type);
  return {
    id: m.id,
    icon: look.icon,
    tone: look.tone,
    kind: MISSION_TYPE_VI[m.type] ?? "Trò chuyện",
    title: m.titleVi,
    why: m.whyVi || m.skillTitleVi,
  };
}

export function greetingFor(hour: number): string {
  if (hour < 5) return "Chào bạn";
  if (hour < 11) return "Chào buổi sáng";
  if (hour < 14) return "Chào buổi trưa";
  if (hour < 18) return "Chào buổi chiều";
  return "Chào buổi tối";
}

function stats(home: Home): StatTile[] {
  const goal = home.profile.dailyGoalMin;
  const today = home.activity.at(-1)?.minutes ?? 0;
  const game = home.game;
  return [
    {
      key: "level",
      icon: "star",
      tone: "sun",
      value: game ? `Cấp ${game.level}` : "Cấp 1",
      label: game ? `${game.xp}/${game.xpNeeded} XP` : "0 XP",
      percent: game ? Math.round((game.xp / Math.max(1, game.xpNeeded)) * 100) : 0,
    },
    {
      key: "streak",
      icon: "flame",
      tone: "coral",
      value: String(game?.streak ?? 0),
      label: "ngày liên tiếp",
      percent: null,
    },
    {
      key: "today",
      icon: "clock",
      tone: "teal",
      value: `${today}/${goal}`,
      label: "phút hôm nay",
      percent: Math.min(100, Math.round((today / Math.max(1, goal)) * 100)),
    },
    {
      key: "week",
      icon: "zap",
      tone: "violet",
      value: `${home.weekXp >= 0 ? "+" : ""}${home.weekXp}`,
      label: "XP tuần này",
      percent: null,
    },
  ];
}

function emptyView(error: string | null): HomeViewModel {
  return {
    state: error ? "error" : "loading",
    greeting: "",
    subtitle: "",
    startLabel: "Bắt đầu nói",
    first: false,
    stats: [],
    station: null,
    target: null,
    triangle: null,
    bars: [],
    goal: 10,
    lessons: [],
    emptyText: null,
    canSeeAll: false,
    error,
    xp: null,
    topics: [],
    last: null,
  };
}

export function homeView(home: Home | null, now: Date, error: string | null): HomeViewModel {
  if (home === null) return emptyView(error);
  const first = home.totalLessons === 0;
  const graded = home.recentLessons.find((x) => x.overall !== null);
  const info = levelInfo(home.roadmap?.level);
  return {
    state: "ready",
    greeting: `${greetingFor(now.getHours())}, ${home.profile.name}!`,
    subtitle: first
      ? "Buổi đầu chỉ là làm quen. Cứ nói tự nhiên nhé."
      : `Bạn đã học ${home.totalLessons} buổi. Hôm nay nói chuyện tiếp nhé!`,
    startLabel: first ? "Gặp Emma lần đầu" : "Nói tự do",
    first,
    stats: stats(home),
    station:
      info && home.roadmap
        ? {
            info,
            mastered: home.roadmap.mastered,
            total: home.roadmap.total,
            index: LEVELS.indexOf(info),
          }
        : null,
    target: home.goal ? goalCard(home.goal) : null,
    triangle: home.triangle,
    bars: dayBars(home.activity, home.profile.dailyGoalMin),
    goal: home.profile.dailyGoalMin,
    lessons: home.recentLessons.map((x) => lessonRow(x, now)),
    emptyText: first ? "Chưa có buổi học nào." : null,
    canSeeAll: home.totalLessons > home.recentLessons.length,
    error,
    xp: home.game ? xpBarView(home.game) : null,
    topics: first ? [] : home.suggestions.slice(0, 3).map(topicCard),
    last: graded
      ? { id: graded.id, score: Math.round(graded.overall ?? 0), focus: graded.focusVi }
      : null,
  };
}

export interface HomeHandlers {
  readonly onStart: () => void;
  readonly onStartTopic: (id: string) => void;
  readonly onSkipTopic: (id: string) => void;
  readonly onOpenLesson: (id: string) => void;
  readonly onSeeAll: () => void;
  readonly onRetry: () => void;
  readonly onRoadmap?: () => void;
  readonly onSetGoal?: () => void;
}

export function lessonList(rows: readonly LessonRow[], onOpen: (id: string) => void): HTMLElement {
  const items = rows.map((row) => {
    const meta = [row.durationText, row.turnsText, row.level].filter(Boolean).join(" · ");
    const item = el("button", { class: "lesson-row", type: "button", "data-lesson": row.id }, [
      el("span", { class: "lesson-icon" }, [lineIcon("mic", 18)]),
      el("span", { class: "lesson-main" }, [
        el("span", { class: "lesson-when", text: row.dateText }),
        el("span", { class: "lesson-meta muted", text: meta }),
        el("span", { class: "lesson-recap", text: row.recap }),
      ]),
      el("span", {
        class: row.score === null ? "lesson-score muted" : "lesson-score",
        text: row.score === null ? row.scoreText : String(row.score),
      }),
    ]);
    item.addEventListener("click", () => onOpen(row.id));
    return item;
  });
  return el("div", { class: "lesson-list", "data-testid": "lesson-list" }, items);
}

/** A card with a small coloured icon in front of its title. */
export function card(
  title: string,
  icon: LineIcon,
  tone: string,
  body: readonly Node[],
  extra: Record<string, string> = {},
): HTMLElement {
  return el("section", { class: `sheet card-${tone}`, ...extra }, [
    el("header", { class: "card-head" }, [
      el("span", { class: `icon-badge ${tone}` }, [lineIcon(icon, 18)]),
      el("h2", { class: "section-title", text: title }),
    ]),
    ...body,
  ]);
}

function hero(vm: HomeViewModel, on: HomeHandlers): HTMLElement {
  const start = el(
    "button",
    { class: "primary big", type: "button", "data-testid": "start-lesson" },
    [lineIcon("mic", 22), el("span", { text: vm.startLabel })],
  );
  start.addEventListener("click", on.onStart);
  const portrait = el("img", { class: "hero-emma", src: "/emma.jpg", alt: "", loading: "lazy" });
  portrait.addEventListener("error", () => portrait.remove());
  return el("section", { class: "hero" }, [
    el("div", { class: "hero-text" }, [
      el("h1", { class: "page-title", text: vm.greeting }),
      el("p", { class: "hero-sub", text: vm.subtitle }),
      start,
    ]),
    el("div", { class: "hero-art", "aria-hidden": "true" }, [
      el("span", { class: "blob one" }),
      el("span", { class: "blob two" }),
      portrait,
    ]),
  ]);
}

function statRow(tiles: readonly StatTile[]): HTMLElement {
  return el(
    "div",
    { class: "stat-row" },
    tiles.map((t) => {
      const children: Node[] = [
        el("span", { class: `icon-badge ${t.tone}` }, [lineIcon(t.icon, 20)]),
        el("strong", { class: "stat-value", text: t.value }),
        el("span", { class: "stat-label", text: t.label }),
      ];
      if (t.percent !== null) {
        const fill = el("span", { class: "mini-fill" });
        fill.style.width = `${t.percent}%`;
        children.push(el("span", { class: `mini-bar ${t.tone}` }, [fill]));
      }
      return el("div", { class: `stat ${t.tone}`, "data-stat": t.key }, children);
    }),
  );
}

function stationCard(s: Station, onOpen?: () => void): HTMLElement {
  const dots = LEVELS.map((lv, i) =>
    el(
      "span",
      {
        class: `station-dot${i < s.index ? " passed" : ""}${i === s.index ? " here" : ""}`,
        title: `${lv.code} · ${lv.name}`,
      },
      [el("span", { text: lv.code })],
    ),
  );
  const fill = el("span", { class: "mini-fill" });
  fill.style.width = `${Math.round((s.mastered / Math.max(1, s.total)) * 100)}%`;
  const open = el("button", { class: "ghost small", type: "button" }, [
    el("span", { text: "Xem lộ trình" }),
    lineIcon("chevron", 16),
  ]);
  if (onOpen) open.addEventListener("click", onOpen);
  return card(
    `Trạm ${s.info.code} · ${s.info.name}`,
    "route",
    s.info.tone,
    [
      el("p", { class: "muted card-text", text: s.info.meaning }),
      el("div", { class: "station-track" }, dots),
      el("div", { class: "station-progress" }, [
        el("span", { class: `mini-bar ${s.info.tone}` }, [fill]),
        el("span", { class: "muted", text: `${s.mastered}/${s.total} kỹ năng` }),
      ]),
      open,
    ],
    { "data-testid": "station" },
  );
}

function goalSection(goal: GoalCard | null, onSet?: () => void): HTMLElement {
  if (goal === null) {
    const set = el("button", { class: "ghost small", type: "button" }, [
      el("span", { text: "Đặt mục tiêu" }),
      lineIcon("chevron", 16),
    ]);
    if (onSet) set.addEventListener("click", onSet);
    return card(
      "Bạn muốn đạt trình độ nào?",
      "flag",
      "sun",
      [
        el("p", {
          class: "muted card-text",
          text: "Đặt đích đến và thời hạn để biết mỗi tuần cần học bao nhiêu.",
        }),
        set,
      ],
      { "data-testid": "goal" },
    );
  }
  const fill = el("span", { class: "mini-fill" });
  fill.style.width = `${goal.percent}%`;
  const body: Node[] = [
    el("div", { class: "goal-top" }, [
      el("span", { class: `goal-status ${goal.tone}`, text: goal.status }),
      el("span", { class: "muted", text: goal.timeText }),
    ]),
    el("div", { class: "station-progress" }, [
      el("span", { class: `mini-bar ${goal.tone}` }, [fill]),
      el("span", { class: "muted", text: goal.progressText }),
    ]),
  ];
  if (goal.paceText) body.push(el("p", { class: "goal-pace", text: goal.paceText }));
  return card(goal.title, "flag", goal.tone, body, { "data-testid": "goal" });
}

function triangleCard(t: TriangleScores | null): HTMLElement {
  const body = t
    ? [skillTriangle(t, "Điểm kỹ năng trung bình")]
    : [
        el("div", { class: "empty-art" }, [lineIcon("chart", 36)]),
        el("p", { class: "muted card-text", text: "Học một buổi để xem điểm Nói, Nghe, Từ vựng." }),
      ];
  return card("Kỹ năng của bạn", "target", "violet", body, { "data-testid": "triangle" });
}

function topicSection(topics: readonly TopicCard[], on: HomeHandlers): HTMLElement {
  const cards = topics.map((t) => {
    const start = el(
      "button",
      {
        class: "topic-play",
        type: "button",
        "data-testid": "topic-start",
        "aria-label": `Bắt đầu: ${t.title}`,
      },
      [lineIcon("play", 18), el("span", { text: "Bắt đầu" })],
    );
    start.addEventListener("click", () => on.onStartTopic(t.id));
    const skip = el("button", {
      class: "topic-skip ghost",
      type: "button",
      "aria-label": `Bỏ qua chủ đề ${t.title}`,
    });
    skip.append(lineIcon("close", 16));
    skip.addEventListener("click", () => on.onSkipTopic(t.id));
    return el("article", { class: `topic-card ${t.tone}`, "data-topic": t.id }, [
      el("div", { class: "topic-top" }, [
        el("span", { class: `topic-icon ${t.tone}` }, [lineIcon(t.icon, 26)]),
        skip,
      ]),
      el("span", { class: "topic-kind", text: t.kind }),
      el("h3", { class: "topic-title", text: t.title }),
      el("p", { class: "topic-why", text: t.why }),
      start,
    ]);
  });
  return el("section", { class: "topics", "data-testid": "topics" }, [
    el("h2", { class: "block-title", text: "Hôm nay luyện gì?" }),
    el("div", { class: "topic-grid h-scroll" }, cards),
  ]);
}

function lastCard(last: NonNullable<HomeViewModel["last"]>, onOpen: (id: string) => void) {
  const open = el("button", { class: "ghost small", type: "button" }, [
    el("span", { text: "Xem báo cáo" }),
    lineIcon("chevron", 16),
  ]);
  open.addEventListener("click", () => onOpen(last.id));
  return el("section", { class: "sheet last-lesson", "data-testid": "last-lesson" }, [
    el("div", { class: "score-ring", style: `--p:${last.score}` }, [
      el("strong", { text: String(last.score) }),
    ]),
    el("div", { class: "last-text" }, [
      el("span", { class: "muted", text: "điểm buổi gần nhất" }),
      last.focus.length > 0
        ? el("p", { class: "last-focus" }, [
            lineIcon("target", 16),
            el("span", { text: last.focus[0] ?? "" }),
          ])
        : el("p", { class: "last-focus", text: "Giữ phong độ nhé!" }),
    ]),
    open,
  ]);
}

export function renderHome(root: HTMLElement, vm: HomeViewModel, on: HomeHandlers): void {
  if (vm.state !== "ready") {
    const body = vm.error
      ? errorBox(vm.error, on.onRetry)
      : el("div", { class: "skeleton-page" }, [el("p", { class: "muted", text: "Đang tải…" })]);
    replaceChildren(root, [el("div", { class: "home", "data-testid": "home" }, [body])]);
    return;
  }
  const blocks: Node[] = [hero(vm, on)];
  if (!vm.first) blocks.push(statRow(vm.stats));
  if (vm.topics.length > 0) blocks.push(topicSection(vm.topics, on));
  const grid: Node[] = [];
  if (!vm.first) grid.push(goalSection(vm.target, on.onSetGoal));
  if (vm.station) grid.push(stationCard(vm.station, on.onRoadmap));
  grid.push(triangleCard(vm.triangle));
  if (!vm.first) {
    grid.push(card("7 ngày qua", "chart", "teal", [activityChart(vm.bars, vm.goal)]));
  }
  if (vm.last) grid.push(lastCard(vm.last, on.onOpenLesson));
  blocks.push(el("div", { class: "dash-grid" }, grid));
  const recent: Node[] = [];
  if (vm.emptyText) recent.push(el("p", { class: "muted", text: vm.emptyText }));
  else recent.push(lessonList(vm.lessons, on.onOpenLesson));
  if (vm.canSeeAll) {
    const all = el("button", { class: "ghost small", type: "button" }, [
      el("span", { text: "Xem tất cả" }),
      lineIcon("chevron", 16),
    ]);
    all.addEventListener("click", on.onSeeAll);
    recent.push(all);
  }
  blocks.push(card("Buổi học gần đây", "history", "sky", recent));
  replaceChildren(root, [el("div", { class: "home", "data-testid": "home" }, blocks)]);
}
