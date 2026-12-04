/**
 * The learner's notebook: mistakes made again and again, and the new words from every lesson.
 * Two tabs, one list at a time (the words used to sit below sixty mistakes); each list has one
 * button that turns it into a review lesson with Emma. Words are flash cards: the English and its
 * IPA in front, a tap turns the card to the Vietnamese. Redesigned 2026-12-04.
 */
import type { Notebook } from "../api/schemas";
import { KIND_LABEL, sameWords, sameWordText } from "../ui/captions";
import { el, replaceChildren } from "../ui/dom";
import { lineIcon } from "../ui/icons";
import { loadMoreButton } from "../ui/load-more";
import { type FetchVoice, speakerButton } from "../ui/speaker";
import { errorBox } from "./profiles";

export interface NoteMistake {
  readonly said: string;
  readonly better: string;
  readonly why: string;
  readonly timesText: string;
  readonly repeated: boolean;
  /** Said with the right words (a sound was wrong): no "Bạn nói" line to compare. */
  readonly sameWord: boolean;
  readonly kind: string;
  readonly kindLabel: string;
  readonly agoText: string;
}

export interface NotebookView {
  readonly state: "loading" | "error" | "ready";
  readonly mistakes: readonly NoteMistake[];
  readonly words: readonly {
    readonly en: string;
    readonly vi: string;
    /** "/ˈseɪf/", or "" */
    readonly ipaText: string;
    readonly timesText: string;
  }[];
  readonly mistakesTitle: string;
  readonly wordsTitle: string;
  readonly mistakesTotal: number;
  readonly wordsTotal: number;
  /** Older items are waiting behind "Xem thêm". */
  readonly moreMistakes: boolean;
  readonly moreWords: boolean;
  readonly error: string | null;
}

type Tab = "mistakes" | "words";
const DAY_MS = 86_400_000;

/** When a mistake was last made: "hôm nay", "hôm qua", "4 ngày trước", or the date. */
export function agoText(iso: string, now: number = Date.now()): string {
  const at = Date.parse(iso);
  if (!iso || Number.isNaN(at)) return "";
  const day = (ms: number) => {
    const d = new Date(ms);
    return Date.UTC(d.getFullYear(), d.getMonth(), d.getDate());
  };
  const days = Math.round((day(now) - day(at)) / DAY_MS);
  if (days <= 0) return "hôm nay";
  if (days === 1) return "hôm qua";
  if (days < 30) return `${days} ngày trước`;
  const d = new Date(at);
  return `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")}`;
}

function kindLabel(kind: string): string {
  const label = KIND_LABEL[kind.toLowerCase()] ?? "cách nói";
  return label.charAt(0).toUpperCase() + label.slice(1);
}

export function notebookView(
  book: Notebook | null,
  error: string | null,
  now: number = Date.now(),
): NotebookView {
  const empty = { mistakesTotal: 0, wordsTotal: 0, moreMistakes: false, moreWords: false };
  if (book === null) {
    return {
      state: error ? "error" : "loading",
      mistakes: [],
      words: [],
      mistakesTitle: "Lỗi hay mắc",
      wordsTitle: "Từ mới",
      ...empty,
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
      sameWord: sameWords(m.said, m.better),
      kind: m.kind.toLowerCase(),
      kindLabel: kindLabel(m.kind),
      agoText: agoText(m.lastAt, now),
    })),
    words: book.words.map((w) => ({
      en: w.en,
      vi: w.vi,
      ipaText: w.ipa ? `/${w.ipa}/` : "",
      timesText: w.count > 1 ? `×${w.count}` : "",
    })),
    mistakesTitle: `Lỗi hay mắc (${mistakes})`,
    wordsTitle: `Từ mới (${words})`,
    mistakesTotal: mistakes,
    wordsTotal: words,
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

function mistakeItem(m: NoteMistake, voice: FetchVoice): HTMLElement {
  const meta = [
    el("span", { class: `note-kind kind-${m.kind}`, text: m.kindLabel }),
    ...(m.timesText ? [el("span", { class: "note-times", text: m.timesText })] : []),
    ...(m.agoText ? [el("span", { class: "note-ago", text: m.agoText })] : []),
  ];
  return el("li", { class: m.repeated ? "note repeated" : "note", "data-kind": m.kind }, [
    el("span", { class: "note-say" }, [
      el("span", { class: "note-check" }, [lineIcon("check", 16)]),
      el("strong", { class: "note-better", lang: "en", text: m.better }),
      speakerButton(m.better, voice),
    ]),
    m.sameWord
      ? el("span", { class: "note-said", text: sameWordText(m.kind) })
      : el("span", { class: "note-said", lang: "en", text: `Bạn nói: ${m.said}` }),
    ...(m.why ? [el("span", { class: "note-why", text: m.why })] : []),
    el("span", { class: "note-meta" }, meta),
  ]);
}

/** Kind chips: only the kinds there are, "Tất cả" first; a chip hides the other kinds. */
function kindChips(list: HTMLElement, kinds: readonly [string, string][]): HTMLElement {
  const bar = el("div", { class: "kind-chips", role: "group", "aria-label": "Lọc theo loại lỗi" });
  const pick = (kind: string) => {
    for (const chip of bar.querySelectorAll<HTMLElement>(".kind-chip")) {
      chip.setAttribute("aria-pressed", String(chip.dataset.kind === kind));
    }
    for (const li of list.querySelectorAll<HTMLElement>("li")) {
      li.hidden = kind !== "" && li.dataset.kind !== kind;
    }
  };
  for (const [kind, label] of [["", "Tất cả"] as [string, string], ...kinds]) {
    const chip = el("button", {
      class: "kind-chip",
      type: "button",
      "data-kind": kind,
      text: label,
    });
    chip.setAttribute("aria-pressed", String(kind === ""));
    chip.addEventListener("click", () => pick(kind));
    bar.append(chip);
  }
  return bar;
}

function mistakesPanel(vm: NotebookView, on: NotebookHandlers): Node[] {
  if (vm.mistakes.length === 0) {
    return [el("p", { class: "muted", text: "Chưa có lỗi nào. Emma sẽ ghi lại khi sửa cho bạn." })];
  }
  const voice = on.voice ?? NO_VOICE;
  const list = el(
    "ul",
    { class: "note-list", "data-testid": "note-mistakes" },
    vm.mistakes.map((m) => mistakeItem(m, voice)),
  );
  const kinds = [...new Map(vm.mistakes.map((m) => [m.kind, m.kindLabel])).entries()];
  return [
    el("div", { class: "nb-tools" }, [
      kinds.length > 1 ? kindChips(list, kinds) : el("span"),
      reviewButton("Luyện sửa lỗi", "review-mistakes", () => on.onReview("mistakes")),
    ]),
    list,
    ...(vm.moreMistakes && on.onMore ? [loadMoreButton(on.onMore)] : []),
  ];
}

type NoteWord = NotebookView["words"][number];

/** One flash card: the button turns it over; the speaker sits outside it, on both faces. */
function flashCard(w: NoteWord, voice: FetchVoice): HTMLElement {
  const card = el(
    "button",
    {
      class: "flash-card",
      type: "button",
      "aria-pressed": "false",
      "aria-label": `${w.en}${w.ipaText ? ` ${w.ipaText}` : ""}. Lật thẻ xem nghĩa`,
    },
    [
      el("span", { class: "flash-inner" }, [
        el("span", { class: "flash-face front", "aria-hidden": "true" }, [
          el("strong", { class: "flash-en", lang: "en", text: w.en.replaceAll("/", "/\u200b") }),
          ...(w.ipaText ? [el("span", { class: "flash-ipa", text: w.ipaText })] : []),
          el("span", { class: "flash-hint", text: "Chạm để xem nghĩa" }),
        ]),
        el("span", { class: "flash-face back", "aria-hidden": "true" }, [
          el("span", { class: "flash-vi", text: w.vi || "(chưa có nghĩa)" }),
          el("span", { class: "flash-small", lang: "en", text: w.en }),
        ]),
      ]),
    ],
  );
  card.addEventListener("click", () => {
    const shown = card.getAttribute("aria-pressed") === "true";
    card.setAttribute("aria-pressed", String(!shown));
  });
  return el("li", { class: "word flash", "data-find": `${w.en} ${w.vi}`.toLowerCase() }, [
    card,
    speakerButton(w.en, voice),
    ...(w.timesText
      ? [el("span", { class: "word-times", title: "Số lần gặp", text: w.timesText })]
      : []),
  ]);
}

/** "Lật hết": every card shows its meaning, or every card its English again. */
function flipAllButton(grid: HTMLElement): HTMLElement {
  const button = el("button", {
    class: "flip-all",
    type: "button",
    "aria-pressed": "false",
    "data-testid": "flip-all",
    text: "Hiện hết nghĩa",
  });
  button.addEventListener("click", () => {
    const show = button.getAttribute("aria-pressed") !== "true";
    button.setAttribute("aria-pressed", String(show));
    button.textContent = show ? "Ẩn hết nghĩa" : "Hiện hết nghĩa";
    for (const card of grid.querySelectorAll<HTMLElement>(".flash-card")) {
      card.setAttribute("aria-pressed", String(show));
    }
  });
  return button;
}

function wordsPanel(vm: NotebookView, on: NotebookHandlers): Node[] {
  if (vm.words.length === 0) {
    return [
      el("p", { class: "muted", text: "Chưa có từ nào. Từ mới xuất hiện sau mỗi buổi được chấm." }),
    ];
  }
  const voice = on.voice ?? NO_VOICE;
  const grid = el(
    "ul",
    { class: "word-grid", "data-testid": "note-words" },
    vm.words.map((w) => flashCard(w, voice)),
  );
  const search = el("input", {
    class: "word-search",
    type: "search",
    placeholder: "Tìm từ, tiếng Anh hoặc tiếng Việt…",
    "aria-label": "Tìm từ",
    "data-testid": "word-search",
  }) as HTMLInputElement;
  search.addEventListener("input", () => {
    const q = search.value.trim().toLowerCase();
    for (const li of grid.querySelectorAll<HTMLElement>("li")) {
      li.hidden = q !== "" && !(li.dataset.find ?? "").includes(q);
    }
  });
  return [
    el("div", { class: "nb-tools" }, [
      search,
      flipAllButton(grid),
      reviewButton("Ôn bằng trò Đoán từ", "review-words", () => on.onReview("words")),
    ]),
    grid,
    ...(vm.moreWords && on.onMore ? [loadMoreButton(on.onMore)] : []),
  ];
}

function tabs(vm: NotebookView, current: Tab, show: (tab: Tab) => void): HTMLElement {
  const bar = el("div", { class: "nb-tabs", role: "tablist", "aria-label": "Sổ tay" });
  const items: [Tab, string, number, "target" | "words"][] = [
    ["mistakes", "Lỗi hay mắc", vm.mistakesTotal, "target"],
    ["words", "Từ mới", vm.wordsTotal, "words"],
  ];
  for (const [tab, label, count, icon] of items) {
    const button = el(
      "button",
      {
        class: "nb-tab",
        type: "button",
        role: "tab",
        "data-tab": tab,
        "aria-selected": String(tab === current),
      },
      [
        lineIcon(icon, 18),
        el("span", { text: label }),
        el("span", { class: "nb-count", text: String(count) }),
      ],
    );
    button.addEventListener("click", () => show(tab));
    bar.append(button);
  }
  return bar;
}

export function renderNotebook(root: HTMLElement, vm: NotebookView, on: NotebookHandlers): void {
  const before = root.querySelector<HTMLElement>(".notebook")?.dataset.tab;
  let current: Tab = before === "words" ? "words" : "mistakes";
  const book = el("div", { class: "notebook", "data-testid": "notebook", "data-tab": current });
  const children: Node[] = [
    el("header", { class: "page-head" }, [
      el("h1", { class: "page-title", text: "Sổ tay" }),
      el("p", { class: "muted", text: "Lỗi và từ mới từ các buổi học, để ôn lại với Emma." }),
    ]),
  ];
  if (vm.state === "loading") children.push(el("p", { class: "muted", text: "Đang tải…" }));
  if (vm.error) children.push(errorBox(vm.error, on.onRetry));
  if (vm.state === "ready") {
    const panels: Record<Tab, HTMLElement> = {
      mistakes: el(
        "section",
        { class: "sheet nb-panel", role: "tabpanel", "data-panel": "mistakes" },
        mistakesPanel(vm, on),
      ),
      words: el(
        "section",
        { class: "sheet nb-panel", role: "tabpanel", "data-panel": "words" },
        wordsPanel(vm, on),
      ),
    };
    const show = (tab: Tab) => {
      current = tab;
      book.dataset.tab = tab;
      for (const [name, panel] of Object.entries(panels)) panel.hidden = name !== tab;
      for (const t of bar.querySelectorAll<HTMLElement>("[role=tab]")) {
        t.setAttribute("aria-selected", String(t.dataset.tab === tab));
      }
    };
    const bar = tabs(vm, current, show);
    children.push(bar, panels.mistakes, panels.words);
    show(current);
  }
  book.append(...children);
  replaceChildren(root, [book]);
}
