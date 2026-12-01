/**
 * Before every mission (and before talking freely): what it is, how to play, what it takes to
 * pass at the learner's level, and how XP is won and lost, so nothing in the ledger comes as a
 * surprise. "Bắt đầu" is the click that starts the lesson (audio needs it).
 */

import type { Rules } from "../api/schemas";
import { amountEl } from "./amounts";
import { el } from "./dom";
import { lineIcon, missionLook } from "./icons";
import { MISSION_TYPE_VI } from "./mission-card";

export interface ChallengeBrief {
  readonly type: string;
  readonly title: string;
  readonly why: string;
  /** What the mission pays when passed; 0 or absent: talking without a mission. */
  readonly xp?: number;
  /** drill | standard | ... | checkpoint | placement (an exam names itself differently). */
  readonly kind?: string;
}

/** The server ends `howTo` with the pass criteria at the learner's band, marked like this. */
export const PASS_PREFIX = "Để đạt:";

export interface ChallengeSheetView {
  readonly kind: string;
  readonly title: string;
  readonly why: string;
  readonly icon: ReturnType<typeof missionLook>;
  readonly howTo: readonly string[];
  /** What it takes to pass ("" when nothing is judged: talking freely). */
  readonly pass: string;
  /** "+70 XP khi đạt" */
  readonly stake: string;
  readonly gains: readonly { readonly text: string; readonly delta: string }[];
  readonly losses: readonly { readonly text: string; readonly delta: string }[];
  readonly note: string;
  /** Exam conditions apply: the sheet says so before anything else. */
  readonly exam: boolean;
  /** "Cách chơi", or "Cách thi" for an exam. */
  readonly howTitle: string;
  /** "Điều kiện đạt", or "Để hoàn thành" for the placement test (it cannot be failed). */
  readonly passTitle: string;
}

/** The server marks what it takes to finish the placement test like this. */
export const FINISH_PREFIX = "Để hoàn thành:";
export const EXAM_CONDITIONS = "Bài kiểm tra: khung chat đóng suốt bài, không có gợi ý.";

/** The first letter in upper case: what follows the prefix reads as a sentence of its own. */
function sentence(text: string): string {
  return text.charAt(0).toLocaleUpperCase("vi") + text.slice(1);
}

function kindOf(brief: ChallengeBrief, exam: boolean): string {
  if (brief.kind === "placement") return "Bài xếp lớp";
  if (brief.kind === "final") return "Thi cuối khoá";
  if (brief.kind === "breakthrough") return "Thi lên giai đoạn mới";
  if (exam || brief.kind === "checkpoint") return "Bài kiểm tra";
  return MISSION_TYPE_VI[brief.type] ?? "Thử thách";
}

export function challengeSheetView(brief: ChallengeBrief, rules: Rules): ChallengeSheetView {
  const placement = brief.kind === "placement";
  const prefix = placement ? FINISH_PREFIX : PASS_PREFIX;
  const pass = rules.howTo.find((line) => line.startsWith(prefix)) ?? "";
  const exam = rules.exam || placement || brief.kind === "checkpoint" || brief.kind === "final";
  return {
    kind: kindOf(brief, exam),
    exam,
    howTitle: exam ? "Cách thi" : "Cách chơi",
    passTitle: placement ? "Để hoàn thành" : "Điều kiện đạt",
    title: brief.title,
    why: brief.why,
    icon: exam ? { icon: "flag", tone: "violet" } : missionLook(brief.type),
    howTo: rules.howTo.filter((line) => line !== pass),
    pass: sentence(pass.slice(prefix.length).trim()),
    stake:
      brief.xp && brief.xp > 0 ? `+${brief.xp} XP khi ${placement ? "hoàn thành" : "đạt"}` : "",
    gains: rules.xp.filter((r) => r.delta.startsWith("+")),
    losses: rules.xp.filter((r) => !r.delta.startsWith("+")),
    note: rules.note,
  };
}

function ruleList(rows: ChallengeSheetView["gains"], kind: "gain" | "loss"): HTMLElement {
  return el(
    "ul",
    { class: `rule-list ${kind}` },
    rows.map((r) =>
      el("li", {}, [
        el("span", { class: "rule-delta", text: r.delta }),
        el("span", { text: r.text }),
      ]),
    ),
  );
}

/** A modal sheet; resolves true when the learner presses "Bắt đầu". */
export function openChallengeSheet(
  host: HTMLElement,
  vm: ChallengeSheetView,
  onStart: () => void,
  onCancel: () => void = () => undefined,
): HTMLElement {
  const start = el(
    "button",
    { class: "primary big", type: "button", "data-testid": "challenge-start" },
    [lineIcon("play", 20), el("span", { text: "Bắt đầu" })],
  );
  const later = el("button", { class: "ghost", type: "button", text: "Để sau" });
  const close = () => overlay.remove();
  start.addEventListener("click", () => {
    close();
    onStart();
  });
  later.addEventListener("click", () => {
    close();
    onCancel();
  });
  const sheet = el(
    "section",
    {
      class: vm.exam ? "challenge-sheet is-exam" : "challenge-sheet",
      "data-exam": String(vm.exam),
      role: "dialog",
      "aria-modal": "true",
      "aria-label": `${vm.kind}: ${vm.title}`,
      "data-testid": "challenge-sheet",
    },
    [
      el("header", { class: "sheet-head" }, [
        el("span", { class: `topic-icon ${vm.icon.tone}` }, [lineIcon(vm.icon.icon, 28)]),
        el("div", {}, [
          el("div", { class: "today-meta" }, [
            el("span", { class: `topic-kind ${vm.icon.tone}`, text: vm.kind }),
            amountEl("span", { class: "today-xp" }, vm.stake),
          ]),
          el("h2", { class: "sheet-title", text: vm.title }),
          ...(vm.why ? [el("p", { class: "muted", text: vm.why })] : []),
        ]),
      ]),
      ...(vm.exam
        ? [
            el("p", { class: "exam-conditions", "data-testid": "exam-conditions" }, [
              lineIcon("lock", 18),
              el("span", { text: EXAM_CONDITIONS }),
            ]),
          ]
        : []),
      el("div", { class: "sheet-block" }, [
        el("h3", {}, [lineIcon("lightbulb", 18), vm.howTitle]),
        el(
          "ol",
          { class: "howto" },
          vm.howTo.map((t) => el("li", { text: t })),
        ),
      ]),
      ...(vm.pass
        ? [
            el("div", { class: "sheet-block pass-rule", "data-testid": "pass-rule" }, [
              el("h3", {}, [lineIcon("target", 18), vm.passTitle]),
              el("p", { text: vm.pass }),
            ]),
          ]
        : []),
      el("div", { class: "sheet-block xp-rules" }, [
        el("h3", {}, [lineIcon("zap", 18), "Điểm kinh nghiệm (XP)"]),
        el("div", { class: "rule-columns" }, [
          ruleList(vm.gains, "gain"),
          ruleList(vm.losses, "loss"),
        ]),
        el("p", { class: "muted rule-note", text: vm.note }),
      ]),
      el("div", { class: "form-actions sheet-actions" }, [start, later]),
    ],
  );
  const overlay = el("div", { class: "sheet-overlay" }, [sheet]);
  overlay.addEventListener("click", (event) => {
    if (event.target === overlay) later.click();
  });
  overlay.addEventListener("keydown", (event) => {
    if (event.key === "Escape") later.click();
  });
  host.append(overlay);
  start.focus({ preventScroll: true }); // the sheet opens at its top, with the title
  return overlay;
}
