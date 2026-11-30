import { AVATAR } from "../config";

/** Extra render resolution on top of the device pixel ratio (supersampling). */
export function modelPixelRatio(devicePixelRatio: number): number {
  const dpr = Math.max(1, devicePixelRatio);
  return Math.min(2, Math.max(1, AVATAR.targetRenderScale / dpr));
}
