/**
 * Before a challenge starts: what it is, how to play, and how XP is won and lost, so nothing in
 * the ledger comes as a surprise. "Bắt đầu" is the click that starts the lesson (audio needs it).
 */
import type { Rules } from "../api/schemas";
import { el } from "./dom";
import { lineIcon, missionLook } from "./icons";
import { MISSION_TYPE_VI } from "./mission-card";

export interface ChallengeBrief {
  readonly type: string;
  readonly title: string;
  readonly why: string;
}

export interface ChallengeSheetView {
  readonly kind: string;
  readonly title: string;
  readonly why: string;
  readonly icon: ReturnType<typeof missionLook>;
  readonly howTo: readonly string[];
  readonly gains: readonly { readonly text: string; readonly delta: string }[];
  readonly losses: readonly { readonly text: string; readonly delta: string }[];
  readonly note: string;
}

export function challengeSheetView(brief: ChallengeBrief, rules: Rules): ChallengeSheetView {
  return {
    kind: MISSION_TYPE_VI[brief.type] ?? "Thử thách",
    title: brief.title,
    why: brief.why,
    icon: missionLook(brief.type),
    howTo: rules.howTo,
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
      class: "challenge-sheet",
      role: "dialog",
      "aria-modal": "true",
      "aria-label": `${vm.kind}: ${vm.title}`,
      "data-testid": "challenge-sheet",
    },
    [
      el("header", { class: "sheet-head" }, [
        el("span", { class: `topic-icon ${vm.icon.tone}` }, [lineIcon(vm.icon.icon, 28)]),
        el("div", {}, [
          el("span", { class: `topic-kind ${vm.icon.tone}`, text: vm.kind }),
          el("h2", { class: "sheet-title", text: vm.title }),
          ...(vm.why ? [el("p", { class: "muted", text: vm.why })] : []),
        ]),
      ]),
      el("div", { class: "sheet-block" }, [
        el("h3", {}, [lineIcon("lightbulb", 18), "Cách chơi"]),
        el(
          "ol",
          { class: "howto" },
          vm.howTo.map((t) => el("li", { text: t })),
        ),
      ]),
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
  start.focus();
  return overlay;
}
