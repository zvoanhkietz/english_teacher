/**
 * Sending what the learner said so far a little ahead (server: session/early_stt.py).
 *
 * The voice detector ends a recording after ~0.9 s of silence, then it is sent and transcribed
 * (~0.6 s). When the learner has been quiet for ~0.3 s, what the detector holds so far goes ahead
 * and is transcribed meanwhile. When the recording ends, it says whether it only added silence to
 * that preview: its first samples are exactly the preview's, and every frame after it scored as
 * silence (below the detector's own "not speech" line). Only then may the server use the
 * preview's transcript. A learner who goes on speaking, even softly, makes it useless, and the
 * recording is transcribed as before: the answer never changes, only the wait does.
 *
 * It also tells how long ago the learner stopped speaking, so the wait they feel until Emma's
 * voice can be measured (see app.ts "wait").
 */
import { VAD_LISTENING, VAD_TIMING } from "../config";
import { FRAME_MS } from "./end-of-speech";

/** Silence after speech before the recording so far goes ahead: ~0.3 s. */
export const PREVIEW_QUIET_FRAMES = 10;
/** The detector's own "not speech" line in normal listening: quieter frames are silence. */
const SILENCE_BELOW = VAD_LISTENING.negativeSpeechThreshold;
/** As much speech as the detector needs before a recording counts at all. */
const MIN_SPEECH_FRAMES = Math.ceil(VAD_TIMING.minSpeechMs / FRAME_MS);

export interface SpeechEndInfo {
  /** The recording only added silence to the preview that went ahead. */
  readonly sentAhead: boolean;
  /** How long ago the learner's last voiced frame was, in ms (the wait they feel starts then). */
  readonly quietMs: number;
}

/** The detector's view of a frame: its speech probability and whether it counts as speech. */
export interface FrameView {
  readonly probability: number;
  readonly isSpeech: boolean;
  /** The detector is inside a recording right now. */
  readonly speaking: boolean;
}

export function startsWith(audio: Float32Array, head: Float32Array): boolean {
  if (head.length === 0 || audio.length < head.length) return false;
  for (let i = 0; i < head.length; i += 1) if (audio[i] !== head[i]) return false;
  return true;
}

export class EarlyPreview {
  private speechFrames = 0;
  private quietFrames = 0;
  private sinceVoice = 0; // frames since the last voiced one
  private ahead: Float32Array | null = null; // sent, and nothing but silence since
  private sentThisPause = false;

  /**
   * One frame, before the detector adds it to its recording. `recording` gives what the
   * detector holds so far plus this frame. Returns audio to send ahead, or null.
   */
  frame(view: FrameView, recording: () => Float32Array | null): Float32Array | null {
    if (view.isSpeech) {
      this.speechFrames += 1;
      this.sinceVoice = 0;
    } else {
      this.sinceVoice += 1;
    }
    if (view.probability >= SILENCE_BELOW) {
      // not silence: what went ahead no longer stands; another pause may send again
      this.quietFrames = 0;
      this.ahead = null;
      this.sentThisPause = false;
      return null;
    }
    this.quietFrames += 1;
    if (
      this.sentThisPause ||
      !view.speaking ||
      this.speechFrames < MIN_SPEECH_FRAMES ||
      this.quietFrames < PREVIEW_QUIET_FRAMES
    ) {
      return null;
    }
    const audio = recording();
    if (!audio || audio.length === 0) return null;
    this.ahead = audio;
    this.sentThisPause = true;
    return audio;
  }

  /** The detector ended the recording `audio`. */
  end(audio: Float32Array): SpeechEndInfo {
    const info = {
      sentAhead: this.ahead !== null && startsWith(audio, this.ahead),
      quietMs: this.sinceVoice * FRAME_MS,
    };
    this.reset();
    return info;
  }

  /** A misfire, a pause or a new microphone: start over. */
  reset(): void {
    this.speechFrames = 0;
    this.quietFrames = 0;
    this.sinceVoice = 0;
    this.ahead = null;
    this.sentThisPause = false;
  }
}
