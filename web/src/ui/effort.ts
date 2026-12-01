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

export type MissionState = "todo" | "active" | "done" | "failed";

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
  /** Only a mission that was not played yet can be started or skipped. */
  readonly canStart: boolean;
}

export interface TodayView {
  readonly cards: readonly TodayCard[];
  readonly doneText: string;
  readonly bonusText: string;
  readonly bonusEarned: boolean;
}

const STATE_TEXT: Readonly<Record<MissionState, string>> = {
  todo: "Chưa làm",
  active: "Đang chấm…",
  done: "Đã đạt",
  failed: "Chưa đạt",
};

function stateOf(status: string): MissionState {
  if (status === "done" || status === "failed" || status === "active") return status;
  return "todo";
}

export function todayCard(m: Mission): TodayCard {
  const look = missionLook(m.type);
  const state = stateOf(m.status);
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
    canStart: state === "todo",
  };
}

/** The day's missions in their order (drill, roadmap station, review). */
export function todayView(missions: readonly Mission[]): TodayView {
  const ordered = [...missions]
    .filter((m) => m.status !== "skipped")
    .sort((a, b) => (a.slot ?? DAILY_SET_SIZE) - (b.slot ?? DAILY_SET_SIZE))
    .slice(0, DAILY_SET_SIZE);
  const cards = ordered.map(todayCard);
  const done = cards.filter((c) => c.state === "done").length;
  const whole = cards.length >= DAILY_SET_SIZE;
  const earned = whole && done >= DAILY_SET_SIZE;
  return {
    cards,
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
  const children: Node[] = [];
  if (card.state === "done") children.push(lineIcon("check", 14));
  children.push(el("span", { text: card.stateText }));
  return el("span", { class: `today-state is-${card.state}` }, children);
}

function missionCard(card: TodayCard, on: TodayHandlers): HTMLElement {
  const top: Node[] = [el("span", { class: `topic-icon ${card.tone}` }, [lineIcon(card.icon, 26)])];
  if (card.canStart) {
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
        "data-testid": "topic-start",
        "aria-label": `Bắt đầu: ${card.title}`,
      },
      [lineIcon("play", 18), el("span", { text: "Bắt đầu" })],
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

export function todaySection(vm: TodayView, on: TodayHandlers): HTMLElement {
  const bonus = el(
    "p",
    { class: vm.bonusEarned ? "today-bonus earned" : "today-bonus", "data-testid": "daily-bonus" },
    [lineIcon(vm.bonusEarned ? "check" : "zap", 16), amountEl("span", {}, vm.bonusText)],
  );
  return el("section", { class: "topics", "data-testid": "today" }, [
    el("div", { class: "today-head" }, [
      el("h2", { class: "block-title", text: "Hôm nay" }),
      el("span", { class: "muted", text: vm.doneText }),
    ]),
    el(
      "div",
      { class: "topic-grid h-scroll" },
      vm.cards.map((c) => missionCard(c, on)),
    ),
    bonus,
  ]);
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
