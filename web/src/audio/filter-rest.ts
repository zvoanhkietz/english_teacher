/**
 * The noise filter rests while the room is quiet.
 *
 * RNNoise runs on every sample of the microphone for the whole lesson. In a quiet room it has
 * nothing to remove, only a phone's battery to use. So the room is listened to once a second,
 * before the filter: when it has been quiet for a while the filter is taken out of the path,
 * and it comes back as soon as a steady noise (a fan, traffic) does.
 */

/** The room's level is the quietest of this many looks: speech comes and goes, a fan stays. */
export const ROOM_LOOKS = 8;
/** Below this (RMS, 0..1) the room is quiet; above `NOISY_RMS` it is noisy; between, no change. */
export const QUIET_RMS = 0.004;
export const NOISY_RMS = 0.012;

export class FilterRest {
  private readonly looks: number[] = [];
  private resting = false;

  /** The room's level now (the quietest recent look), or null before enough looks. */
  get room(): number | null {
    return this.looks.length < ROOM_LOOKS ? null : Math.min(...this.looks);
  }

  get isResting(): boolean {
    return this.resting;
  }

  /**
   * One look at the microphone before the filter (`level`: RMS of a moment of it). Returns
   * true to rest the filter, false to use it again, null to leave things as they are.
   */
  look(level: number): boolean | null {
    this.looks.push(level);
    if (this.looks.length > ROOM_LOOKS) this.looks.shift();
    const room = this.room;
    if (room === null) return null;
    if (!this.resting && room < QUIET_RMS) {
      this.resting = true;
      return true;
    }
    if (this.resting && room > NOISY_RMS) {
      this.resting = false;
      return false;
    }
    return null;
  }

  /** A new filter was built (the microphone was opened again): it starts in use. */
  reset(): void {
    this.looks.length = 0;
    this.resting = false;
  }
}
