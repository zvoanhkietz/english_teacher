/** UI state: an immutable value updated by a pure reducer. */
import { MAX_CAPTIONS, MAX_CORRECTIONS } from "../config";
import type { Phase, ServerJson } from "../protocol";

/** "idle": no connection, and none needed (no lesson, not on the call screen). */
export type Connection = "idle" | "disconnected" | "connecting" | "connected";

export interface Caption {
  readonly id: string;
  /** "score": a challenge round's points, shown as a quiet line between the bubbles. */
  readonly who: "teacher" | "learner" | "score";
  readonly lang: string;
  readonly text: string;
  readonly score?: RoundScore;
  /** Emma's main request in this turn (the end of `text`), highlighted so it is not lost. */
  readonly ask?: string;
}

/** A round's result as the chat shows it. */
export interface RoundScore {
  readonly tone: "good" | "ok" | "low";
  readonly points: string; // "+10", "79%"
  readonly detail: string;
}

export interface CorrectionCard {
  readonly id: number;
  readonly kind: string;
  readonly said: string;
  readonly better: string;
  readonly whyVi: string;
}

export type WaitingFor = "ready" | "answer" | "bye";

export interface UiState {
  readonly connection: Connection;
  readonly lessonActive: boolean;
  /**
   * The connection dropped mid-lesson: the lesson waits on the server for this device
   * (server session/parking.py) and goes on once `lesson.resumed` says so.
   */
  readonly lessonInterrupted: boolean;
  readonly phase: Phase;
  readonly pending: boolean;
  /** The learner pressed "Đợi đã": Emma waits until they speak or release it. */
  readonly holding: boolean;
  /** What Emma is waiting for, said by the server: "are you ready?", "still there?", goodbye. */
  readonly waitingFor: WaitingFor | null;
  /** The microphone hears the learner right now (local VAD). */
  readonly learnerSpeaking: boolean;
  readonly headphones: boolean;
  readonly captions: readonly Caption[];
  readonly corrections: readonly CorrectionCard[];
  readonly level: { readonly cefr: string; readonly confidence: number } | null;
  readonly error: { readonly code: string; readonly message: string } | null;
  /** The learner's voice is taking seconds to reach the server (said in the status line). */
  readonly slowLink: boolean;
  readonly lastE2eMs: number | null;
  readonly e2eHistory: readonly number[];
  readonly showMetrics: boolean;
}

export const initialState: UiState = {
  connection: "idle",
  lessonActive: false,
  lessonInterrupted: false,
  phase: "idle",
  pending: false,
  holding: false,
  waitingFor: null,
  learnerSpeaking: false,
  headphones: false,
  captions: [],
  corrections: [],
  level: null,
  error: null,
  slowLink: false,
  lastE2eMs: null,
  e2eHistory: [],
  showMetrics: false,
};

export type Action =
  | { type: "connection"; value: Connection }
  | { type: "server"; msg: ServerJson }
  | { type: "lesson"; active: boolean }
  | { type: "headphones"; value: boolean }
  | { type: "learnerSpeaking"; value: boolean }
  | { type: "hold"; on: boolean }
  | { type: "slowLink"; on: boolean }
  | { type: "roundScore"; id: string; title: string; score: RoundScore }
  | { type: "toggleMetrics" }
  | { type: "localError"; code: string; message: string }
  | { type: "clearError" };

/** How far back a teacher segment looks for its turn's bubble (English and Vietnamese). */
const MERGE_LOOKBACK = 4;

function appendCaption(captions: readonly Caption[], caption: Caption): readonly Caption[] {
  // A teacher turn shows as at most two bubbles, one per language, in the order she began them
  // (help in Vietnamese comes before the English line to say). Every segment joins its turn's
  // bubble for that language, so bubbles never interleave or repeat a key.
  if (caption.who === "teacher") {
    const from = Math.max(0, captions.length - MERGE_LOOKBACK);
    const index = captions.findIndex((c, i) => i >= from && c.id === caption.id);
    if (index !== -1) {
      const target = captions[index] as Caption;
      const ask = caption.ask ?? target.ask;
      const merged = {
        ...target,
        text: `${target.text} ${caption.text}`.trim(),
        ...(ask ? { ask } : {}),
      };
      return captions.map((c, i) => (i === index ? merged : c));
    }
  }
  return [...captions, caption].slice(-MAX_CAPTIONS);
}

function onServer(state: UiState, msg: ServerJson): UiState {
  switch (msg.type) {
    case "state":
      return {
        ...state,
        phase: msg.state,
        pending: msg.state === "listening" && state.pending,
        holding: msg.state === "listening" && state.holding,
      };
    case "stt.result":
      return {
        ...state,
        pending: false,
        captions: appendCaption(state.captions, {
          id: `u-${msg.utteranceId}`,
          who: "learner",
          lang: msg.language,
          text: msg.text,
        }),
      };
    case "lesson.wait":
      return { ...state, waitingFor: msg.what };
    case "turn.pending":
      return { ...state, pending: true };
    case "speech.segment":
      return {
        ...state,
        pending: false,
        captions: appendCaption(state.captions, {
          id: `t-${msg.turnId}-${msg.lang}`,
          who: "teacher",
          lang: msg.lang,
          text: msg.text,
          ...(msg.ask ? { ask: msg.text } : {}),
        }),
      };
    case "correction": {
      const id = (state.corrections[0]?.id ?? 0) + 1;
      const card = { id, kind: msg.kind, said: msg.said, better: msg.better, whyVi: msg.whyVi };
      return { ...state, corrections: [card, ...state.corrections].slice(0, MAX_CORRECTIONS) };
    }
    case "level":
      return { ...state, level: { cefr: msg.cefr, confidence: msg.confidence } };
    case "metrics":
      if (msg.e2eMs == null) return state;
      return {
        ...state,
        lastE2eMs: msg.e2eMs,
        e2eHistory: [...state.e2eHistory, msg.e2eMs].slice(-50),
      };
    case "error":
      return { ...state, error: { code: msg.code, message: msg.messageVi } };
    case "lesson.resumed":
      // back in the lesson; one that is over is ended by the app (ui/app.ts)
      return { ...state, lessonInterrupted: false };
    default:
      return state;
  }
}

export function reduce(state: UiState, action: Action): UiState {
  switch (action.type) {
    case "connection":
      // a drop does not end the lesson: it waits for this device (cleared by lesson.resumed)
      return {
        ...state,
        connection: action.value,
        lessonInterrupted:
          state.lessonInterrupted || (action.value !== "connected" && state.lessonActive),
      };
    case "server":
      return onServer(state, action.msg);
    case "lesson":
      return action.active
        ? {
            ...state,
            lessonActive: true,
            lessonInterrupted: false,
            captions: [],
            corrections: [],
            error: null,
          }
        : {
            ...state,
            lessonActive: false,
            lessonInterrupted: false,
            holding: false,
            slowLink: false,
            waitingFor: null,
          };
    case "headphones":
      return { ...state, headphones: action.value };
    case "learnerSpeaking":
      // speaking again ends a "wait" (the server ends it too when the words arrive)
      return state.learnerSpeaking === action.value
        ? state
        : {
            ...state,
            learnerSpeaking: action.value,
            holding: action.value ? false : state.holding,
          };
    case "hold":
      return state.holding === action.on ? state : { ...state, holding: action.on };
    case "slowLink":
      return state.slowLink === action.on ? state : { ...state, slowLink: action.on };
    case "roundScore":
      return {
        ...state,
        captions: appendCaption(state.captions, {
          id: action.id,
          who: "score",
          lang: "vi",
          text: action.title,
          score: action.score,
        }),
      };
    case "toggleMetrics":
      return { ...state, showMetrics: !state.showMetrics };
    case "localError":
      return { ...state, error: { code: action.code, message: action.message } };
    case "clearError":
      return state.error === null ? state : { ...state, error: null };
  }
}

export function median(values: readonly number[]): number | null {
  if (values.length === 0) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2
    ? (sorted[mid] ?? null)
    : ((sorted[mid - 1] ?? 0) + (sorted[mid] ?? 0)) / 2;
}

export class Store {
  private state: UiState = initialState;
  private readonly listeners = new Set<(s: UiState) => void>();

  get current(): UiState {
    return this.state;
  }

  dispatch(action: Action): void {
    const next = reduce(this.state, action);
    if (next === this.state) return;
    this.state = next;
    for (const fn of this.listeners) fn(next);
  }

  subscribe(fn: (s: UiState) => void): () => void {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }
}
