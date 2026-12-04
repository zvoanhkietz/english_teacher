/**
 * Drawn medals for the tiered badges. A tier is a land of the roadmap, and its medal shows that
 * land: A1 the fields, A2 the small town, B1 the wooded hills, B2 the mountain pass, C1 the sky.
 * In the middle sits the family's own little picture (a rising sun for "Chim sớm", an owl for
 * "Cú đêm", a microphone for "Giờ nói"...). All markup here is fixed: no learner text goes in.
 */

const SVG_NS = "http://www.w3.org/2000/svg";

export interface Land {
  readonly band: string;
  readonly name: string;
  readonly sky: string;
  readonly ground: string;
  readonly ring: string;
}

export const LANDS: readonly Land[] = [
  { band: "A1", name: "Cánh đồng", sky: "#eefbe2", ground: "#a6dc8c", ring: "#4f9e3f" },
  { band: "A2", name: "Thị trấn", sky: "#fff3e0", ground: "#f5c98f", ring: "#d9822b" },
  { band: "B1", name: "Đồi rừng", sky: "#e2f4e6", ground: "#7cc596", ring: "#2a7f52" },
  { band: "B2", name: "Đèo núi", sky: "#eaeff7", ground: "#a9b9d4", ring: "#4f6389" },
  { band: "C1", name: "Bầu trời", sky: "#e6f4ff", ground: "#94c8f6", ring: "#2f7ccc" },
];

export function landOf(tier: number): Land {
  return LANDS[Math.max(0, Math.min(LANDS.length - 1, tier))] as Land;
}

/** Each land's scenery, along the bottom of a 64-wide medal. */
const MOTIFS: readonly string[] = [
  // A1: grass and flowers
  `<path d="M4 52q6-6 12 0t12 0 12 0 12 0 12 0V64H4z" fill="#64b84f"/>
   <circle cx="16" cy="48" r="2.2" fill="#ff7a45"/><circle cx="31" cy="50" r="2" fill="#fff"/>
   <circle cx="46" cy="48" r="2.2" fill="#ffd166"/>`,
  // A2: little houses
  `<path d="M9 60V48l7-6 7 6v12z" fill="#f08a4b"/><path d="M24 60V45l8-7 8 7v15z" fill="#e2603f"/>
   <path d="M41 60V49l6-5 6 5v11z" fill="#f4a261"/>
   <rect x="14" y="50" width="4" height="4" fill="#fff"/><rect x="30" y="48" width="4" height="4"
   fill="#fff"/><rect x="45" y="51" width="4" height="4" fill="#fff"/>`,
  // B1: pines on a hill
  `<path d="M2 62q30-16 60 0z" fill="#4e9f6b"/><path d="M12 58l7-16 7 16z" fill="#2a7f52"/>
   <path d="M26 56l8-20 8 20z" fill="#3a9a62"/><path d="M41 58l6-14 6 14z" fill="#2a7f52"/>`,
  // B2: mountains with snow
  `<path d="M2 62l16-24 9 11 9-13 26 26z" fill="#5d7299"/>
   <path d="M18 38l-5 7 5-2 3 3z" fill="#fff"/><path d="M36 36l-4 6 4-2 3 2z" fill="#fff"/>`,
  // C1: clouds
  `<path d="M8 56a6 6 0 0 1 6-7a7 7 0 0 1 13 1a5 5 0 0 1 3 9H11a4 4 0 0 1-3-3z" fill="#fff"/>
   <path d="M33 54a5 5 0 0 1 5-6a7 7 0 0 1 13 1a5 5 0 0 1 3 9H36a4 4 0 0 1-3-4z" fill="#fff"/>`,
];

const MISSION_GLYPHS: Readonly<Record<string, string>> = {
  vocab_guess: `<rect x="8" y="8" width="24" height="30" rx="3" fill="#fff" stroke="#e0a821"
    stroke-width="2.5"/><text x="20" y="28" text-anchor="middle" font-size="12" font-weight="800"
    fill="#c98a0c" font-family="sans-serif">Aa</text><circle cx="35" cy="34" r="8"
    fill="#ff7a45"/><text x="35" y="38.5" text-anchor="middle" font-size="12" font-weight="800"
    fill="#fff" font-family="sans-serif">?</text>`,
  story_build: `<path d="M6 12c6-2 12-1 18 3v23c-6-4-12-5-18-3z" fill="#cfe5ff"/>
    <path d="M42 12c-6-2-12-1-18 3v23c6-4 12-5 18-3z" fill="#9fc9f5"/>
    <path d="M9 31l5-7 4 5 3-3 3 4z" fill="#2f7ccc"/><circle cx="13" cy="19" r="2.2"
    fill="#ffb703"/><path d="M28 20h10M28 25h10M28 30h7" stroke="#fff" stroke-width="2"/>`,
  quick_fire: `<circle cx="21" cy="27" r="13" fill="#fff" stroke="#ff7a45" stroke-width="3"/>
    <rect x="18" y="8" width="6" height="4" rx="1" fill="#ff7a45"/>
    <path d="M21 27V19M21 27l5 3" stroke="#333" stroke-width="2.5" stroke-linecap="round"/>
    <path d="M37 6l-7 14h6l-4 14 11-17h-6l4-11z" fill="#ffb703"/>`,
  listen_story: `<path d="M18 31c0-9 4-17 11-17s10 6 10 11c0 6-6 7-6 12a6 6 0 0 1-11 2"
    stroke="#2f7ccc" stroke-width="3.5" fill="none" stroke-linecap="round"/>
    <path d="M25 26a4 4 0 0 1 7-1" stroke="#2f7ccc" stroke-width="3" fill="none"
    stroke-linecap="round"/><path d="M11 21a8 8 0 0 0 0 10M6 17a14 14 0 0 0 0 18"
    stroke="#4fb3a9" stroke-width="3" fill="none" stroke-linecap="round"/>`,
  role_play: `<circle cx="17" cy="21" r="12" fill="#ffb703"/><circle cx="13" cy="19" r="1.8"
    fill="#333"/><circle cx="21" cy="19" r="1.8" fill="#333"/><path d="M11 24q6 6 12 0"
    stroke="#333" stroke-width="2.2" fill="none" stroke-linecap="round"/>
    <circle cx="32" cy="29" r="12" fill="#8b6cf0"/><circle cx="28" cy="27" r="1.8" fill="#fff"/>
    <circle cx="36" cy="27" r="1.8" fill="#fff"/><path d="M27 35q5-5 10 0" stroke="#fff"
    stroke-width="2.2" fill="none" stroke-linecap="round"/>`,
};

/** The family's picture, in a 48 x 48 box. */
const GLYPHS: Readonly<Record<string, string>> = {
  streak: `<path d="M24 5c3 7 11 12 11 21a11 11 0 0 1-22 0c0-5 3-9 5-12 0 4 2 7 4 7-2-6 0-12 2-16z"
    fill="#ff7a45"/><path d="M24 26c2 2 5 5 5 8a5 5 0 0 1-10 0c0-3 3-6 5-8z" fill="#ffd166"/>`,
  lessons: `<path d="M6 12c6-2 12-1 18 3v23c-6-4-12-5-18-3z" fill="#4fb3a9"/>
    <path d="M42 12c-6-2-12-1-18 3v23c6-4 12-5 18-3z" fill="#86d6cc"/>
    <path d="M31 13v11l3-2 3 2V12" fill="#ff7a45"/>`,
  talk: `<rect x="19" y="6" width="10" height="20" rx="5" fill="#8b6cf0"/>
    <path d="M14 21a10 10 0 0 0 20 0M24 31v6M18 38h12" stroke="#8b6cf0" stroke-width="3"
    fill="none" stroke-linecap="round"/><path d="M39 12a11 11 0 0 1 0 14M9 12a11 11 0 0 0 0 14"
    stroke="#f5a524" stroke-width="3" fill="none" stroke-linecap="round"/>`,
  early: `<path d="M11 33a13 13 0 0 1 26 0z" fill="#ffb703"/><path d="M24 9v6M10 16l4 4M38 16l-4 4
    M5 27l5 1M43 27l-5 1" stroke="#f59e0b" stroke-width="3" stroke-linecap="round"/>
    <path d="M4 34h40" stroke="#64b84f" stroke-width="4" stroke-linecap="round"/>`,
  night: `<path d="M13 15l4 6h-5zM35 15l-4 6h5z" fill="#7a5c3e"/><ellipse cx="24" cy="28" rx="12"
    ry="14" fill="#7a5c3e"/><ellipse cx="24" cy="33" rx="7" ry="8" fill="#d9b88f"/>
    <circle cx="19" cy="24" r="5" fill="#fff"/><circle cx="29" cy="24" r="5" fill="#fff"/>
    <circle cx="19" cy="24" r="2.3" fill="#222"/><circle cx="29" cy="24" r="2.3" fill="#222"/>
    <path d="M22.5 28l1.5 3 1.5-3z" fill="#f5a524"/>
    <path d="M40 4a6 6 0 1 0 5 10a5 5 0 1 1-5-10z" fill="#ffd166"/>`,
  weekend: `<rect x="7" y="9" width="34" height="31" rx="4" fill="#fff" stroke="#2f7ccc"
    stroke-width="2.5"/><path d="M7 13a4 4 0 0 1 4-4h26a4 4 0 0 1 4 4v5H7z" fill="#2f7ccc"/>
    <path d="M15 6v6M33 6v6" stroke="#2f7ccc" stroke-width="3" stroke-linecap="round"/>
    <g fill="#cfe5ff"><rect x="11" y="22" width="5" height="5" rx="1"/><rect x="18" y="22"
    width="5" height="5" rx="1"/><rect x="11" y="30" width="5" height="5" rx="1"/><rect x="18"
    y="30" width="5" height="5" rx="1"/></g><g fill="#ff7a45"><rect x="25" y="22" width="5"
    height="5" rx="1"/><rect x="32" y="22" width="5" height="5" rx="1"/><rect x="25" y="30"
    width="5" height="5" rx="1"/><rect x="32" y="30" width="5" height="5" rx="1"/></g>`,
  all_types: `<g transform="translate(24 24)"><path d="M0-19L5-5 0 0-5-5z" fill="#4fb3a9"/>
    <path d="M19 0L5 5 0 0 5-5z" fill="#ff7a45"/><path d="M0 19L-5 5 0 0 5 5z" fill="#ffb703"/>
    <path d="M-19 0L-5-5 0 0-5 5z" fill="#8b6cf0"/><circle r="3" fill="#fff"/></g>`,
  excellent: `<path d="M24 6l5.5 11.5 12.5 1.8-9 8.8 2.2 12.4L24 34.6l-11.2 5.9L15 28.1l-9-8.8
    12.5-1.8z" fill="#ffb703" stroke="#e0a821" stroke-width="1.5"/>
    <path d="M41 4l1.5 3.5L46 9l-3.5 1.5L41 14l-1.5-3.5L36 9l3.5-1.5zM8 30l1 2.5 2.5 1-2.5 1L8 37
    l-1-2.5-2.5-1 2.5-1z" fill="#ff7a45"/>`,
  comeback: `<path d="M37 18a14 14 0 1 0 2 12" stroke="#4fb3a9" stroke-width="4" fill="none"
    stroke-linecap="round"/><path d="M39 8v11H28" stroke="#4fb3a9" stroke-width="4" fill="none"
    stroke-linecap="round" stroke-linejoin="round"/><path d="M17 25l5 5 9-10" stroke="#ff7a45"
    stroke-width="4" fill="none" stroke-linecap="round" stroke-linejoin="round"/>`,
  no_quit: `<path d="M3 42l14-21 7 9 7-10 14 22z" fill="#8ea3c4"/><path d="M17 21l-4 6 4-2 3 3z"
    fill="#fff"/><path d="M31 21V6" stroke="#4f6389" stroke-width="2.5" stroke-linecap="round"/>
    <path d="M31 6h10l-3 3.5 3 3.5H31z" fill="#ff7a45"/>`,
  listening: `<path d="M10 29v-5a14 14 0 0 1 28 0v5" stroke="#2f7ccc" stroke-width="4" fill="none"/>
    <rect x="6" y="26" width="9" height="14" rx="3.5" fill="#2f7ccc"/><rect x="33" y="26"
    width="9" height="14" rx="3.5" fill="#2f7ccc"/><path d="M21 25v9M24 22v15M27 26v7"
    stroke="#ffb703" stroke-width="2.5" stroke-linecap="round"/>`,
  pron: `<path d="M6 25c5-7 11-8 18-3 7-5 13-4 18 3-7 2-11 3-18 3s-11-1-18-3z" fill="#ff5d73"/>
    <path d="M6 25c4 8 11 11 18 11s14-3 18-11c-7 2-11 3-18 3s-11-1-18-3z" fill="#d93651"/>
    <path d="M10 12l3 4M24 8v5M38 12l-3 4" stroke="#ffb703"
    stroke-width="3" stroke-linecap="round"/>`,
  grammar: `<path d="M8 33L29 12l6 6-21 21H8z" fill="#ffb703"/><path d="M29 12l3-3 6 6-3 3z"
    fill="#ff7a45"/><path d="M8 33v6h6z" fill="#7a5c3e"/><path d="M26 34l5 5 10-12"
    stroke="#2a7f52" stroke-width="4" fill="none" stroke-linecap="round"
    stroke-linejoin="round"/>`,
  fluency: `<path d="M3 22c5-8 9-8 14 0s9 8 14 0 9-8 14 0" stroke="#2f7ccc" stroke-width="4.5"
    fill="none" stroke-linecap="round"/><path d="M3 33c5-6 9-6 14 0s9 6 14 0 9-6 14 0"
    stroke="#94c8f6" stroke-width="3.5" fill="none" stroke-linecap="round"/>`,
  vocab: `<path d="M8 8h32a4 4 0 0 1 4 4v18a4 4 0 0 1-4 4H22l-8 7v-7H8a4 4 0 0 1-4-4V12a4 4 0 0 1
    4-4z" fill="#4fb3a9"/><text x="24" y="26" text-anchor="middle" font-size="12" font-weight="800"
    fill="#fff" font-family="sans-serif">ABC</text>`,
  progress: `<path d="M24 5c7 5 9 13 8 22H16c-1-9 1-17 8-22z" fill="#eef2f8" stroke="#4f6389"
    stroke-width="2"/><circle cx="24" cy="16" r="3.5" fill="#2f7ccc"/>
    <path d="M16 22l-6 9h7zM32 22l6 9h-7z" fill="#ff7a45"/>
    <path d="M19 29c1 6 3 10 5 13 2-3 4-7 5-13z" fill="#ffb703"/>`,
  words: `<rect x="11" y="6" width="27" height="36" rx="3" fill="#ffd166" stroke="#e0a821"
    stroke-width="2"/><g fill="#7a5c3e"><circle cx="11" cy="12" r="1.8"/><circle cx="11" cy="19"
    r="1.8"/><circle cx="11" cy="26" r="1.8"/><circle cx="11" cy="33" r="1.8"/></g>
    <text x="25" y="29" text-anchor="middle" font-size="12" font-weight="800" fill="#7a5c3e"
    font-family="sans-serif">Aa</text>`,
  review: `<rect x="6" y="12" width="21" height="27" rx="3" fill="#cfe5ff"
    transform="rotate(-10 16 25)"/><rect x="19" y="9" width="22" height="28" rx="3" fill="#fff"
    stroke="#4fb3a9" stroke-width="2.5"/><path d="M35 23a5 5 0 1 1-2-4" stroke="#4fb3a9"
    stroke-width="2.5" fill="none" stroke-linecap="round"/><path d="M34 15v4h-4"
    stroke="#4fb3a9" stroke-width="2.5" fill="none" stroke-linecap="round"/>`,
  long_turn: `<path d="M5 10h38a3 3 0 0 1 3 3v16a3 3 0 0 1-3 3H17l-8 7v-7H5a3 3 0 0 1-3-3V13a3 3 0 0
    1 3-3z" fill="#8b6cf0"/><path d="M9 17h30M9 22h30M9 27h18" stroke="#fff" stroke-width="2.5"
    stroke-linecap="round"/>`,
  long_lesson: `<path d="M12 7h24M12 41h24" stroke="#7a5c3e" stroke-width="3.5"
    stroke-linecap="round"/><path d="M15 7c0 10 9 12 9 17s-9 7-9 17h18c0-10-9-12-9-17s9-7
    9-17z" fill="#e6f4ff" stroke="#2f7ccc" stroke-width="2"/><path d="M18 11h12c-1 4-4 7-6 9
    -2-2-5-5-6-9zM18 38c1-4 4-7 6-7s5 3 6 7z" fill="#ffb703"/>`,
  all_english: `<path d="M8 8h32a4 4 0 0 1 4 4v18a4 4 0 0 1-4 4H22l-8 7v-7H8a4 4 0 0 1-4-4V12a4
    4 0 0 1 4-4z" fill="#2f7ccc"/><path d="M4 26h40v4a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4z"
    fill="#e2603f"/><text x="24" y="24" text-anchor="middle" font-size="13" font-weight="800"
    fill="#fff" font-family="sans-serif">EN</text>`,
};

export function glyphOf(family: string): string {
  if (family.startsWith("type_")) return MISSION_GLYPHS[family.slice(5)] ?? GLYPHS.excellent ?? "";
  return GLYPHS[family] ?? GLYPHS.excellent ?? "";
}

let serial = 0;

function svg(width: number, height: number, viewBox: string, inner: string): SVGSVGElement {
  const node = document.createElementNS(SVG_NS, "svg");
  node.setAttribute("width", String(width));
  node.setAttribute("height", String(height));
  node.setAttribute("viewBox", viewBox);
  node.setAttribute("aria-hidden", "true");
  node.setAttribute("focusable", "false");
  node.innerHTML = inner; // fixed markup from this module only
  return node;
}

function disc(land: Land, tier: number, id: string): string {
  return `<defs><linearGradient id="${id}-g" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="${land.sky}"/><stop offset="1" stop-color="${land.ground}"/>
    </linearGradient><clipPath id="${id}-c"><circle cx="32" cy="30" r="25"/></clipPath></defs>
    <circle cx="32" cy="30" r="28" fill="${land.ring}"/>
    <circle cx="32" cy="30" r="25" fill="url(#${id}-g)"/>
    <g clip-path="url(#${id}-c)">${MOTIFS[tier] ?? ""}</g>`;
}

/**
 * A family's medal at one land: ribbons, a rim in the land's colour, its sky and scenery, and
 * the family's picture in the middle. `earned` false: the same medal, greyed by CSS.
 */
export function landMedal(family: string, tier: number, size = 64, earned = true): SVGSVGElement {
  const land = landOf(tier);
  const id = `medal-${++serial}`;
  const ribbons = `<path d="M21 46l-6 24 8-4 6 6 4-22z" fill="${land.ring}"/>
    <path d="M43 46l6 24-8-4-6 6-4-22z" fill="${land.ring}" opacity="0.8"/>`;
  const glyph = `<circle cx="32" cy="22" r="13.5" fill="#fff" opacity="0.94"/>
    <g transform="translate(19.5 9.5) scale(0.52)">${glyphOf(family)}</g>`;
  const node = svg(
    size,
    Math.round((size * 72) / 64),
    "0 0 64 72",
    ribbons + disc(land, tier, id) + glyph,
  );
  node.classList.add("land-medal");
  if (!earned) node.classList.add("locked");
  return node;
}

/** A small round picture of a land (the tier steps under a card). */
export function landDot(tier: number, size = 26): SVGSVGElement {
  const id = `land-${++serial}`;
  const node = svg(size, size, "2 0 60 60", disc(landOf(tier), tier, id));
  node.classList.add("land-dot");
  return node;
}
