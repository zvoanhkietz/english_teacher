import type { Caption, CorrectionCard, UiState } from "../state/store";
import { median } from "../state/store";
import { el, replaceChildren } from "./dom";
import { stageLabel } from "./dragon";
import { lineIcon } from "./icons";

export const KIND_LABEL: Readonly<Record<string, string>> = {
  grammar: "ngữ pháp",
  vocab: "từ vựng",
  phrasing: "diễn đạt",
  pron: "phát âm",
  vocabulary: "từ vựng",
  word_choice: "chọn từ",
  usage: "cách dùng",
  coherence: "mạch lạc",
  pronunciation: "phát âm",
};

/** Last list rendered into each container: skip work when the store changed something else. */
const lastRendered = new WeakMap<Element, unknown>();
/** Keep following the conversation only if the reader is already near the bottom. */
const FOLLOW_THRESHOLD_PX = 80;

function speaker(c: Caption): string {
  if (c.who === "learner") return "Bạn";
  return c.lang === "vi" ? "Emma · Tiếng Việt" : "Emma";
}

const SCORE_ICON = { good: "sparkles", ok: "check", low: "target" } as const;

/** A challenge round's points: one quiet line in the conversation (it used to be a card over
 *  the call, in the way while talking). */
function scoreLine(c: Caption, score: NonNullable<Caption["score"]>): HTMLElement {
  return el(
    "div",
    {
      class: `caption score ${score.tone} new`,
      "data-key": c.id,
      "data-testid": "round-score",
      role: "status",
    },
    [
      el("span", { class: "round-icon" }, [lineIcon(SCORE_ICON[score.tone], 16)]),
      el("div", { class: "round-text" }, [
        el("strong", { class: "text", text: c.text }),
        ...(score.detail ? [el("span", { text: score.detail })] : []),
      ]),
      el("span", { class: "round-score", text: score.points }),
    ],
  );
}

/** The bubble's words, with her main request (at the end) in bold so the ear has a target. */
function captionText(c: Caption): (string | HTMLElement)[] {
  const at = c.ask ? c.text.lastIndexOf(c.ask) : -1;
  if (!c.ask || at === -1) return [c.text];
  const before = c.text.slice(0, at);
  const ask = el("strong", { class: "ask", "data-testid": "ask", text: c.ask });
  return before ? [before, ask, c.text.slice(at + c.ask.length)] : [ask];
}

function bubble(c: Caption): HTMLElement {
  if (c.score) {
    const line = scoreLine(c, c.score);
    line.addEventListener("animationend", () => line.classList.remove("new"), { once: true });
    return line;
  }
  const node = el("div", { class: `caption ${c.who} lang-${c.lang} new`, "data-key": c.id }, [
    el("span", { class: "who", text: speaker(c) }),
    el("span", { class: "text", "data-ask": c.ask ?? "" }, captionText(c)),
  ]);
  node.addEventListener("animationend", () => node.classList.remove("new"), { once: true });
  return node;
}

/**
 * Incremental chat rendering: bubbles are keyed by caption id, new ones are appended (and only
 * they animate), a bubble that grows while the teacher speaks just has its text updated.
 */
export function renderCaptions(root: HTMLElement, captions: readonly Caption[]): void {
  if (lastRendered.get(root) === captions) return;
  lastRendered.set(root, captions);
  if (captions.length === 0) {
    replaceChildren(root, [
      el("p", {
        class: "empty",
        text: "Bấm nút micro để bắt đầu. Cuộc trò chuyện với Emma sẽ hiện ở đây.",
      }),
    ]);
    return;
  }
  const follow = root.scrollHeight - root.scrollTop - root.clientHeight < FOLLOW_THRESHOLD_PX;
  root.querySelector(".empty")?.remove();
  const existing = new Map<string, HTMLElement>();
  for (const child of Array.from(root.children)) {
    const key = (child as HTMLElement).dataset.key;
    if (key) existing.set(key, child as HTMLElement);
  }
  const wanted = new Set(captions.map((c) => c.id));
  for (const [key, node] of existing) if (!wanted.has(key)) node.remove();
  let previous: HTMLElement | null = null;
  for (const c of captions) {
    let node = existing.get(c.id);
    if (!node) {
      node = bubble(c);
      if (previous) previous.after(node);
      else root.prepend(node);
    } else {
      const text = node.querySelector<HTMLElement>(".text");
      if (text && (text.textContent !== c.text || text.dataset.ask !== (c.ask ?? ""))) {
        text.dataset.ask = c.ask ?? "";
        text.replaceChildren(...captionText(c));
      }
    }
    previous = node;
  }
  if (!follow) return;
  if (typeof root.scrollTo === "function")
    root.scrollTo({ top: root.scrollHeight, behavior: "smooth" });
  else root.scrollTop = root.scrollHeight;
}

const PRONUNCIATION = new Set(["pron", "pronunciation"]);

/** The same words, ignoring case and punctuation: "Coding." and "coding". */
export function sameWords(a: string, b: string): boolean {
  const plain = (s: string) =>
    s
      .toLowerCase()
      .replace(/[^\p{L}\p{N}]+/gu, " ")
      .trim();
  return plain(a) !== "" && plain(a) === plain(b);
}

/** What a learner said right but sounded wrong: crossing out the very same word only confuses. */
export function sameWordText(kind: string): string {
  return PRONUNCIATION.has(kind.toLowerCase())
    ? "Bạn dùng đúng từ, chỉ cần đọc cho chuẩn:"
    : "Bạn nói đúng rồi:";
}

function saidLine(c: CorrectionCard): HTMLElement {
  if (!c.said) return el("span");
  if (sameWords(c.said, c.better)) {
    return el("p", { class: "said same", text: sameWordText(c.kind) });
  }
  return el("p", { class: "said", text: `✗ ${c.said}` });
}

export function renderCorrections(root: Element, cards: readonly CorrectionCard[]): void {
  if (lastRendered.get(root) === cards) return;
  lastRendered.set(root, cards);
  if (cards.length === 0) {
    replaceChildren(root, [el("p", { class: "empty", text: "Lỗi được sửa sẽ hiện ở đây." })]);
    return;
  }
  replaceChildren(
    root,
    cards.map((c) =>
      el("article", { class: "card" }, [
        el("span", { class: "kind", text: KIND_LABEL[c.kind.toLowerCase()] ?? "cách nói" }),
        saidLine(c),
        el("p", { class: "better" }, [lineIcon("check", 16), c.better]),
        c.whyVi ? el("p", { class: "why", text: c.whyVi }) : el("span"),
      ]),
    ),
  );
}

export function renderLevel(root: Element, level: UiState["level"]): void {
  root.textContent = level ? stageLabel(level.cefr) : "…";
}

export function renderMetrics(root: HTMLElement, state: UiState): void {
  root.hidden = !state.showMetrics;
  const p50 = median(state.e2eHistory);
  root.textContent =
    `độ trễ lượt cuối: ${state.lastE2eMs ?? "–"} ms · ` +
    `p50: ${p50 == null ? "–" : Math.round(p50)} ms · số lượt: ${state.e2eHistory.length}`;
}
