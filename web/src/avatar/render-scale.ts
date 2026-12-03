/**
 * How sharply the teacher is drawn: at the screen's own pixel density, no more. She used to be
 * drawn at about 3x CSS pixels with antialiasing on top (1.5x the pixels a Retina screen has),
 * which kept the GPU busy enough to warm a Mac (admin note #44).
 */
export function renderResolution(devicePixelRatio: number): number {
  return Number.isFinite(devicePixelRatio) && devicePixelRatio > 0 ? devicePixelRatio : 1;
}

/** What kind of device this is, for the lesson journal ("mac", "iphone", "android"...). */
export function deviceKind(userAgent: string, touchPoints = 0): string {
  const ua = userAgent.toLowerCase();
  if (ua.includes("iphone")) return "iphone";
  if (ua.includes("ipad") || (ua.includes("macintosh") && touchPoints > 1)) return "ipad";
  if (ua.includes("android")) return "android";
  if (ua.includes("macintosh") || ua.includes("mac os")) return "mac";
  if (ua.includes("windows")) return "windows";
  if (ua.includes("linux") || ua.includes("cros")) return "linux";
  return "other";
}
