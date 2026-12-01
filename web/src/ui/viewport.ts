/**
 * The real height of the window, kept in `--app-h`. Installed on Android, `100dvh` can be
 * measured wrong right after a reload (it then reaches under the system's navigation bar);
 * `innerHeight` is what is really visible.
 */
export function trackViewport(root: HTMLElement = document.documentElement): () => void {
  const apply = () => {
    const h = Math.round(window.visualViewport?.height ?? window.innerHeight);
    if (h > 0) root.style.setProperty("--app-h", `${h}px`);
  };
  apply();
  const events = ["resize", "orientationchange", "pageshow"] as const;
  for (const e of events) window.addEventListener(e, apply);
  window.visualViewport?.addEventListener("resize", apply);
  // some phones settle their bars a moment after the page is shown
  const late = window.setTimeout(apply, 400);
  return () => {
    for (const e of events) window.removeEventListener(e, apply);
    window.visualViewport?.removeEventListener("resize", apply);
    window.clearTimeout(late);
  };
}
