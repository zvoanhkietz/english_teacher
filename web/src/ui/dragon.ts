/**
 * The learner's dragon: one stage per CEFR band, from a hatchling (A1) to a legend (C1). The
 * one word the app uses for "how far you are" (the codes A1..C1 stay as a small tag). Each stage
 * has its own picture in public/dragons/. Server mirror: tutor/learner/dragon.py.
 */

export const STAGE_CODES = ["A1", "A2", "B1", "B2", "C1"] as const;
export type StageCode = (typeof STAGE_CODES)[number];

export const STAGE_NAMES: Readonly<Record<StageCode, string>> = {
  A1: "Hatchling",
  A2: "Fledgling",
  B1: "Flyer",
  B2: "Soarer",
  C1: "Legend",
};

function stageCode(cefr: string | null | undefined): StageCode {
  if (cefr === "C2") return "C1"; // past C1 the dragon is grown
  return (STAGE_CODES as readonly string[]).includes(cefr ?? "") ? (cefr as StageCode) : "A1";
}

/** "Fledgling" for "A2" (C2 shares C1's stage; unknown is the hatchling). */
export function stageName(cefr: string | null | undefined): string {
  return STAGE_NAMES[stageCode(cefr)];
}

/** "Fledgling · A2". */
export function stageLabel(cefr: string | null | undefined): string {
  const code = cefr === "C2" ? "C2" : stageCode(cefr);
  return `${stageName(cefr)} · ${code}`;
}

/** The stage after this one ("Flyer" after "A2"), or null for a grown dragon. */
export function nextStageName(cefr: string | null | undefined): string | null {
  const i = STAGE_CODES.indexOf(stageCode(cefr));
  const next = STAGE_CODES[i + 1];
  return cefr === "C2" || next === undefined ? null : STAGE_NAMES[next];
}

// ---------- pictures ----------
/** One picture per stage (public/dragons/, 256 px WebP with a transparent background). */
export function dragonSrc(cefr: string | null | undefined): string {
  return `/dragons/${stageCode(cefr)}.webp`;
}

/** The dragon of this stage, `size` px square. Decoration: the text next to it names it. */
export function dragonArt(cefr: string | null | undefined, size = 32): HTMLImageElement {
  const img = document.createElement("img");
  const code = stageCode(cefr);
  img.src = dragonSrc(code);
  img.alt = "";
  img.width = size;
  img.height = size;
  img.decoding = "async";
  img.draggable = false;
  img.setAttribute("aria-hidden", "true");
  img.className = code === "C1" ? "dragon-art legend" : "dragon-art";
  img.dataset.stage = code;
  return img;
}
