/**
 * After a practice sentence: the words coloured by how clearly they were said, and the one sound
 * worth another try with a tip on how to make it. It comes from a detector on the Mac that
 * listens to the sounds themselves; it is a hint for one more try, not a mark.
 */
import { el } from "./dom";
import { lineIcon } from "./icons";

export interface PronShown {
  readonly text: string;
  readonly percent: number;
  readonly words: readonly {
    readonly word: string;
    readonly score: number;
    readonly phones: readonly {
      readonly ipa: string;
      readonly score: number;
      readonly heard: string;
    }[];
  }[];
  readonly tip: {
    readonly word: string;
    readonly ipa: string;
    readonly heard: string;
    readonly kind: string;
    readonly tipVi: string;
  } | null;
}

type Tone = "good" | "ok" | "low";

export interface PronCardView {
  readonly tone: Tone;
  readonly percent: string;
  readonly words: readonly {
    readonly text: string;
    readonly tone: Tone;
    readonly focus: boolean;
  }[];
  /** What was heard, in a few words. */
  readonly headline: string;
  /** How to make the sound (empty when nothing needs work). */
  readonly tip: string;
}

export const PRON_CARD_MS = 9000;
const CLEAR_PERCENT = 85;
const OK_PERCENT = 60;
const WORD_GOOD = 0.8;
const WORD_OK = 0.5;

function headline(shown: PronShown): string {
  const tip = shown.tip;
  if (!tip)
    return shown.percent >= CLEAR_PERCENT ? "Phát âm rõ lắm!" : "Khá rõ rồi, thử lại lần nữa nhé";
  if (tip.kind === "final") return `“${tip.word}”: thiếu âm cuối /${tip.ipa}/`;
  if (!tip.heard) return `“${tip.word}”: thiếu âm /${tip.ipa}/`;
  return `“${tip.word}”: /${tip.ipa}/ nghe giống /${tip.heard}/`;
}

export function pronCardView(shown: PronShown): PronCardView {
  const tone: Tone =
    shown.percent >= CLEAR_PERCENT ? "good" : shown.percent >= OK_PERCENT ? "ok" : "low";
  const focusAt = shown.tip ? shown.words.findIndex((w) => w.word === shown.tip?.word) : -1;
  return {
    tone,
    percent: `${shown.percent}%`,
    words: shown.words.map((w, i) => ({
      text: w.word,
      tone: w.score >= WORD_GOOD ? "good" : w.score >= WORD_OK ? "ok" : "low",
      focus: i === focusAt,
    })),
    headline: headline(shown),
    tip: shown.tip?.tipVi ?? "",
  };
}

export function showPronCard(
  host: HTMLElement,
  shown: PronShown,
  later: (run: () => void, ms: number) => void = (run, ms) => window.setTimeout(run, ms),
): HTMLElement {
  const vm = pronCardView(shown);
  const card = el(
    "div",
    {
      class: `pron-card ${vm.tone}`,
      role: "status",
      "data-testid": "pron-card",
      "aria-label": `Phát âm ${vm.percent}. ${vm.headline}`,
    },
    [
      el("div", { class: "pron-head" }, [
        el("span", { class: "pron-icon" }, [lineIcon("audio", 20)]),
        el(
          "p",
          { class: "pron-words" },
          vm.words.flatMap((w) => [
            el("span", { class: `pron-word ${w.tone}${w.focus ? " focus" : ""}`, text: w.text }),
            " ",
          ]),
        ),
        el("span", { class: "pron-percent", text: vm.percent }),
      ]),
      el("strong", { class: "pron-headline", text: vm.headline }),
      ...(vm.tip ? [el("p", { class: "pron-tip", text: vm.tip })] : []),
    ],
  );
  // one card at a time in this spot: it replaces an older one and a round card
  for (const old of host.querySelectorAll(".pron-card, .round-card")) old.remove();
  host.append(card);
  later(() => card.remove(), PRON_CARD_MS);
  return card;
}
