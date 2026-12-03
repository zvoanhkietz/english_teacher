/** Per-browser look-and-feel choices. Storage can be unavailable: always fall back to defaults. */
import {
  AVATARS,
  type AvatarId,
  BACKGROUNDS,
  type BackgroundId,
  DEFAULT_AVATAR,
  DEFAULT_BACKGROUND,
} from "../config";

export interface Preferences {
  readonly avatar: AvatarId;
  readonly background: BackgroundId;
  readonly denoise: boolean;
  /** Conversation panel shown? Hidden by default so the learner listens instead of reading. */
  readonly chat: boolean;
  /** "Tai nghe" as the learner last set it by hand (a headset found by name turns it on too). */
  readonly headphones: boolean;
}

const KEY = "emma.preferences.v1";

function isAvatar(v: unknown): v is AvatarId {
  return typeof v === "string" && v in AVATARS;
}

function isBackground(v: unknown): v is BackgroundId {
  return typeof v === "string" && v in BACKGROUNDS;
}

export function parsePreferences(raw: string | null, query = ""): Preferences {
  let stored: Record<string, unknown> = {};
  try {
    const parsed: unknown = raw ? JSON.parse(raw) : {};
    if (parsed && typeof parsed === "object") stored = parsed as Record<string, unknown>;
  } catch {
    stored = {};
  }
  // Emma's character and room are no longer chosen: an old stored choice is ignored, and only
  // a developer's URL (?avatar=haru&bg=cafe) can still show another one
  const params = new URLSearchParams(query);
  const avatar = params.get("avatar");
  const background = params.get("bg");
  return {
    avatar: isAvatar(avatar) ? avatar : DEFAULT_AVATAR,
    background: isBackground(background) ? background : DEFAULT_BACKGROUND,
    denoise: typeof stored.denoise === "boolean" ? stored.denoise : true,
    chat: typeof stored.chat === "boolean" ? stored.chat : false,
    headphones: typeof stored.headphones === "boolean" ? stored.headphones : false,
  };
}

export function loadPreferences(storage: Storage | null, query: string): Preferences {
  try {
    return parsePreferences(storage?.getItem(KEY) ?? null, query);
  } catch {
    return parsePreferences(null, query);
  }
}

export function savePreferences(storage: Storage | null, prefs: Preferences): void {
  try {
    storage?.setItem(KEY, JSON.stringify(prefs));
  } catch {
    // private mode / blocked storage: the choice just won't persist
  }
}

export const defaultPreferences = (): Preferences => ({
  avatar: DEFAULT_AVATAR,
  background: DEFAULT_BACKGROUND,
  denoise: true,
  chat: false,
  headphones: false,
});
