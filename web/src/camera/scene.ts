/** Cheap local scene-change detection on tiny grayscale thumbnails (pure, testable). */
import { SCENE } from "../config";

export function toGray(rgba: Uint8ClampedArray): Float32Array {
  const out = new Float32Array(rgba.length / 4);
  for (let i = 0; i < out.length; i++) {
    const r = rgba[i * 4] ?? 0;
    const g = rgba[i * 4 + 1] ?? 0;
    const b = rgba[i * 4 + 2] ?? 0;
    out[i] = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  }
  return out;
}

export function meanAbsDiff(a: Float32Array, b: Float32Array): number {
  if (a.length !== b.length || a.length === 0) return 1;
  let sum = 0;
  for (let i = 0; i < a.length; i++) sum += Math.abs((a[i] ?? 0) - (b[i] ?? 0));
  return sum / a.length;
}

/**
 * Remembers the last "reference" view. A frame counts as a new scene when it differs enough from
 * the reference; it then becomes the new reference. The server ORs these flags until a photo is
 * actually sent, so nothing is lost if this frame is not attached.
 */
export class SceneTracker {
  private reference: Float32Array | null = null;

  update(thumb: Float32Array): boolean {
    if (!this.reference) {
      this.reference = thumb;
      return false;
    }
    const changed = meanAbsDiff(this.reference, thumb) > SCENE.changeThreshold;
    if (changed) this.reference = thumb;
    return changed;
  }
}

export interface FaceGeometry {
  readonly noseX: number;
  readonly noseY: number;
  readonly leftEyeX: number;
  readonly leftEyeY: number;
  readonly rightEyeX: number;
  readonly rightEyeY: number;
}

/** Head roughly facing the screen: nose near the middle of the eyes, horizontally and vertically. */
export function isLookingAtScreen(f: FaceGeometry): boolean {
  const eyeDist = Math.hypot(f.rightEyeX - f.leftEyeX, f.rightEyeY - f.leftEyeY);
  if (eyeDist < 1e-6) return false;
  const midX = (f.leftEyeX + f.rightEyeX) / 2;
  const midY = (f.leftEyeY + f.rightEyeY) / 2;
  const yaw = Math.abs(f.noseX - midX) / eyeDist;
  const pitch = (f.noseY - midY) / eyeDist; // nose sits below the eyes when facing forward
  return yaw < SCENE.maxYaw && pitch > SCENE.minPitch && pitch < SCENE.maxPitch;
}

/** Debounce: an observation must hold for N samples before it is reported. */
export class StableValue<T> {
  private candidate: T | undefined;
  private count = 0;
  private reported: T | undefined;

  constructor(private readonly needed: number) {}

  /** Returns the value when it becomes stable and differs from the last reported one. */
  push(value: T, same: (a: T, b: T) => boolean): T | undefined {
    if (this.candidate !== undefined && same(this.candidate, value)) this.count += 1;
    else {
      this.candidate = value;
      this.count = 1;
    }
    if (this.count < this.needed) return undefined;
    if (this.reported !== undefined && same(this.reported, value)) return undefined;
    this.reported = value;
    return value;
  }
}
