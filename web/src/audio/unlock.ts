/**
 * One audio context for everything the teacher says (her voice, its lip-sync), and keeping it
 * running. A browser starts or resumes audio only inside a tap; a phone also suspends it when
 * the screen locks or another app takes the sound. Starting a lesson goes through waits (the
 * connection, loading the character) that end after the tap, so audio was resumed too late and
 * stayed silent: instead every tap and key press resumes it if it is not running.
 */

/** The part of AudioContext this module uses (a fake in tests). */
export interface WakeableAudio {
  readonly state: string;
  resume(): Promise<void>;
}

let shared: AudioContext | null = null;

/**
 * The teacher's audio context, made once, when a lesson first needs it: after the microphone
 * is open (on Android, a context made before that stalls once the phone is in call mode).
 */
export function speechContext(): AudioContext {
  shared ??= new AudioContext();
  return shared;
}

/**
 * Forget the teacher's audio context; the next speechContext() makes a new one. On Android the
 * audio made during one lesson's call mode kept its road after the microphone closed and opened
 * again: the next lesson came out of the phone's speaker, quietly, with earphones on (2026-12-03).
 */
export function renewSpeechContext(): void {
  const old = shared;
  shared = null;
  void old?.close().catch(() => undefined);
}

/** The teacher's audio context if it was made already (nothing to wake before that). */
export function madeSpeechContext(): AudioContext | null {
  return shared;
}

/** Resume `ctx` if it is not running; call it inside a tap. Never throws. */
export function wake(ctx: WakeableAudio | null): void {
  if (!ctx || ctx.state === "running" || ctx.state === "closed") return;
  ctx.resume().catch(() => {
    // not allowed outside a tap: the next tap tries again
  });
}

const GESTURES = ["pointerdown", "touchend", "keydown"] as const;

/** Other audio the app needs running (the microphone's noise filter), woken with the voice. */
const others = new Set<WakeableAudio>();

/** Keep `ctx` running like the teacher's voice (resumed by taps); returns how to stop. */
export function keepAlsoAwake(ctx: WakeableAudio): () => void {
  others.add(ctx);
  wake(ctx);
  return () => others.delete(ctx);
}

/** Resume the audio on every tap or key press, and when the page comes back into view. */
export function keepAwake(doc: Document, ctx: () => WakeableAudio | null): () => void {
  const wakeAll = () => {
    wake(ctx());
    for (const other of others) wake(other);
  };
  const onGesture = wakeAll;
  const onVisible = () => {
    if (!doc.hidden) wakeAll();
  };
  for (const type of GESTURES)
    doc.addEventListener(type, onGesture, { capture: true, passive: true });
  doc.addEventListener("visibilitychange", onVisible);
  return () => {
    for (const type of GESTURES) doc.removeEventListener(type, onGesture, { capture: true });
    doc.removeEventListener("visibilitychange", onVisible);
  };
}

// ---------- telling the learner when her voice cannot be heard ----------
/** How long a context may take to resume before it counts as blocked. */
export const BLOCKED_AFTER_MS = 800;

let onBlocked: (() => void) | null = null;
let told = false;

/** Call `cb` when the teacher has something to say but the phone keeps the audio stopped. */
export function whenSpeechBlocked(cb: (() => void) | null): void {
  onBlocked = cb;
  told = false;
}

/** Speech was queued on `ctx`: if it is still not playing a moment later, tell the learner
 *  (once, until the audio runs again). The tap that closes the message resumes it. */
export function speechQueued(ctx: WakeableAudio): void {
  if (ctx.state === "running") {
    told = false;
    return;
  }
  setTimeout(() => {
    if (ctx.state === "running" || told) return;
    told = true;
    onBlocked?.();
  }, BLOCKED_AFTER_MS);
}
