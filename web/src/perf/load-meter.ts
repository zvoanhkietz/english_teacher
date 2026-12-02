/**
 * Is this device keeping up?
 *
 * On a phone a lesson runs the 3D teacher, the face tracker, the voice detector and the noise
 * filter at once. When the page's main thread is busy for seconds, everything waits behind it:
 * recordings left the phone 6-27 s late although the connection was fast (journals 2026-12-02
 * evening). These meters put numbers on that in the lesson journal.
 */

/** How long one kind of repeated work takes. */
export class WorkMeter {
  private count = 0;
  private total = 0;
  private worst = 0;

  add(ms: number): void {
    this.count += 1;
    this.total += ms;
    if (ms > this.worst) this.worst = ms;
  }

  /** "runs x average/worst ms" since the last call, e.g. "78x41/230". */
  take(): string {
    const average = this.count > 0 ? Math.round(this.total / this.count) : 0;
    const text = `${this.count}x${average}/${Math.round(this.worst)}`;
    this.count = 0;
    this.total = 0;
    this.worst = 0;
    return text;
  }
}

/** What the page must expect between two ticks of a once-a-second timer. */
const TICK_MS = 1000;

/**
 * How badly the main thread was held up: how late the once-a-second timer fired at worst, and
 * the browser's own list of long tasks (total and longest, where the browser reports them).
 */
export class LoopMeter {
  private last: number | null = null;
  private late = 0;
  private longTotal = 0;
  private longWorst = 0;

  constructor(watchLongTasks = true) {
    if (!watchLongTasks || typeof PerformanceObserver === "undefined") return;
    try {
      new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) this.longTask(entry.duration);
      }).observe({ type: "longtask" });
    } catch {
      // this browser does not report long tasks: the timer's lateness still tells
    }
  }

  longTask(ms: number): void {
    this.longTotal += ms;
    if (ms > this.longWorst) this.longWorst = ms;
  }

  /** Called by the once-a-second timer, with the current time in ms. */
  tick(now: number): void {
    if (this.last !== null) this.late = Math.max(this.late, now - this.last - TICK_MS);
    this.last = now;
  }

  /** A pause on purpose (lesson start, page hidden) is not lateness. */
  restart(): void {
    this.last = null;
    this.late = 0;
    this.longTotal = 0;
    this.longWorst = 0;
  }

  /** "late=<worst timer delay> long=<total>/<longest>" in ms since the last call. */
  take(): string {
    const text = `late=${Math.round(this.late)} long=${Math.round(this.longTotal)}/${Math.round(this.longWorst)}`;
    this.late = 0;
    this.longTotal = 0;
    this.longWorst = 0;
    return text;
  }
}
