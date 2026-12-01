/**
 * Decides what learner speech means while the teacher may be talking.
 *
 * - teacher silent: speech is a normal turn (`speech.started`, then the utterance is sent)
 * - teacher talking: duck on first sound and send the utterance marked `overlap`; the teacher
 *   stops only when the server confirms real words that are not her own echo (`confirm`)
 * - just after the teacher stopped: speech may be her echo tail, or the learner answering at
 *   once: it is sent marked `overlap`, and the server compares its words with hers
 * - on laptop speakers the VAD needs louder speech while the teacher talks (echo guard)
 */
import {
  DUCK_GAIN,
  POST_PLAYBACK_GUARD_MS,
  VAD_LISTENING,
  VAD_TEACHER_SPEAKING_SPEAKERS,
  type VadThresholds,
} from "../config";
import type { ClientJson } from "../protocol";

export interface BargeInDeps {
  readonly isPlaying: () => boolean;
  readonly bargeIn: () => void;
  readonly setGain: (gain: number) => void;
  readonly setVad: (t: VadThresholds) => void;
  readonly send: (msg: ClientJson) => void;
  readonly now: () => number; // ms
  readonly headphones: () => boolean;
}

export class BargeInController {
  private stoppedAt = Number.NEGATIVE_INFINITY;
  private ducked = false;
  private overlapCurrent = false;
  /** Whether the last finished utterance started while the teacher was talking. */
  lastOverlap = false;

  constructor(private readonly deps: BargeInDeps) {}

  onPlayingChange(playing: boolean): void {
    if (playing) {
      this.deps.setVad(this.deps.headphones() ? VAD_LISTENING : VAD_TEACHER_SPEAKING_SPEAKERS);
    } else {
      this.stoppedAt = this.deps.now();
      this.deps.setVad(VAD_LISTENING);
      this.ducked = false;
    }
  }

  onSpeechStart(): void {
    this.overlapCurrent = false;
    if (this.deps.isPlaying()) {
      this.deps.setGain(DUCK_GAIN);
      this.ducked = true;
    }
  }

  onSpeechRealStart(): void {
    if (this.deps.isPlaying()) {
      // Could be the learner, or the teacher's own voice / room noise: stay ducked and let
      // the server check the words before stopping her.
      this.overlapCurrent = true;
      return;
    }
    if (this.deps.now() - this.stoppedAt < POST_PLAYBACK_GUARD_MS) {
      // dropping it lost whole answers given the moment she stopped (journal 2026-12-02: 5 s)
      this.overlapCurrent = true;
    }
    this.deps.send({ type: "speech.started" });
  }

  onMisfire(): void {
    this.restoreGain();
    this.overlapCurrent = false;
  }

  /** The server heard real words over the teacher: stop her now. */
  confirm(): void {
    this.ducked = false;
    if (this.deps.isPlaying()) this.deps.bargeIn();
  }

  /** The utterance is over (it is always sent: the server screens it, see `lastOverlap`). */
  onSpeechEnd(): void {
    this.restoreGain();
    this.lastOverlap = this.overlapCurrent;
    this.overlapCurrent = false;
  }

  private restoreGain(): void {
    if (this.ducked) {
      this.deps.setGain(1);
      this.ducked = false;
    }
  }
}
