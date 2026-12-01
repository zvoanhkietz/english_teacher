/**
 * Light or dark: follows the system until the learner picks one with the moon/sun button; the
 * pick is remembered in this browser only. The colours themselves live in styles/tokens.css.
 */
import { el } from "./dom";
import { lineIcon } from "./icons";

export type Theme = "light" | "dark";
const KEY = "emma.theme";

export function storedTheme(storage: Pick<Storage, "getItem"> | null): Theme | null {
  try {
    const value = storage?.getItem(KEY);
    return value === "light" || value === "dark" ? value : null;
  } catch {
    return null; // private window or blocked storage: follow the system
  }
}

export function saveTheme(storage: Pick<Storage, "setItem"> | null, theme: Theme): void {
  try {
    storage?.setItem(KEY, theme);
  } catch {
    // not remembered; the page still switches
  }
}

/** The theme in use: the stored pick, else the system's. */
export function currentTheme(stored: Theme | null, systemDark: boolean): Theme {
  return stored ?? (systemDark ? "dark" : "light");
}

export function otherTheme(theme: Theme): Theme {
  return theme === "dark" ? "light" : "dark";
}

function systemDark(): boolean {
  return typeof matchMedia === "function" && matchMedia("(prefers-color-scheme: dark)").matches;
}

function localStore(): Storage | null {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null;
  }
}

/** Put the stored pick on <html> before the first paint (nothing stored: no attribute). */
export function applyStoredTheme(root: HTMLElement = document.documentElement): void {
  const stored = storedTheme(localStore());
  if (stored) root.dataset.theme = stored;
}

function paint(button: HTMLButtonElement, theme: Theme): void {
  // the button shows what a press switches to
  const next = otherTheme(theme);
  button.replaceChildren(lineIcon(next === "dark" ? "moon" : "sun", 20));
  const label = next === "dark" ? "Chuyển sang nền tối" : "Chuyển sang nền sáng";
  button.setAttribute("aria-label", label);
  button.title = label;
  button.dataset.theme = theme;
}

/** The moon/sun button for the top bar. */
export function themeButton(root: HTMLElement = document.documentElement): HTMLButtonElement {
  const button = el("button", { class: "icon-link theme-toggle", type: "button" });
  button.dataset.testid = "theme-toggle";
  const now = (): Theme =>
    root.dataset.theme === "light" || root.dataset.theme === "dark"
      ? root.dataset.theme
      : currentTheme(null, systemDark());
  paint(button, now());
  button.addEventListener("click", () => {
    const next = otherTheme(now());
    root.dataset.theme = next;
    saveTheme(localStore(), next);
    paint(button, next);
  });
  return button;
}
