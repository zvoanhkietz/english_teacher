/** During a challenge: a card pops up after each round with its points (and the word, if any). */
import { el } from "./dom";
import { type LineIcon, lineIcon } from "./icons";

export interface RoundShown {
  readonly kind: string;
  readonly item: string;
  readonly points: number;
  readonly maxPoints: number;
  readonly meaningVi: string;
  readonly hints: number;
  readonly solved: boolean;
  readonly percent: number | null;
}

export interface RoundCardView {
  readonly tone: "good" | "ok" | "low";
  readonly icon: LineIcon;
  readonly score: string;
  readonly title: string;
  readonly detail: string;
}

export const ROUND_CARD_MS = 4500;

export function roundCardView(r: RoundShown): RoundCardView {
  const share = r.percent !== null ? r.percent / 100 : r.points / Math.max(1, r.maxPoints);
  const tone = share >= 0.8 ? "good" : share >= 0.5 ? "ok" : "low";
  const icon: LineIcon = tone === "good" ? "sparkles" : tone === "ok" ? "check" : "target";
  if (r.kind === "shadow") {
    return {
      tone,
      icon,
      score: `${r.percent ?? 0}%`,
      title: "Độ khớp phát âm",
      detail: r.item,
    };
  }
  if (r.kind === "vocab") {
    const how = !r.solved ? "Đáp án" : r.hints === 0 ? "Đúng ngay!" : `Đúng sau ${r.hints} gợi ý`;
    return {
      tone,
      icon,
      score: `+${r.points}`,
      title: `${how}: ${r.item}`,
      detail: r.meaningVi,
    };
  }
  if (r.kind === "story") {
    const title = !r.solved
      ? "Lạc khỏi câu chuyện"
      : r.points >= 10
        ? "Đoạn kể rất hay!"
        : r.points >= 7
          ? "Kể tốt!"
          : "Kể dài hơn nữa nhé";
    return { tone, icon, score: `+${r.points}`, title, detail: "" };
  }
  if (r.kind === "clarify") {
    const title =
      r.points >= 10 ? "Hỏi đúng chỗ!" : r.points > 0 ? "Hỏi chưa đúng chỗ" : "Chưa hỏi lại";
    return { tone, icon, score: `+${r.points}`, title, detail: r.item };
  }
  return {
    tone,
    icon,
    score: `+${r.points}`,
    title: r.solved ? "Chính xác!" : "Chưa đúng",
    detail: r.item,
  };
}

export function showRoundCard(
  host: HTMLElement,
  r: RoundShown,
  later: (run: () => void, ms: number) => void = (run, ms) => window.setTimeout(run, ms),
): HTMLElement {
  const vm = roundCardView(r);
  const card = el(
    "div",
    { class: `round-card ${vm.tone}`, role: "status", "data-testid": "round-card" },
    [
      el("span", { class: "round-icon" }, [lineIcon(vm.icon, 22)]),
      el("div", { class: "round-text" }, [
        el("strong", { text: vm.title }),
        ...(vm.detail ? [el("span", { text: vm.detail })] : []),
      ]),
      el("span", { class: "round-score", text: vm.score }),
    ],
  );
  host.querySelector(".round-card")?.remove();
  host.append(card);
  later(() => card.remove(), ROUND_CARD_MS);
  return card;
}
