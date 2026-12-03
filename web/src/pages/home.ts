/**
 * Home dashboard: one big "talk now" button, then the learner's day at a glance (effort level,
 * streak, minutes today, XP this week), the day's three missions, and two separate books:
 * effort (XP, the week's quest) and competency (what they can do). Few words, many pictures.
 */

import type { Home } from "../api/schemas";
import { activityChart, type DayBar, dayBars } from "../ui/activity";
import { amountEl } from "../ui/amounts";
import { type CompetencyShown, competencyBody, SKILL_LOOK } from "../ui/competency";
import {
  type CourseActions,
  type CourseCardView,
  courseBody,
  courseCardView,
  NO_COURSE_ACTIONS,
} from "../ui/course";
import { el, replaceChildren } from "../ui/dom";
import { dragonArt, stageName } from "../ui/dragon";
import {
  type EffortView,
  effortBody,
  effortView,
  type TodayView,
  todaySection,
  todayView,
} from "../ui/effort";
import {
  type BreakthroughView,
  breakthroughCard,
  breakthroughView,
  type PlacementCardView,
  placementCard,
  placementCardView,
} from "../ui/exams";
import { type LineIcon, lineIcon } from "../ui/icons";
import { infoTip, TERMS } from "../ui/info-tip";
import { type ProgressView, progressBody, progressView } from "../ui/progress-chart";
import { type XpBarView, xpBarView } from "../ui/xp";
import { type XpHistoryView, xpHistoryBody, xpHistoryView } from "../ui/xp-history";
import { type LessonRow, lessonRow } from "./format";
import { type StartAction, startView } from "./home-access";
import { LEVELS, type LevelInfo, levelInfo } from "./levels";
import { errorBox } from "./profiles";
import { allBars, meter, type ScoreBar } from "./report";

export interface StatTile {
  readonly key: string;
  readonly icon: LineIcon;
  /** A drawing in place of the icon: the learner's dragon (A1..C1) on the level tile. */
  readonly dragon?: string;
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
    title: `Mục tiêu: ${stageName(goal.target)} (${goal.target})${info ? ` · ${info.name}` : ""}`,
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
  /** What the main button does: chat, enrol, the placement test, or buy more chat time. */
  readonly startAction: StartAction;
  readonly first: boolean;
  readonly stats: readonly StatTile[];
  readonly station: Station | null;
  /** The learner's goal and pace; null = none set yet. */
  readonly target: GoalCard | null;
  /** What the learner can do (six skills); all "đang đo" before anything is measured. */
  readonly competency: CompetencyShown;
  readonly bars: readonly DayBar[];
  readonly goal: number;
  readonly lessons: readonly LessonRow[];
  readonly emptyText: string | null;
  readonly canSeeAll: boolean;
  readonly error: string | null;
  readonly xp: XpBarView | null;
  /** The day's three missions (none before the first lesson: that one is to meet Emma). */
  readonly today: TodayView | null;
  /** Effort: the XP level and this week's quest. */
  readonly effort: EffortView | null;
  /** The placement test, for a learner who is not placed yet. */
  readonly placement: PlacementCardView | null;
  /** The way into the next band: a full XP bar, six skills far enough, then the exam. */
  readonly breakthrough: BreakthroughView | null;
  /** The course card: none yet (how it works), or the running course. */
  readonly course: CourseCardView | null;
  /** The newest graded lesson: its score, what it is made of and what to practise next. */
  readonly last: {
    readonly id: string;
    readonly score: number;
    readonly focus: readonly string[];
    readonly parts: readonly ScoreBar[];
  } | null;
  /** The last days: XP won and lost, and the level beside it (null before the first lesson). */
  readonly progress: ProgressView | null;
  /** The newest lines of the XP book. */
  readonly xpHistory: XpHistoryView | null;
}

/** Six skills, none measured yet (a server without competency, or a brand-new learner). */
export const NOTHING_MEASURED: CompetencyShown = {
  skills: Object.keys(SKILL_LOOK).map((skill) => ({
    skill,
    points: 0,
    band: "",
    measured: false,
    declining: false,
    atGate: false,
    lost: 0,
    lastEvidenceOn: null,
  })),
  overall: null,
  band: null,
};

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
      dragon: game?.realm ?? "A1",
      value: game ? `Lv ${game.level}/${game.floors}` : "Lv 1/10",
      label: stageName(game?.realm ?? "A1"),
      percent: game ? Math.round((game.bar / Math.max(1, game.barNeeded)) * 100) : 0,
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
      value: `${home.weekXp >= 0 ? "+" : ""}${home.weekXp} XP`,
      label: "tuần này",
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
    startAction: "talk",
    first: false,
    stats: [],
    station: null,
    target: null,
    competency: NOTHING_MEASURED,
    bars: [],
    goal: 10,
    lessons: [],
    emptyText: null,
    canSeeAll: false,
    error,
    xp: null,
    today: null,
    effort: null,
    placement: null,
    breakthrough: null,
    course: null,
    last: null,
    progress: null,
    xpHistory: null,
  };
}

export function homeView(home: Home | null, now: Date, error: string | null): HomeViewModel {
  if (home === null) return emptyView(error);
  const first = home.totalLessons === 0;
  const graded = home.recentLessons.find((x) => x.overall !== null);
  const info = levelInfo(home.roadmap?.level);
  const start = startView(home.access, first);
  return {
    state: "ready",
    greeting: `${greetingFor(now.getHours())}, ${home.profile.name}!`,
    subtitle:
      start.subtitle ??
      (first
        ? "Buổi đầu chỉ là làm quen. Cứ nói tự nhiên nhé."
        : `Bạn đã học ${home.totalLessons} buổi. Hôm nay nói chuyện tiếp nhé!`),
    startLabel: start.label,
    startAction: start.action,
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
    competency: home.competency ?? NOTHING_MEASURED,
    bars: dayBars(home.activity, home.profile.dailyGoalMin),
    goal: home.profile.dailyGoalMin,
    lessons: home.recentLessons.map((x) => lessonRow(x, now)),
    emptyText: first ? "Chưa có buổi học nào." : null,
    canSeeAll: home.totalLessons > home.recentLessons.length,
    error,
    xp: home.game ? xpBarView(home.game) : null,
    today:
      first || home.suggestions.length === 0 || !start.missionsOpen
        ? null
        : todayView(home.suggestions, { earned: home.dayXp, cap: home.dayXpCap }),
    effort: home.game && !first ? effortView(home.game, home.quest) : null,
    // before a course the test cannot start; once enrolled the main button is the test itself
    placement: home.access === null ? placementCardView(home.exams) : null,
    breakthrough: first ? null : breakthroughView(home.exams, home.game),
    course: home.balance === null ? null : courseCardView(home.course, home.balance),
    last: graded
      ? {
          id: graded.id,
          score: Math.round(graded.overall ?? 0),
          focus: graded.focusVi,
          parts: allBars(graded.parts),
        }
      : null,
    progress: first || home.progress.length === 0 ? null : progressView(home.progress),
    xpHistory: home.game && !first ? xpHistoryView(home.ledger, home.ledgerMore, now) : null,
  };
}

export interface HomeHandlers {
  readonly onStart: () => void;
  readonly onStartTopic: (id: string) => void;
  readonly onSkipTopic: (id: string) => void;
  readonly onOpenLesson: (id: string) => void;
  readonly onSeeAll: () => void;
  readonly onRetry: () => void;
  /** "Xem thêm" under the XP history: bring older lines. */
  readonly onMoreXp?: () => void;
  readonly onRoadmap?: () => void;
  readonly onSetGoal?: () => void;
  /** Take the placement test. */
  readonly onPlacement?: () => void;
  /** Enrol in a course (the main button before there is one). */
  readonly onEnroll?: () => void;
  /** Buy more free talk for today (the main button once today's is used up). */
  readonly onBuyFreeTalk?: () => void;
  /** Take the breakthrough exam into the next band. */
  readonly onBreakthrough?: () => void;
  /** The course card's buttons. */
  readonly course?: CourseActions;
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

/** A card with a small coloured icon in front of its title (and an ⓘ when it has a hint). */
export function card(
  title: string,
  icon: LineIcon,
  tone: string,
  body: readonly Node[],
  extra: Record<string, string> = {},
  hint: readonly string[] = [],
): HTMLElement {
  const head: Node[] = [
    el("span", { class: `icon-badge ${tone}` }, [lineIcon(icon, 18)]),
    el("h2", { class: "section-title", text: title }),
  ];
  if (hint.length > 0) head.push(infoTip(`${title} là gì?`, hint));
  return el("section", { class: `sheet card-${tone}`, ...extra }, [
    el("header", { class: "card-head" }, head),
    ...body,
  ]);
}

const START_ICON: Readonly<Record<StartAction, LineIcon>> = {
  talk: "mic",
  enroll: "flag",
  placement: "target",
  buy: "zap",
};

function hero(vm: HomeViewModel, on: HomeHandlers): HTMLElement {
  const start = el(
    "button",
    {
      // buying is an extra, not the day's main step: a small button, not the big orange one
      class: vm.startAction === "buy" ? "ghost" : "primary big",
      type: "button",
      "data-testid": "start-lesson",
    },
    [lineIcon(START_ICON[vm.startAction], 22), el("span", { text: vm.startLabel })],
  );
  start.dataset.action = vm.startAction;
  start.addEventListener("click", () => {
    if (vm.startAction === "enroll") on.onEnroll?.();
    else if (vm.startAction === "placement") on.onPlacement?.();
    else if (vm.startAction === "buy") on.onBuyFreeTalk?.();
    else on.onStart();
  });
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
        t.dragon
          ? el("span", { class: "icon-badge dragon-badge" }, [dragonArt(t.dragon, 34)])
          : el("span", { class: `icon-badge ${t.tone}` }, [lineIcon(t.icon, 20)]),
        amountEl("strong", { class: "stat-value" }, t.value),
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
        title: `${stageName(lv.code)} · ${lv.code} · ${lv.name}`,
        "data-stage": lv.code,
      },
      [dragonArt(lv.code, 30), el("span", { class: "station-dot-code", text: lv.code })],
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
    `${stageName(s.info.code)} (${s.info.code}) · ${s.info.name}`,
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

function competencyCard(c: CompetencyShown, threshold: number | null): HTMLElement {
  const body = competencyBody(c, threshold);
  return card("Năng lực", "target", "violet", body, { "data-testid": "competency" }, TERMS);
}

function courseCard(vm: CourseCardView, on: HomeHandlers): HTMLElement {
  return card(vm.title, "flag", vm.tone, courseBody(vm, on.course ?? NO_COURSE_ACTIONS), {
    "data-testid": "course",
  });
}

function effortCard(vm: EffortView): HTMLElement {
  return card("Nỗ lực", "zap", "sun", effortBody(vm), { "data-testid": "effort" }, TERMS);
}

function lastCard(last: NonNullable<HomeViewModel["last"]>, onOpen: (id: string) => void) {
  const open = el("button", { class: "ghost small", type: "button" }, [
    el("span", { text: "Xem báo cáo" }),
    lineIcon("chevron", 16),
  ]);
  open.addEventListener("click", () => onOpen(last.id));
  const blocks: Node[] = [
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
  ];
  if (last.parts.length > 0) {
    // what the score is made of, one bar a line
    blocks.push(
      el(
        "div",
        { class: "score-parts last-parts", "data-testid": "last-parts" },
        last.parts.map((p) => meter(p.label, p.value)),
      ),
    );
  }
  blocks.push(open);
  return el("section", { class: "sheet last-lesson", "data-testid": "last-lesson" }, blocks);
}

function progressCard(vm: ProgressView): HTMLElement {
  return card("Động lực và trình độ", "trend", "teal", progressBody(vm), {
    "data-testid": "progress",
  });
}

function xpHistoryCard(vm: XpHistoryView, onMore?: () => void): HTMLElement {
  return card("Lịch sử XP", "history", "sun", xpHistoryBody(vm, onMore), {
    "data-testid": "xp-book",
  });
}

/**
 * The dashboard cards, in reading order: the two books first (what you can do, what you did),
 * the latest lesson next to them, then the road and the week. The grid stretches the cards of
 * a row to one height and lets the last one fill the row (styles/report.css .dash-grid).
 */
export function dashCards(vm: HomeViewModel, on: HomeHandlers): HTMLElement[] {
  const cards: HTMLElement[] = [competencyCard(vm.competency, vm.breakthrough?.threshold ?? null)];
  if (vm.last) cards.push(lastCard(vm.last, on.onOpenLesson));
  if (vm.effort) cards.push(effortCard(vm.effort));
  if (vm.progress) cards.push(progressCard(vm.progress));
  if (vm.xpHistory) cards.push(xpHistoryCard(vm.xpHistory, on.onMoreXp));
  if (vm.breakthrough) {
    cards.push(breakthroughCard(vm.breakthrough, () => on.onBreakthrough?.()));
  }
  if (vm.station) cards.push(stationCard(vm.station, on.onRoadmap));
  if (!vm.first) cards.push(goalSection(vm.target, on.onSetGoal));
  if (vm.course) cards.push(courseCard(vm.course, on));
  if (!vm.first) {
    cards.push(card("7 ngày qua", "chart", "teal", [activityChart(vm.bars, vm.goal)]));
  }
  return cards;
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
  if (vm.placement) blocks.push(placementCard(vm.placement, () => on.onPlacement?.()));
  if (!vm.first) blocks.push(statRow(vm.stats));
  if (vm.today) blocks.push(todaySection(vm.today, on));
  blocks.push(el("div", { class: "dash-grid" }, dashCards(vm, on)));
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
