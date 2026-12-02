/**
 * How often the teacher is drawn. Her lips need the screen's full rate; her breathing and
 * blinking between turns do not, and drawing her is what warms a phone most during a lesson.
 * So she is drawn at full rate while she speaks and a moment after, and at a calmer rate
 * the rest of the time.
 */

/** Frames a second while she is not speaking. */
export const IDLE_FPS = 30;
/** No limit: as fast as the screen refreshes (what the renderer calls 0). */
export const FULL_RATE = 0;
/** She counts as speaking above this loudness of her own voice... */
export const SPEAKING_RMS = 0.01;
/** ...and for this long after it, so the pauses between her words stay smooth. */
export const SPEAKING_TAIL_S = 0.6;

export class FrameRate {
  private quietFor = SPEAKING_TAIL_S; // starts calm: nothing has been said yet

  /** The frame-rate limit to use now, given her voice's loudness over the last `dt` seconds. */
  step(rms: number, dt: number): number {
    this.quietFor = rms > SPEAKING_RMS ? 0 : this.quietFor + dt;
    return this.quietFor < SPEAKING_TAIL_S ? FULL_RATE : IDLE_FPS;
  }
}
