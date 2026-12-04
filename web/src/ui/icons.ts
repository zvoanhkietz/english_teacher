/**
 * Line icons (Lucide, ISC licence), imported one by one so the bundle only carries what is used.
 * Icons are decoration: they are hidden from screen readers; the text or aria-label next to them
 * says what they mean.
 */
import {
  ArrowLeft,
  AudioLines,
  Award,
  Bike,
  BookA,
  BookOpen,
  Car,
  ChartColumn,
  Check,
  ChevronRight,
  CircleHelp,
  Clock,
  Coins,
  createElement,
  Download,
  Drama,
  Ear,
  Flag,
  FlagTriangleRight,
  Flame,
  FlaskRound,
  GraduationCap,
  Hand,
  Headphones,
  History,
  House,
  type IconNode,
  Image,
  Info,
  Languages,
  Lightbulb,
  Lock,
  LogOut,
  MapPin,
  MessageCircle,
  Mic,
  Moon,
  Moped,
  Motorbike,
  Mountain,
  Plane,
  Play,
  Plus,
  RefreshCw,
  Repeat,
  Rocket,
  Route,
  Settings,
  Sparkles,
  Star,
  Sun,
  Target,
  Timer,
  Trash2,
  TrendingUp,
  Trophy,
  UserRound,
  Volume2,
  Wallet,
  Wifi,
  WifiOff,
  X,
  Zap,
} from "lucide";

const ICONS = {
  arrowLeft: ArrowLeft,
  audio: AudioLines,
  award: Award,
  bike: Bike,
  moped: Moped,
  motorbike: Motorbike,
  car: Car,
  plane: Plane,
  rocket: Rocket,
  info: Info,
  moon: Moon,
  sun: Sun,
  speaker: Volume2,
  words: BookA,
  timer: Timer,
  image: Image,
  help: CircleHelp,
  book: BookOpen,
  chart: ChartColumn,
  check: Check,
  coins: Coins,
  chevron: ChevronRight,
  clock: Clock,
  download: Download,
  drama: Drama,
  ear: Ear,
  flag: Flag,
  finish: FlagTriangleRight,
  flame: Flame,
  hand: Hand,
  potion: FlaskRound,
  headphones: Headphones,
  history: History,
  home: House,
  languages: Languages,
  lightbulb: Lightbulb,
  lock: Lock,
  logout: LogOut,
  pin: MapPin,
  chat: MessageCircle,
  mic: Mic,
  mountain: Mountain,
  play: Play,
  plus: Plus,
  refresh: RefreshCw,
  repeat: Repeat,
  route: Route,
  settings: Settings,
  sparkles: Sparkles,
  star: Star,
  target: Target,
  trash: Trash2,
  trend: TrendingUp,
  trophy: Trophy,
  user: UserRound,
  offline: WifiOff,
  online: Wifi,
  close: X,
  zap: Zap,
  wallet: Wallet,
  course: GraduationCap,
} satisfies Record<string, IconNode>;

export type LineIcon = keyof typeof ICONS;

export function lineIcon(name: LineIcon, size = 20): SVGElement {
  const svg = createElement(ICONS[name], {
    width: size,
    height: size,
    "stroke-width": 2,
    "aria-hidden": "true",
    focusable: "false",
  });
  svg.classList.add("lc");
  return svg;
}

/** The icon and colour of each kind of lesson mission. */
export const MISSION_LOOK: Readonly<
  Record<string, { readonly icon: LineIcon; readonly tone: string }>
> = {
  free_talk: { icon: "chat", tone: "teal" },
  role_play: { icon: "drama", tone: "coral" },
  listen_story: { icon: "headphones", tone: "sky" },
  shadowing: { icon: "repeat", tone: "violet" },
  vocab_guess: { icon: "words", tone: "sun" },
  quick_fire: { icon: "timer", tone: "coral" },
  story_build: { icon: "image", tone: "sky" },
  clarify: { icon: "help", tone: "violet" },
};

export function missionLook(type: string): { readonly icon: LineIcon; readonly tone: string } {
  return MISSION_LOOK[type] ?? { icon: "target", tone: "teal" };
}

/** Tiered badge families (server: learner/badge_tiers.py), by the prefix of their ids. */
const FAMILY_LOOK: readonly (readonly [
  string,
  { readonly icon: LineIcon; readonly tone: string },
])[] = [
  ["early_", { icon: "sun", tone: "sun" }],
  ["night_", { icon: "moon", tone: "violet" }],
  ["weekend_", { icon: "clock", tone: "teal" }],
  ["all_types_", { icon: "target", tone: "coral" }],
  ["excellent_", { icon: "star", tone: "sun" }],
  ["comeback_", { icon: "refresh", tone: "teal" }],
  ["no_quit_", { icon: "mountain", tone: "violet" }],
  ["listening_", { icon: "headphones", tone: "sky" }],
  ["pron_", { icon: "audio", tone: "violet" }],
  ["grammar_", { icon: "check", tone: "teal" }],
  ["fluency_", { icon: "zap", tone: "sun" }],
  ["vocab_", { icon: "words", tone: "sky" }],
  ["progress_", { icon: "rocket", tone: "coral" }],
  ["words_", { icon: "book", tone: "sun" }],
  ["review_", { icon: "repeat", tone: "teal" }],
  ["long_turn_", { icon: "chat", tone: "sky" }],
  ["long_lesson_", { icon: "timer", tone: "coral" }],
  ["all_english_", { icon: "languages", tone: "sky" }],
];

/** A badge id -> its icon and colour (the server's emoji is not used on the web). */
export function badgeLook(id: string): { readonly icon: LineIcon; readonly tone: string } {
  if (id.startsWith("level_")) return { icon: "star", tone: "sun" };
  if (id.startsWith("realm_")) return { icon: "flag", tone: "violet" };
  if (id.startsWith("streak_")) return { icon: "flame", tone: "coral" };
  if (id.startsWith("lessons_")) return { icon: "book", tone: "teal" };
  if (id.startsWith("talk_")) return { icon: "mic", tone: "violet" };
  if (id.startsWith("roadmap_")) return { icon: "flag", tone: "teal" };
  const type = /^type_([a-z_]+)_\d+$/.exec(id)?.[1];
  if (type) return missionLook(type);
  const family = FAMILY_LOOK.find(([prefix]) => id.startsWith(prefix));
  if (family) return family[1];
  const fixed: Record<string, { icon: LineIcon; tone: string }> = {
    first_lesson: { icon: "sparkles", tone: "sun" },
    no_hint: { icon: "target", tone: "coral" },
    no_vietnamese: { icon: "languages", tone: "sky" },
    listening_90: { icon: "headphones", tone: "sky" },
    cefr_up: { icon: "trend", tone: "violet" },
  };
  return fixed[id] ?? { icon: "award", tone: "sun" };
}
