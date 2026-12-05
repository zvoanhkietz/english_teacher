/**
 * Is the microphone alive, and does it hear anything?
 *
 * A lesson where the device sent no voice event at all (journal 2026-12-02 10:40: the learner
 * answered, Emma stayed silent) cannot be explained afterwards without this: the detector may
 * have stopped getting audio (no frames), the input may have been pure silence (level 0), or
 * the voice may just not have been recognised as speech. So every few seconds the device writes
 * what its microphone delivered to the lesson journal, and a microphone that delivers nothing
 * is opened again.
 */

/** What the microphone delivered since the last look. */
export interface MicHealth {
  /** Frames the voice detector processed (about 31 per second when it runs). */
  readonly frames: number;
  /** Loudest frame (RMS, 0..1). */
  readonly peak: number;
  /** Highest speech probability (0..1). */
  readonly speech: number;
}

/** The health, with the state of the audio context the detector runs on ("none" before it). */
export interface MicReport extends MicHealth {
  readonly audio: string;
  /** The noise filter's audio context ("off" without the filter). */
  readonly filter?: string;
  /** The microphone itself: "live", "muted" (the phone gives silence), "ended" or "none". */
  readonly track?: string;
  /** How noisy the room is before the filter (RMS; decides whether the filter rests). */
  readonly room?: number;
}

export class MicMeter {
  private frames = 0;
  private peak = 0;
  private speech = 0;

  frame(probability: number, level: number): void {
    this.frames += 1;
    if (level > this.peak) this.peak = level;
    if (probability > this.speech) this.speech = probability;
  }

  /** The health since the last call (counting starts again). */
  take(): MicHealth {
    const health = { frames: this.frames, peak: this.peak, speech: this.speech };
    this.frames = 0;
    this.peak = 0;
    this.speech = 0;
    return health;
  }
}

export function healthText(health: MicReport): string {
  const { frames, peak, speech, audio, filter, track, room } = health;
  const base = `frames=${frames} peak=${peak.toFixed(4)} speech=${speech.toFixed(2)} audio=${audio}`;
  const parts = `${filter ? ` filter=${filter}` : ""}${track ? ` track=${track}` : ""}`;
  return `${base}${parts}${room === undefined ? "" : ` room=${room.toFixed(4)}`}`;
}

/** Seconds between two looks at the microphone. */
export const MIC_CHECK_S = 10;
/** The first look comes sooner: a microphone dead from the start is back before the answer. */
export const FIRST_MIC_CHECK_S = 3;

export interface MicWatchDeps {
  /** The microphone's health since the last look; null when there is no microphone. */
  readonly health: () => MicReport | null;
  /** The microphone is meant to be running (page shown, connected). */
  readonly expected: () => boolean;
  readonly report: (what: string, detail: string) => void;
  /**
   * The microphone delivered nothing for `looks` looks in a row: get it going again. The first
   * look of a lesson often finds the audio still starting while the page loads Emma (journal
   * 2026-12-03: suspended at 3 s, running at 13 s), so only a second dead look is worth telling
   * the learner about.
   */
  readonly revive: (health: MicReport, looks: number) => void;
  /** It delivers again after having delivered nothing. */
  readonly recovered: () => void;
  /**
   * It runs but delivered pure silence (not one sample above zero) for `looks` looks in a row.
   * A quiet room behind the phone's own noise gate looks the same for a while; a whole lesson
   * like that (journal 2026-12-02 20:31: 100 s, Emma asked three times) is a broken pipeline.
   */
  readonly silent?: (health: MicReport, looks: number) => void;
  /**
   * There is no microphone at all during a lesson (it is being opened again, or that failed),
   * for `looks` looks in a row. 2026-12-05: a learner's microphone stopped mid-lesson and the
   * page sent nothing more for four minutes, not even these reports.
   */
  readonly missing?: (looks: number) => void;
}

/** Looks at the microphone every `MIC_CHECK_S` seconds of a lesson. */
export class MicWatch {
  private seconds = 0;
  private wait = FIRST_MIC_CHECK_S;
  private deadLooks = 0;
  private silentLooks = 0;
  private missingLooks = 0;

  constructor(private readonly deps: MicWatchDeps) {}

  /** A lesson starts: count from zero. */
  reset(): void {
    this.seconds = 0;
    this.wait = FIRST_MIC_CHECK_S;
    this.deadLooks = 0;
    this.silentLooks = 0;
    this.missingLooks = 0;
    this.deps.health();
  }

  /** Called once a second during a lesson. */
  tick(): void {
    if (!this.deps.expected()) {
      this.reset(); // paused on purpose: what it delivered meanwhile says nothing
      return;
    }
    this.seconds += 1;
    if (this.seconds < this.wait) return;
    this.seconds = 0;
    this.wait = MIC_CHECK_S;
    const health = this.deps.health();
    if (!health) {
      this.missingLooks += 1;
      this.deps.report("mic.none", `looks=${this.missingLooks}`);
      this.deps.missing?.(this.missingLooks);
      return;
    }
    this.missingLooks = 0;
    this.deps.report("mic", healthText(health));
    if (health.frames === 0) {
      this.deadLooks += 1;
      this.deps.report("mic.dead", `audio=${health.audio}`);
      this.deps.revive(health, this.deadLooks);
    } else if (this.deadLooks > 0) {
      this.deadLooks = 0;
      this.deps.recovered();
    }
    this.silentLooks = health.frames > 0 && health.peak === 0 ? this.silentLooks + 1 : 0;
    if (this.silentLooks > 0) this.deps.silent?.(health, this.silentLooks);
  }
}
