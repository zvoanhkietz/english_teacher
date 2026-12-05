import { SESSION_EXPIRED } from "./api/account-schema";
import { ApiClient } from "./api/client";
import { MicVad } from "./audio/mic-vad";
import { encodeOpus } from "./audio/opus-encode";
import { PcmPlayer } from "./audio/pcm-player";
import { keepAwake, madeSpeechContext, speechContext, whenSpeechBlocked } from "./audio/unlock";
import { startCamera } from "./camera/camera";
import { Coach } from "./coach";
import { AdminPage } from "./pages/admin";
import { paintAccountLine } from "./pages/profiles";
import { account, onAccount, setAccount } from "./state/account";
import { loadPreferences, savePreferences } from "./state/preferences";
import { loadProfileId, saveProfileId } from "./state/session";
import { AccountMenu, accountMenuView } from "./ui/account-menu";
import { App } from "./ui/app";
import { busyTitle, ConnectionBanner, paintBanner, showNotice } from "./ui/connection";
import { buildLayout } from "./ui/layout";
import { attachPullToRefresh } from "./ui/pull-refresh";
import { askedFor, RatingPrompt } from "./ui/rating";
import { buildShell } from "./ui/shell";
import { applyStoredTheme } from "./ui/theme";
import { trackViewport } from "./ui/viewport";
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
import "./ui/styles/scenery.css";
import "./ui/styles/mobile.css";
import "./ui/styles/admin.css";
import { iceServers } from "./ws/direct-link";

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

// the teacher's audio is made when a lesson opens the microphone; from then on any tap resumes
// it (starting a lesson waits for the connection and the character: the first tap is over)
keepAwake(document, madeSpeechContext);
whenSpeechBlocked(() =>
  showNotice(
    shell.root,
    "Chạm để bật âm thanh",
    "Điện thoại đang tạm chặn âm thanh nên Emma chưa nói và chưa nghe được bạn. Chạm “Đã hiểu” " +
      "để bật lại. Nếu vẫn không nghe, kiểm tra nút gạt im lặng và âm lượng của máy.",
  ),
);

const wsUrl = `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`;

const app = new App({
  layout,
  wsUrl,
  fetchToken,
  createSocket: (url) => new WebSocket(url),
  createAudio: async () => {
    const ctx = speechContext();
    await ctx.resume();
    return new PcmPlayer(ctx);
  },
  // the voice detector makes its own audio context after the microphone opens (it keeps working)
  createMic: (callbacks, options) => MicVad.create(callbacks, options),
  newId: () => crypto.randomUUID(),
  nowMs: () => performance.now(),
  encodeUtterance: (audio) => encodeOpus(audio, 16000),
  createPeer:
    typeof RTCPeerConnection === "undefined"
      ? undefined
      : (stun, relays) => new RTCPeerConnection({ iceServers: iceServers(stun, relays) }),
  createAvatar: async (node, preset) =>
    (await import("./avatar/live2d-avatar")).createLive2DAvatar(node, preset),
  preferences: loadPreferences(storage(), location.search),
  savePreferences: (p) => savePreferences(storage(), p),
  reload: () => location.reload(),
  startCamera: (video) => startCamera(video),
  onLessonSaved: (lessonId) => {
    coach.lessonSaved(lessonId);
    void rating.afterLesson(lessonId);
  },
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

function toast(text: string): void {
  shell.toast.textContent = text;
  shell.toast.hidden = false;
  window.setTimeout(() => {
    if (shell.toast.textContent === text) shell.toast.hidden = true;
  }, 6000);
}

const rating = new RatingPrompt({
  host: shell.root,
  store: storage(),
  scale: () => api.ratingScale(),
  learnerTurns: async (id) => (await api.lesson(id)).lesson.learnerTurns,
  rate: (id, stars, comment) => api.rate(id, stars, comment),
  toast,
  onChange: (id) => {
    if (location.hash === `#/history/${id}`) coach.reportReady(id);
  },
});

const adminPage = new AdminPage({
  root: shell.page,
  api,
  now: () => new Date(),
  current: () => location.hash === "#/admin",
  viewProfile: (id, name) => coach.viewProfile(id, name),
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
  admin: () => void adminPage.load(),
  rating: {
    open: (id) => void rating.open(id),
    stars: (id) => askedFor(storage(), id) || undefined,
  },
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

trackViewport();

attachPullToRefresh(shell.page, {
  enabled: () => location.hash !== "#/lesson" && !app.store.current.lessonActive,
  onRefresh: () => location.reload(),
});

const banner = new ConnectionBanner((state) =>
  paintBanner(shell.banner, state, app.store.current.lessonInterrupted),
);
let lessonActive = false;
app.store.subscribe((state) => {
  // only a connection that is needed can be "lost"
  banner.update(state.connection === "connected" || state.connection === "idle");
  if (state.lessonActive === lessonActive) return;
  lessonActive = state.lessonActive;
  coach.lessonActiveChanged();
});
window.addEventListener("hashchange", () => coach.onHashChange());

coach.start();
// the live connection opens with the call screen or a lesson (App.needConnection), and is
// tried again at once when the phone is unlocked or the network comes back
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) app.wake();
});
window.addEventListener("online", () => app.wake());
window.addEventListener("pageshow", () => app.wake());

// installable app (PWA): only for the built app, never during development
if (import.meta.env.PROD && "serviceWorker" in navigator) {
  // the worker file itself is always checked with the server, so a new version takes over
  navigator.serviceWorker
    .register("/sw.js", { updateViaCache: "none" })
    .then((reg) => reg.update())
    .catch(() => {
      // no offline cache; the app works the same
    });
}
