import { SESSION_EXPIRED } from "./api/account-schema";
import { ApiClient } from "./api/client";
import { MicVad } from "./audio/mic-vad";
import { PcmPlayer } from "./audio/pcm-player";
import { startCamera } from "./camera/camera";
import { Coach } from "./coach";
import { paintAccountLine } from "./pages/profiles";
import { account, onAccount, setAccount } from "./state/account";
import { loadPreferences, savePreferences } from "./state/preferences";
import { loadProfileId, saveProfileId } from "./state/session";
import { AccountMenu, accountMenuView } from "./ui/account-menu";
import { App } from "./ui/app";
import { busyTitle, ConnectionBanner, paintBanner, showNotice } from "./ui/connection";
import { buildLayout } from "./ui/layout";
import { attachPullToRefresh } from "./ui/pull-refresh";
import { buildShell } from "./ui/shell";
import { applyStoredTheme } from "./ui/theme";
import "./ui/styles/tokens.css";
import "./ui/styles/call.css";
import "./ui/styles/chat.css";
import "./ui/styles/shell.css";
import "./ui/styles/pages.css";
import "./ui/styles/report.css";
import "./ui/styles/pron.css";
import "./ui/styles/competency.css";
import "./ui/styles/effort.css";
import "./ui/styles/exams.css";
import "./ui/styles/course.css";
import "./ui/styles/layout.css";
import "./ui/styles/mobile.css";

const layout = buildLayout();
applyStoredTheme();
const shell = buildShell(layout.root);
document.getElementById("app")?.replaceChildren(shell.root);

function storage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

let expiredShown = false;
/** The login in front of the app (Cloudflare Access) ran out: say so once, offer a reload. */
function sessionExpired(): void {
  if (expiredShown) return;
  expiredShown = true;
  showNotice(shell.root, "Cần đăng nhập lại", SESSION_EXPIRED, {
    label: "Tải lại trang",
    run: () => location.reload(),
  });
}

async function fetchToken(): Promise<string> {
  const res = await fetch("/token", { redirect: "manual" });
  if (res.type === "opaqueredirect" || res.status === 403) sessionExpired();
  if (!res.ok) throw new Error(`token: ${res.status}`);
  const body: unknown = await res.json();
  if (typeof body !== "object" || body === null || !("token" in body)) {
    throw new Error("token: bad response");
  }
  return String(body.token);
}

const wsUrl = `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`;

const app = new App({
  layout,
  wsUrl,
  fetchToken,
  createSocket: (url) => new WebSocket(url),
  createAudio: async () => {
    const ctx = new AudioContext();
    await ctx.resume();
    return new PcmPlayer(ctx);
  },
  createMic: (callbacks, options) => MicVad.create(callbacks, options),
  newId: () => crypto.randomUUID(),
  nowMs: () => performance.now(),
  createAvatar: async (node, preset) =>
    (await import("./avatar/live2d-avatar")).createLive2DAvatar(node, preset),
  preferences: loadPreferences(storage(), location.search),
  savePreferences: (p) => savePreferences(storage(), p),
  reload: () => location.reload(),
  startCamera: (video) => startCamera(video),
  onLessonSaved: (lessonId) => coach.lessonSaved(lessonId),
  onReportReady: (lessonId) => coach.reportReady(lessonId),
  onExit: () => coach.goHome(),
  onBusy: (code, text) => {
    if (location.hash === "#/lesson") history.back(); // back to where the learner was
    showNotice(shell.root, busyTitle(code), text);
  },
});

const api = new ApiClient({
  fetch: (url, init) => fetch(url, init),
  fetchToken,
  onSessionExpired: sessionExpired,
});

const coach = new Coach({
  shell,
  api,
  lesson: {
    setProfile: (id) => app.setProfile(id),
    start: (mission) => void app.startLesson(mission ?? null),
    setVisible: (visible) => app.setVisible(visible),
    isActive: () => app.store.current.lessonActive,
  },
  nav: {
    get: () => location.hash,
    set: (hash) => {
      location.hash = hash;
    },
  },
  session: {
    load: () => loadProfileId(storage()),
    save: (id) => saveProfileId(storage(), id),
  },
  now: () => new Date(),
  wide: () => window.matchMedia("(min-width: 900px)").matches,
  store: storage(),
  looks: { get: () => app.looks(), set: (kind, id) => app.setLook(kind, id) },
});

new AccountMenu(shell.profileButton, {
  go: (hash) => {
    location.hash = hash;
  },
  leave: (url) => location.assign(url),
  confirm: (text) => window.confirm(text),
  view: () => accountMenuView(account(), shell.profileName.textContent || null),
});
onAccount(() => paintAccountLine(shell.page));
api
  .me()
  .then(setAccount)
  .catch(() => undefined); // an older server: this Mac, nobody signed in

attachPullToRefresh(shell.page, {
  enabled: () => location.hash !== "#/lesson" && !app.store.current.lessonActive,
  onRefresh: () => location.reload(),
});

const banner = new ConnectionBanner((state) => paintBanner(shell.banner, state));
let lessonActive = false;
app.store.subscribe((state) => {
  banner.update(state.connection === "connected");
  if (state.lessonActive === lessonActive) return;
  lessonActive = state.lessonActive;
  coach.lessonActiveChanged();
});
window.addEventListener("hashchange", () => coach.onHashChange());

coach.start();
void app.connect();

// installable app (PWA): only for the built app, never during development
if (import.meta.env.PROD && "serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {
    // no offline cache; the app works the same
  });
}
