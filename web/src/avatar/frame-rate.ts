/**
 * How often the teacher is drawn. Drawing her is what warms a device most during a lesson: a
 * Mac got hot in a 3-minute lesson when she was drawn at the screen's full rate, up to 120 frames
 * a second on a ProMotion screen (admin note #44, 2026-12-03). Her lips look smooth at 30, and
 * her breathing and blinking between turns need less.
 */

/** Frames a second while she speaks (and a moment after). */
export const SPEAKING_FPS = 30;
/** Frames a second the rest of the time. */
export const IDLE_FPS = 20;
/** She counts as speaking above this loudness of her own voice... */
export const SPEAKING_RMS = 0.01;
/** ...and for this long after it, so the pauses between her words stay smooth. */
export const SPEAKING_TAIL_S = 0.6;

export class FrameRate {
  private quietFor = SPEAKING_TAIL_S; // starts calm: nothing has been said yet

  /** The frame-rate limit to use now, given her voice's loudness over the last `dt` seconds. */
  step(rms: number, dt: number): number {
    this.quietFor = rms > SPEAKING_RMS ? 0 : this.quietFor + dt;
    return this.quietFor < SPEAKING_TAIL_S ? SPEAKING_FPS : IDLE_FPS;
  }
}

/** How many frames were really drawn, for the lesson journal. */
export class FrameMeter {
  private frames = 0;
  private ms = 0;

  frame(deltaMs: number): void {
    this.frames += 1;
    this.ms += deltaMs;
  }

  /** Frames a second since the last call (0 when nothing was drawn). */
  take(): number {
    const fps = this.ms > 0 ? Math.round((this.frames * 1000) / this.ms) : 0;
    this.frames = 0;
    this.ms = 0;
    return fps;
  }
}
