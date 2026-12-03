/**
 * The cloud beside Emma's head: what she is doing right now and what the learner can do about
 * it. One look answers "is it my turn?", "did she hear me?", "is she still there?", also on a
 * phone and with the chat closed (it names a state, never the words of the lesson).
 */
import type { UiState } from "../state/store";
import { type LineIcon, lineIcon } from "./icons";

export type CueKind =
  | "ready" // she asked whether they are ready and waits for any answer
  | "still-there" // nobody answered for a while: she asked whether they are still there
  | "bye" // she is saying goodbye; the lesson closes by itself
  | "you" // their turn
  | "listening" // the microphone hears them
  | "go-on" // they paused mid-sentence: she waits for the rest
  | "holding" // they pressed "Đợi đã"
  | "thinking"
  | "speaking";

export interface CueView {
  readonly kind: CueKind;
  readonly label: string;
  /** What the learner can do now ("" when there is nothing to do but listen). */
  readonly hint: string;
}

const VIEWS: Readonly<Record<CueKind, CueView>> = {
  ready: { kind: "ready", label: "Sẵn sàng chưa?", hint: "Nói “Yes” để bắt đầu" },
  "still-there": {
    kind: "still-there",
    label: "Bạn còn đó không?",
    hint: "Nói gì đó để học tiếp",
  },
  bye: { kind: "bye", label: "Hẹn gặp lại!", hint: "" },
  you: { kind: "you", label: "Đến lượt bạn", hint: "Hãy nói đi" },
  listening: { kind: "listening", label: "Đang nghe bạn", hint: "" },
  "go-on": { kind: "go-on", label: "Nói tiếp đi…", hint: "Mình vẫn đang nghe" },
  holding: { kind: "holding", label: "Mình chờ bạn", hint: "Cứ nghĩ, nói khi sẵn sàng" },
  thinking: { kind: "thinking", label: "Đang nghĩ…", hint: "" },
  speaking: { kind: "speaking", label: "Đang nói", hint: "Bạn nghe nhé" },
};

/** What the cloud says for this state of the lesson (null: no lesson, no cloud). */
export function cueView(state: UiState): CueView | null {
  if (!state.lessonActive || state.connection !== "connected") return null;
  if (state.waitingFor === "bye") return VIEWS.bye;
  if (state.learnerSpeaking) return VIEWS.listening;
  if (state.holding) return VIEWS.holding;
  if (state.pending) return VIEWS["go-on"];
  if (state.phase === "thinking") return VIEWS.thinking;
  if (state.phase === "speaking") return VIEWS.speaking;
  if (state.waitingFor === "ready") return VIEWS.ready;
  if (state.waitingFor === "answer") return VIEWS["still-there"];
  return VIEWS.you;
}

/** Thinking shows three moving dots instead of a picture. */
const ICONS: Readonly<Record<Exclude<CueKind, "thinking">, LineIcon>> = {
  ready: "help",
  "still-there": "help",
  bye: "hand",
  you: "mic",
  listening: "ear",
  "go-on": "ear",
  holding: "clock",
  speaking: "audio",
};
const ICON_PX = 22;

export interface HeadCueElements {
  readonly headCue: HTMLElement;
  readonly cueIcon: HTMLElement;
  readonly cueText: HTMLElement;
  readonly cueHint: HTMLElement;
}

function drawIcon(slot: HTMLElement, kind: CueKind): void {
  if (kind === "thinking") {
    slot.replaceChildren(...[0, 1, 2].map(() => document.createElement("i")));
    return;
  }
  slot.replaceChildren(lineIcon(ICONS[kind], ICON_PX));
}

export function renderHeadCue(ui: HeadCueElements, state: UiState): void {
  const view = cueView(state);
  ui.headCue.hidden = view === null;
  if (view === null) return;
  if (ui.headCue.dataset.cue !== view.kind) {
    ui.headCue.dataset.cue = view.kind;
    drawIcon(ui.cueIcon, view.kind);
  }
  if (ui.cueText.textContent !== view.label) ui.cueText.textContent = view.label;
  if (ui.cueHint.textContent !== view.hint) ui.cueHint.textContent = view.hint;
  ui.cueHint.hidden = view.hint === "";
}
