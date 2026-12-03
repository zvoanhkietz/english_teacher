import type { AudioOut } from "../audio/speech-queue";

/** What the app can ask the teacher character to do. */
export interface AvatarControls {
  /** The feeling on her face (and in how she holds her head). */
  mood(name: string): void;
  /** A meaningful gesture; `hold` is how many seconds the words it goes with take. */
  gesture(name: string, hold?: number): void;
  /** The learner is talking: she holds still, leans in and nods now and then. */
  listen(on: boolean): void;
  /** She is working out her answer: eyes up and away until she speaks. */
  think(on: boolean): void;
  pause(): void;
  resume(): void;
  /** How she is being drawn since the last call, for the lesson journal. */
  stats?(): string;
}

export interface AvatarHandle {
  readonly out: AudioOut;
  readonly controls: AvatarControls;
  /** Must run inside a user gesture: resumes audio and loads lip-sync analysis. */
  start(): Promise<void>;
  /**
   * The microphone was closed and opened again (a new lesson): her audio is made anew by the
   * next start(), so the phone routes it as it does now (earphones), not as before.
   */
  renewAudio?(): void;
}
