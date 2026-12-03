/**
 * Effort on the home page: the day's three missions, this week's quest and the effort level.
 * Pure view functions + small renderers. Effort is what the learner did (XP); what they can do
 * is the competency card (ui/competency.ts), and the two are never shown as one number.
 */

import type { GameSummary, Mission, Quest } from "../api/schemas";
import { amountEl } from "./amounts";
import { el } from "./dom";
import { dragonArt } from "./dragon";
import { type LineIcon, lineIcon, missionLook } from "./icons";
import { MISSION_TYPE_VI } from "./mission-card";
import { type XpBarView, xpBar, xpBarView } from "./xp";

/** Mirrors server/src/tutor/learner/effort.py (the home answer does not carry these two). */
export const DAILY_SET_SIZE = 3;
export const DAILY_SET_XP = 30;

/** "retry": failed, and may be tried again on its day (as often as the learner likes). */
export type MissionState = "todo" | "active" | "done" | "failed" | "retry";

export interface TodayCard {
  readonly id: string;
  readonly icon: LineIcon;
  readonly tone: string;
  readonly kind: string;
  readonly title: string;
  readonly why: string;
  readonly xpText: string;
  readonly state: MissionState;
  readonly stateText: string;
  /** A mission not played yet, or one that may be tried once more, can be started. */
  readonly canStart: boolean;
  readonly startLabel: string;
  /** Only a mission that was never played can be skipped. */
  readonly canSkip: boolean;
}

/** A mission of today that is over: passed, or failed for good. */
export interface ClosedMission {
  readonly id: string;
  readonly title: string;
  readonly passed: boolean;
  readonly text: string;
}

/** Shown in place of the missions when the day has nothing more to offer. */
export interface DayFinished {
  readonly title: string;
  readonly text: string;
  /** Something was achieved (a trophy), or the day simply ran out (a clock). */
  readonly glad: boolean;
}

export interface TodayView {
  /** The missions still open: to do, being graded, or to try again. */
  readonly cards: readonly TodayCard[];
  readonly closed: readonly ClosedMission[];
  readonly finished: DayFinished | null;
  readonly doneText: string;
  readonly bonusText: string;
  readonly bonusEarned: boolean;
}

/** Today's mission and practice XP, and from where on the day pays nothing more. */
export interface DayXp {
  readonly earned: number;
  readonly cap: number;
}

const STATE_TEXT: Readonly<Record<MissionState, string>> = {
  todo: "Chưa làm",
  active: "Đang chấm…",
  done: "Đã đạt",
  failed: "Chưa đạt",
  retry: "Chưa đạt · làm lại được",
};

function stateOf(m: Mission): MissionState {
  if (m.status === "failed") return m.canRetry ? "retry" : "failed";
  if (m.status === "done" || m.status === "active") return m.status;
  return "todo";
}

export function todayCard(m: Mission): TodayCard {
  const look = missionLook(m.type);
  const state = stateOf(m);
  return {
    id: m.id,
    icon: look.icon,
    tone: look.tone,
    kind: MISSION_TYPE_VI[m.type] ?? "Trò chuyện",
    title: m.titleVi,
    why: m.whyVi || m.skillTitleVi,
    xpText: m.xp > 0 ? `+${m.xp} XP` : "",
    state,
    stateText: STATE_TEXT[state],
    canStart: state === "todo" || state === "retry",
    startLabel: state === "retry" ? "Làm lại" : "Bắt đầu",
    canSkip: state === "todo",
  };
}

const OPEN: readonly MissionState[] = ["todo", "active", "retry"];

function finishedDay(
  cards: readonly TodayCard[],
  open: number,
  passed: number,
  day: DayXp,
): DayFinished | null {
  if (day.cap > 0 && day.earned >= day.cap) {
    return {
      title: "Bạn đã đạt mức XP tối đa của hôm nay!",
      text:
        `Hôm nay bạn đã nhận ${day.earned} XP từ nhiệm vụ và luyện tập, mức cao nhất của một ` +
        `ngày (${day.cap} XP). Luyện thêm vẫn tốt cho năng lực nhưng không thêm XP. ` +
        "Nhiệm vụ mới sẽ có vào ngày mai.",
      glad: true,
    };
  }
  if (cards.length === 0 || open > 0) return null;
  if (passed === 0) {
    return {
      title: "Hôm nay bạn đã làm hết nhiệm vụ",
      text: "Chưa đạt nhiệm vụ nào. Xem báo cáo của từng buổi để biết cần luyện gì; nhiệm vụ mới sẽ có vào ngày mai.",
      glad: false,
    };
  }
  return {
    title: "Chúc mừng, bạn đã xong nhiệm vụ hôm nay!",
    text:
      `Đạt ${passed}/${cards.length} nhiệm vụ, +${day.earned} XP từ nhiệm vụ hôm nay. ` +
      "Nghỉ ngơi nhé: nhiệm vụ mới sẽ có vào ngày mai.",
    glad: true,
  };
}

/**
 * The day's missions in their order (drill, roadmap station, review). A mission that is over
 * leaves the cards and becomes a line under them; when none is open any more, or the day's XP
 * is full, the cards give way to a few words of congratulation: nothing is left to grind.
 */
export function todayView(
  missions: readonly Mission[],
  day: DayXp = { earned: 0, cap: 0 },
): TodayView {
  const ordered = [...missions]
    .filter((m) => m.status !== "skipped")
    .sort((a, b) => (a.slot ?? DAILY_SET_SIZE) - (b.slot ?? DAILY_SET_SIZE))
    .slice(0, DAILY_SET_SIZE);
  const all = ordered.map(todayCard);
  const open = all.filter((c) => OPEN.includes(c.state));
  const done = all.filter((c) => c.state === "done").length;
  const whole = all.length >= DAILY_SET_SIZE;
  const earned = whole && done >= DAILY_SET_SIZE;
  const finished = finishedDay(all, open.length, done, day);
  return {
    cards: finished ? [] : open,
    closed: all
      .filter((c) => c.state === "done" || c.state === "failed")
      .map((c) => ({
        id: c.id,
        title: c.title,
        passed: c.state === "done",
        text: c.state === "done" ? `Đã đạt ${c.xpText}`.trim() : "Chưa đạt",
      })),
    finished,
    doneText: `${done}/${DAILY_SET_SIZE} nhiệm vụ`,
    bonusText: earned
      ? `Đủ cả ba: +${DAILY_SET_XP} XP đã nhận`
      : whole
        ? `Đủ cả ba: +${DAILY_SET_XP} XP`
        : `Đã bỏ qua nhiệm vụ: hôm nay không có thưởng đủ bộ +${DAILY_SET_XP} XP`,
    bonusEarned: earned,
  };
}

export interface TodayHandlers {
  readonly onStartTopic: (id: string) => void;
  readonly onSkipTopic: (id: string) => void;
}

function stateChip(card: TodayCard): HTMLElement {
  return el("span", { class: `today-state is-${card.state}` }, [
    el("span", { text: card.stateText }),
  ]);
}

function missionCard(card: TodayCard, on: TodayHandlers): HTMLElement {
  const top: Node[] = [el("span", { class: `topic-icon ${card.tone}` }, [lineIcon(card.icon, 26)])];
  if (card.canSkip) {
    const skip = el("button", {
      class: "topic-skip ghost",
      type: "button",
      "aria-label": `Bỏ qua nhiệm vụ ${card.title}`,
    });
    skip.append(lineIcon("close", 16));
    skip.addEventListener("click", () => on.onSkipTopic(card.id));
    top.push(skip);
  }
  const body: Node[] = [
    el("div", { class: "topic-top" }, top),
    el("div", { class: "today-meta" }, [
      el("span", { class: "topic-kind", text: card.kind }),
      amountEl("span", { class: "today-xp" }, card.xpText),
    ]),
    el("h3", { class: "topic-title", text: card.title }),
    el("p", { class: "topic-why", text: card.why }),
    stateChip(card),
  ];
  if (card.canStart) {
    const start = el(
      "button",
      {
        class: "topic-play",
        type: "button",
        "data-testid": card.state === "retry" ? "topic-retry" : "topic-start",
        "aria-label": `${card.startLabel}: ${card.title}`,
      },
      [
        lineIcon(card.state === "retry" ? "repeat" : "play", 18),
        el("span", { text: card.startLabel }),
      ],
    );
    start.addEventListener("click", () => on.onStartTopic(card.id));
    body.push(start);
  }
  return el(
    "article",
    { class: `topic-card ${card.tone} is-${card.state}`, "data-topic": card.id },
    body,
  );
}

function closedList(closed: readonly ClosedMission[]): HTMLElement {
  return el(
    "ul",
    { class: "today-closed", "data-testid": "today-closed" },
    closed.map((m) =>
      el("li", { class: m.passed ? "is-done" : "is-failed", "data-topic": m.id }, [
        lineIcon(m.passed ? "check" : "close", 14),
        el("span", { class: "today-closed-title", text: m.title }),
        amountEl("span", { class: "today-closed-text" }, m.text),
      ]),
    ),
  );
}

function finishedPanel(done: DayFinished): HTMLElement {
  return el(
    "div",
    {
      class: done.glad ? "today-finished glad" : "today-finished",
      "data-testid": "today-finished",
    },
    [
      el("span", { class: "today-finished-icon" }, [lineIcon(done.glad ? "trophy" : "clock", 28)]),
      el("div", { class: "today-finished-words" }, [
        el("h3", { text: done.title }),
        amountEl("p", { class: "muted" }, done.text),
      ]),
    ],
  );
}

export function todaySection(vm: TodayView, on: TodayHandlers): HTMLElement {
  const blocks: Node[] = [
    el("div", { class: "today-head" }, [
      el("h2", { class: "block-title", text: "Hôm nay" }),
      el("span", { class: "muted", text: vm.doneText }),
    ]),
  ];
  if (vm.finished) blocks.push(finishedPanel(vm.finished));
  else {
    blocks.push(
      el(
        "div",
        { class: "topic-grid h-scroll" },
        vm.cards.map((c) => missionCard(c, on)),
      ),
    );
  }
  if (vm.closed.length > 0) blocks.push(closedList(vm.closed));
  if (!vm.finished || vm.bonusEarned) {
    blocks.push(
      el(
        "p",
        {
          class: vm.bonusEarned ? "today-bonus earned" : "today-bonus",
          "data-testid": "daily-bonus",
        },
        [lineIcon(vm.bonusEarned ? "check" : "zap", 16), amountEl("span", {}, vm.bonusText)],
      ),
    );
  }
  return el("section", { class: "topics", "data-testid": "today" }, blocks);
}

export interface QuestRow {
  readonly key: "days" | "missions" | "minutes";
  readonly label: string;
  readonly text: string;
  readonly percent: number;
  readonly done: boolean;
}

export interface QuestView {
  readonly rows: readonly QuestRow[];
  readonly rewardText: string;
  readonly done: boolean;
  readonly statusText: string;
}

function questRow(key: QuestRow["key"], label: string, pair: readonly [number, number]): QuestRow {
  const [have, need] = pair;
  const full = Math.max(1, need);
  return {
    key,
    label,
    text: `${Math.min(have, need)}/${need}`,
    percent: Math.max(0, Math.min(100, Math.round((have / full) * 100))),
    done: have >= need,
  };
}

export function questView(quest: Quest): QuestView {
  return {
    rows: [
      questRow("days", "Ngày học", quest.days),
      questRow("missions", "Nhiệm vụ đạt", quest.missions),
      questRow("minutes", "Phút bạn nói", quest.minutes),
    ],
    rewardText: `+${quest.reward} XP`,
    done: quest.done,
    statusText: quest.done
      ? "Đã xong nhiệm vụ tuần"
      : `Cam kết ${quest.commitDays} ngày mỗi tuần. Tuần thiếu ngày sẽ mất XP.`,
  };
}

function questBlock(vm: QuestView): HTMLElement {
  const rows = vm.rows.map((r) => {
    const fill = el("span", { class: "mini-fill" });
    fill.style.width = `${r.percent}%`;
    return el("li", { class: r.done ? "quest-row is-done" : "quest-row", "data-quest": r.key }, [
      el("span", { class: "quest-label", text: r.label }),
      el(
        "span",
        {
          class: "mini-bar sun",
          role: "progressbar",
          "aria-label": `${r.label}: ${r.text}`,
          "aria-valuemin": "0",
          "aria-valuemax": "100",
          "aria-valuenow": String(r.percent),
        },
        [fill],
      ),
      el("span", { class: "quest-count", text: r.text }),
    ]);
  });
  return el("div", { class: vm.done ? "quest is-done" : "quest", "data-testid": "quest" }, [
    el("div", { class: "quest-head" }, [
      el("strong", { text: "Tuần này" }),
      amountEl("span", { class: vm.done ? "quest-reward earned" : "quest-reward" }, vm.rewardText),
    ]),
    el("ul", { class: "quest-rows" }, rows),
    el("p", { class: vm.done ? "quest-status is-done" : "quest-status muted" }, [
      ...(vm.done ? [lineIcon("check", 16)] : []),
      el("span", { text: vm.statusText }),
    ]),
  ]);
}

export interface EffortView {
  readonly bar: XpBarView;
  readonly totalText: string;
  readonly quest: QuestView | null;
}

export function effortView(game: GameSummary, quest: Quest | null): EffortView {
  return {
    bar: xpBarView(game),
    totalText: `Tổng cộng ${game.totalXp} XP. XP chỉ có khi đạt nhiệm vụ, và mất khi trượt hoặc bỏ dở.`,
    quest: quest ? questView(quest) : null,
  };
}

/** The body of the "Nỗ lực" card: the effort level, then the week's quest. */
export function effortBody(vm: EffortView): Node[] {
  const body: Node[] = [
    el("div", { class: "effort-head" }, [
      dragonArt(vm.bar.stage, 72),
      el("strong", { class: "effort-level", text: vm.bar.title }),
    ]),
    el("div", { class: "effort-bar" }, [xpBar(vm.bar)]), // the level is the line above
    amountEl("p", { class: "muted card-text" }, vm.totalText),
  ];
  if (vm.quest) body.push(questBlock(vm.quest));
  return body;
}
