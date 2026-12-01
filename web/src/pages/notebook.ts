/**
 * The learner's notebook: mistakes made again and again, and the new words from every lesson.
 * Each list has one button that turns it into a review lesson with Emma.
 */
import type { Notebook } from "../api/schemas";
import { el, replaceChildren } from "../ui/dom";
import { lineIcon } from "../ui/icons";
import { loadMoreButton } from "../ui/load-more";
import { type FetchVoice, speakerButton } from "../ui/speaker";
import { errorBox } from "./profiles";

export interface NotebookView {
  readonly state: "loading" | "error" | "ready";
  readonly mistakes: readonly {
    readonly said: string;
    readonly better: string;
    readonly why: string;
    readonly timesText: string;
    readonly repeated: boolean;
  }[];
  readonly words: readonly { readonly en: string; readonly vi: string }[];
  readonly mistakesTitle: string;
  readonly wordsTitle: string;
  /** Older items are waiting behind "Xem thêm". */
  readonly moreMistakes: boolean;
  readonly moreWords: boolean;
  readonly error: string | null;
}

export function notebookView(book: Notebook | null, error: string | null): NotebookView {
  if (book === null) {
    return {
      state: error ? "error" : "loading",
      mistakes: [],
      words: [],
      mistakesTitle: "Lỗi hay mắc",
      wordsTitle: "Từ mới",
      moreMistakes: false,
      moreWords: false,
      error,
    };
  }
  const mistakes = book.mistakesTotal ?? book.mistakes.length;
  const words = book.wordsTotal ?? book.words.length;
  return {
    state: "ready",
    mistakes: book.mistakes.map((m) => ({
      said: m.said,
      better: m.better,
      why: m.whyVi,
      timesText: m.count > 1 ? `${m.count} lần` : "",
      repeated: m.count > 1,
    })),
    words: book.words.map((w) => ({ en: w.en, vi: w.vi })),
    mistakesTitle: `Lỗi hay mắc (${mistakes})`,
    wordsTitle: `Từ mới (${words})`,
    moreMistakes: mistakes > book.mistakes.length,
    moreWords: words > book.words.length,
    error,
  };
}

export interface NotebookHandlers {
  readonly onReview: (what: "words" | "mistakes") => void;
  readonly onRetry: () => void;
  /** Show more of both lists. */
  readonly onMore?: () => void;
  /** Emma's English voice; without it the browser's voice reads. */
  readonly voice?: FetchVoice;
}

const NO_VOICE: FetchVoice = () => Promise.reject(new Error("no voice"));

function reviewButton(label: string, testid: string, run: () => void): HTMLElement {
  const button = el("button", { class: "primary", type: "button", "data-testid": testid }, [
    lineIcon("play", 18),
    el("span", { text: label }),
  ]);
  button.addEventListener("click", run);
  return button;
}

function head(title: string, icon: "target" | "words", tone: string, action: HTMLElement | null) {
  return el("header", { class: "card-head" }, [
    el("span", { class: `icon-badge ${tone}` }, [lineIcon(icon, 18)]),
    el("h2", { class: "section-title", text: title }),
    ...(action ? [action] : []),
  ]);
}

export function renderNotebook(root: HTMLElement, vm: NotebookView, on: NotebookHandlers): void {
  const children: Node[] = [
    el("header", { class: "page-head" }, [
      el("h1", { class: "page-title", text: "Sổ tay" }),
      el("p", { class: "muted", text: "Lỗi và từ mới từ các buổi học, để ôn lại với Emma." }),
    ]),
  ];
  if (vm.state === "loading") children.push(el("p", { class: "muted", text: "Đang tải…" }));
  if (vm.error) children.push(errorBox(vm.error, on.onRetry));
  if (vm.state === "ready") {
    const fixes =
      vm.mistakes.length > 0
        ? el(
            "ul",
            { class: "note-list", "data-testid": "note-mistakes" },
            vm.mistakes.map((m) =>
              el("li", { class: m.repeated ? "note repeated" : "note" }, [
                el("span", { class: "note-said", text: m.said }),
                el("span", { class: "note-say" }, [
                  el("strong", { class: "note-better", lang: "en", text: m.better }),
                  speakerButton(m.better, on.voice ?? NO_VOICE),
                ]),
                el("span", { class: "muted", text: m.why }),
                ...(m.timesText ? [el("span", { class: "note-times", text: m.timesText })] : []),
              ]),
            ),
          )
        : el("p", { class: "muted", text: "Chưa có lỗi nào. Emma sẽ ghi lại khi sửa cho bạn." });
    children.push(
      el("section", { class: "sheet" }, [
        head(
          vm.mistakesTitle,
          "target",
          "coral",
          vm.mistakes.length > 0
            ? reviewButton("Luyện sửa lỗi", "review-mistakes", () => on.onReview("mistakes"))
            : null,
        ),
        fixes,
        ...(vm.moreMistakes && on.onMore ? [loadMoreButton(on.onMore)] : []),
      ]),
    );
    const words =
      vm.words.length > 0
        ? el(
            "ul",
            { class: "word-grid", "data-testid": "note-words" },
            vm.words.map((w) =>
              el("li", { class: "word" }, [
                el("span", { class: "note-say" }, [
                  el("strong", { lang: "en", text: w.en }),
                  speakerButton(w.en, on.voice ?? NO_VOICE),
                ]),
                el("span", { class: "muted", text: w.vi }),
              ]),
            ),
          )
        : el("p", {
            class: "muted",
            text: "Chưa có từ nào. Từ mới xuất hiện sau mỗi buổi được chấm.",
          });
    children.push(
      el("section", { class: "sheet" }, [
        head(
          vm.wordsTitle,
          "words",
          "sun",
          vm.words.length > 0
            ? reviewButton("Ôn bằng trò Đoán từ", "review-words", () => on.onReview("words"))
            : null,
        ),
        words,
        ...(vm.moreWords && on.onMore ? [loadMoreButton(on.onMore)] : []),
      ]),
    );
  }
  replaceChildren(root, [el("div", { class: "notebook", "data-testid": "notebook" }, children)]);
}
